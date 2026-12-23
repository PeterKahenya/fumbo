"""What happens around every model and tool call of a run (architecture §5.4)."""

import logging
from collections.abc import Callable, Sequence
from typing import Any, cast

from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    HumanInTheLoopMiddleware,
    InterruptOnConfig,
    ModelRequest,
    ModelResponse,
)
from langchain.agents.middleware.types import ToolCallRequest
from langchain_core.messages import AIMessage, BaseMessage, ToolCall, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.runtime import Runtime
from langgraph.types import Command
from openai import OpenAIError

from crud.ddl import StructureError
from crud.locks import lock_rows
from crud.operations import (
    APPROVAL_REQUIRED,
    ApprovalError,
    OperationKind,
    is_recorded,
    propose_operation,
)
from crud.rows import RowError
from graph.context import RunContext, RunFailedError, check_may_continue
from runtime import unit_of_work
from sources import SourceError
from tools.proposals import prepare_proposal
from utils import storable

logger = logging.getLogger(__name__)

MAX_MODEL_TURNS = 200  # far more than a long document needs; stops a run going in circles
MAX_RUN_TOKENS = 5_000_000  # input and output over the whole run; caps what one run can cost


class StopCheck(AgentMiddleware[AgentState[Any], RunContext]):
    """Stop before the next model or tool call if the run was cancelled or must move on.

    The step in progress always finishes, so nothing is left half-written.
    """

    def before_model(
        self, state: AgentState[Any], runtime: Runtime[RunContext]
    ) -> dict[str, Any] | None:
        """Check before each model call."""
        self._check(runtime.context)
        return None

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        """Check before each tool call."""
        self._check(cast("RunContext", request.runtime.context))
        return handler(request)

    def _check(self, context: RunContext) -> None:
        with unit_of_work(context.runtime) as work:
            check_may_continue(work, context.run_id, context.attempt)


class RunLimits(AgentMiddleware[AgentState[Any], RunContext]):
    """Fail a run that takes too many turns or tokens.

    Both are counted from the conversation itself, so a resumed run doesn't start
    counting again.
    """

    def before_model(
        self, state: AgentState[Any], runtime: Runtime[RunContext]
    ) -> dict[str, Any] | None:
        """Check the limits before each model call."""
        answers = [m for m in state["messages"] if isinstance(m, AIMessage)]
        if len(answers) >= MAX_MODEL_TURNS:
            raise RunFailedError(f"Fumbo stopped after {MAX_MODEL_TURNS} steps without finishing.")
        used = sum(m.usage_metadata["total_tokens"] for m in answers if m.usage_metadata)
        if used > MAX_RUN_TOKENS:
            raise RunFailedError("The run reached its reading limit before it finished.")
        return None


class ModelCalls(AgentMiddleware[AgentState[Any], RunContext]):
    """Ask for one tool call at a time, and make the answer or the error fit to use.

    What the model says is cleaned of characters the database can't store, since it goes
    into the log and the tables. A provider's errors become a plain reason.
    """

    def wrap_model_call(
        self,
        request: ModelRequest[RunContext],
        handler: Callable[[ModelRequest[RunContext]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        """Call the model."""
        if isinstance(request.model, ChatOpenAI):
            settings = {**request.model_settings, "parallel_tool_calls": False}
            request = request.override(model_settings=settings)
        try:
            response = handler(request)
        except OpenAIError as e:
            logger.exception("The language model call failed")
            raise RunFailedError(
                "The language model could not be reached, or refused the request."
            ) from e
        response.result = [_storable_answer(message) for message in response.result]
        return response


def _storable_answer(message: BaseMessage) -> BaseMessage:
    if not isinstance(message, AIMessage):
        return message
    cleaned = {"content": storable(message.content), "tool_calls": storable(message.tool_calls)}
    return message.model_copy(update=cleaned)


class ToolErrors(AgentMiddleware[AgentState[Any], RunContext]):
    """Give the model a tool's error to react to, so a refused call doesn't end the run.

    Only the errors tools raise on purpose are caught. Anything else is a fault in
    Fumbo and fails the run.
    """

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        """Run the tool."""
        try:
            return handler(request)
        except (KeyError, IndexError):
            raise  # a fault in the code, though Python counts it as a LookupError
        except (RowError, StructureError, SourceError, ApprovalError, LookupError) as e:
            return error_message(request.tool_call["name"], request.tool_call["id"], str(e))


# --- Approvals -----------------------------------------------------------------------------


class Proposals(AgentMiddleware[AgentState[Any], RunContext]):
    """Preview the gated calls of a turn and record them, before the run pauses on them.

    A call that could never be applied is answered with the reason straight away, so no
    admin is asked about it. This is its own step of the graph, saved before the pause,
    so resuming doesn't preview anything again.
    """

    def after_model(
        self, state: AgentState[Any], runtime: Runtime[RunContext]
    ) -> dict[str, Any] | None:
        """Record each gated call as a proposed operation, or refuse it."""
        context = runtime.context
        refusals = []
        for call in gated_calls(state["messages"]):
            name, call_id, args = call["name"], str(call["id"]), call["args"]
            try:
                with unit_of_work(context.runtime) as work:
                    lock_rows(work)
                    if is_recorded(work, context.run_id, call_id):
                        continue  # recorded by a worker that was lost before saving the step
                    proposal = prepare_proposal(work, context, name, args)
                    propose_operation(
                        work,
                        context.run_id,
                        call_id,
                        cast("OperationKind", name),
                        args,
                        preview=proposal.preview,
                        target_rows=proposal.target_rows,
                    )
            except (RowError, StructureError) as e:
                refusals.append(error_message(name, call_id, str(e)))
        return {"messages": refusals} if refusals else None


def approval_pause() -> HumanInTheLoopMiddleware[AgentState[Any], RunContext, Any]:
    """Build the middleware that pauses the run on every gated call."""
    config = InterruptOnConfig(
        allowed_decisions=["approve", "reject"],
        # The answer must be the same when the run resumes, so it only looks at the
        # conversation: calls refused by `Proposals` have their answer already.
        when=lambda request: request.tool_call in gated_calls(request.state["messages"]),
    )
    return HumanInTheLoopMiddleware(interrupt_on=dict.fromkeys(APPROVAL_REQUIRED, config))


def gated_calls(messages: Sequence[BaseMessage]) -> list[ToolCall]:
    """Return the model's latest calls that need approval and have no answer yet."""
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    latest = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    if latest is None:
        return []
    return [
        call
        for call in latest.tool_calls
        if call["name"] in APPROVAL_REQUIRED and call["id"] not in answered
    ]


def error_message(tool: str, tool_call_id: str | None, reason: str) -> ToolMessage:
    """Build the answer to a call that failed or was refused."""
    return ToolMessage(
        content=f"Error: {reason}", name=tool, tool_call_id=tool_call_id or "", status="error"
    )
