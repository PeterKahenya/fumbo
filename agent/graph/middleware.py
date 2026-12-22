"""What happens around every model and tool call of a run (architecture §5.4)."""

import logging
from collections.abc import Callable
from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, ModelRequest, ModelResponse
from langchain.agents.middleware.types import ToolCallRequest
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.runtime import Runtime
from langgraph.types import Command
from openai import OpenAIError

from crud.ddl import StructureError
from crud.rows import RowError
from graph.context import RunContext, RunFailedError
from sources import SourceError

logger = logging.getLogger(__name__)

MAX_MODEL_TURNS = 200  # far more than a long document needs; stops a run going in circles
MAX_RUN_TOKENS = 5_000_000  # input and output over the whole run; caps what one run can cost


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
    """Ask for one tool call at a time, and turn a provider's errors into a plain reason."""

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
            return handler(request)
        except OpenAIError as e:
            logger.exception("The language model call failed")
            raise RunFailedError(
                "The language model could not be reached, or refused the request."
            ) from e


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
        except (RowError, StructureError, SourceError, LookupError) as e:
            return error_message(request.tool_call["name"], request.tool_call["id"], str(e))


def error_message(tool: str, tool_call_id: str | None, reason: str) -> ToolMessage:
    """Build the answer to a call that failed or was refused."""
    return ToolMessage(
        content=f"Error: {reason}", name=tool, tool_call_id=tool_call_id or "", status="error"
    )
