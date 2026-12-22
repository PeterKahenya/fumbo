"""What the tools share: the call being answered, writing once, and answers that fit."""

import json
from collections.abc import Callable
from typing import Any
from uuid import UUID

from langchain.tools import ToolRuntime
from langchain_core.messages import AIMessage

from crud.operations import OperationKind, record_operation, recorded_result, store_result
from crud.structure import change_structure
from graph.context import RunContext
from runtime import Work, unit_of_work
from schema.operations import Operation

MAX_ANSWER_CHARS = 40_000  # about 10,000 tokens, like a section of the source

# A plain alias: LangChain doesn't see through a `type` statement, and would offer the
# argument to the model instead of filling it in.
Call = ToolRuntime[RunContext, Any]


def call_args(call: Call) -> dict[str, Any]:
    """Return the arguments exactly as the model wrote them, before any validation."""
    for message in reversed(call.state["messages"]):
        if isinstance(message, AIMessage):
            for tool_call in message.tool_calls:
                if tool_call["id"] == call.tool_call_id:
                    return tool_call["args"]
    raise LookupError("The tool call isn't part of the conversation.")


def write_rows_once(
    call: Call, kind: OperationKind, write: Callable[[Work, UUID], dict[str, Any]]
) -> str:
    """Do a row write in one transaction with its operation, unless it was already done.

    Args:
        call: The tool call being answered.
        kind: The operation it performs.
        write: Makes the change, given the unit of work and the operation's id, and
            returns the tool's answer.

    Returns:
        The answer as JSON: `write`'s, or the recorded one if the call is a replay.
    """
    context, tool_call_id = call.context, str(call.tool_call_id)
    with unit_of_work(context.runtime) as work:
        done = recorded_result(work, context.run_id, tool_call_id)
        if done is not None:
            return answer(done)
        operation_id = record_operation(work, context.run_id, tool_call_id, kind, call_args(call))
        result = write(work, operation_id)
        store_result(work, operation_id, result)
    return answer(result)


def change_structure_once(call: Call, kind: OperationKind, operation: Operation) -> str:
    """Apply a structure change with its operation, unless it was already done."""
    context, tool_call_id = call.context, str(call.tool_call_id)
    with unit_of_work(context.runtime) as work:
        done = recorded_result(work, context.run_id, tool_call_id)
    if done is not None:
        return answer(done)
    claimed: list[UUID] = []

    def _claim(work: Work) -> UUID:
        claimed.append(record_operation(work, context.run_id, tool_call_id, kind, call_args(call)))
        return claimed[-1]

    def _result(table_id: UUID, description: dict[str, Any]) -> dict[str, Any]:
        return {"table_id": str(table_id), "table": description}

    applied = change_structure(
        context.runtime,
        context.run_id,
        operation,
        claim=_claim,
        on_applied=lambda work, change: store_result(
            work, claimed[-1], _result(change.table_id, change.description)
        ),
    )
    return answer(_result(applied.table_id, applied.description))


def answer(result: dict[str, Any]) -> str:
    """Write a tool's answer as JSON."""
    return json.dumps(result, ensure_ascii=False)


def answer_rows(rows: list[dict[str, Any]], *, truncated: bool) -> str:
    """Write rows as JSON, as many as fit one answer, saying whether any are missing."""
    kept: list[dict[str, Any]] = []
    size = 0
    for row in rows:
        size += len(json.dumps(row, ensure_ascii=False))
        if size > MAX_ANSWER_CHARS:
            truncated = True
            break
        kept.append(row)
    result: dict[str, Any] = {"rows": kept, "count": len(kept), "truncated": truncated}
    if truncated:
        result["note"] = "There are more rows. Narrow the filters or aggregate to see the rest."
    return answer(result)
