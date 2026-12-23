"""What the tools share: the call being answered, writing once, and answers that fit."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any
from uuid import UUID

from langchain.tools import ToolRuntime
from langchain_core.messages import AIMessage
from pydantic import Field

from crud.ddl import StructureError
from crud.locks import lock_rows, retry_when_busy
from crud.operations import (
    APPROVAL_REQUIRED,
    OperationKind,
    claim_operation,
    fail_operation,
    record_operation,
    recorded_result,
    store_result,
)
from crud.previews import check_still_as_approved
from crud.rows import RowError, SourceSection
from crud.structure import change_structure
from graph.context import RunContext
from runtime import Work, unit_of_work
from schema.operations import Operation

MAX_ANSWER_CHARS = 40_000  # about 10,000 tokens, like a section of the source

# A plain alias: LangChain doesn't see through a `type` statement, and would offer the
# argument to the model instead of filling it in.
Call = ToolRuntime[RunContext, Any]

SourceSectionArg = Annotated[
    int, Field(description="The number of the source section this came from.")
]
ReasonArg = Annotated[
    str,
    Field(
        min_length=1,
        description=(
            "Why the change is needed, in one or two plain sentences for the admin who decides."
        ),
    ),
]


def call_args(call: Call) -> dict[str, Any]:
    """Return the arguments exactly as the model wrote them, before any validation."""
    for message in reversed(call.state["messages"]):
        if isinstance(message, AIMessage):
            for tool_call in message.tool_calls:
                if tool_call["id"] == call.tool_call_id:
                    return tool_call["args"]
    raise RuntimeError("The tool call isn't part of the conversation.")


def source_section(context: RunContext, index: int) -> SourceSection:
    """Return the run's source section numbered `index`, or raise a `RowError`."""
    for section in context.sections:
        if section.index == index:
            return section
    raise RowError(
        f"The source has no section {index}; its sections are 1 to {len(context.sections)}."
    )


# --- Writing once --------------------------------------------------------------------------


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

    Raises:
        ApprovalError: If the operation needs an approval and this exact call has none.
    """
    context = call.context

    def _write() -> dict[str, Any]:
        with unit_of_work(context.runtime) as work:
            lock_rows(work)
            done = recorded_result(work, context.run_id, str(call.tool_call_id))
            if done is not None:
                return done
            operation_id = _begin(work, call, kind)
            result = write(work, operation_id)
            store_result(work, operation_id, result)
        return result

    with _recording_failure(call, kind):
        return answer(
            retry_when_busy(
                _write, busy=RowError("The data store is busy. Try the change again shortly.")
            )
        )


def change_structure_once(call: Call, kind: OperationKind, operation: Operation) -> str:
    """Apply a structure change with its operation, unless it was already done.

    Raises:
        ApprovalError: If the operation needs an approval and this exact call has none.
        StructureError: If the change can't be made.
    """
    context = call.context
    with unit_of_work(context.runtime) as work:
        done = recorded_result(work, context.run_id, str(call.tool_call_id))
    if done is not None:
        return answer(done)
    begun: list[UUID] = []  # one entry per attempt: a busy table makes the change retry

    def _claim(work: Work) -> UUID:
        begun.append(_begin(work, call, kind))
        if kind in APPROVAL_REQUIRED:
            check_still_as_approved(work, begun[-1], operation)
        return begun[-1]

    def _result(table_id: UUID, description: dict[str, Any]) -> dict[str, Any]:
        return {"table_id": str(table_id), "table": description}

    with _recording_failure(call, kind):
        applied = change_structure(
            context.runtime,
            context.run_id,
            operation,
            claim=_claim,
            on_applied=lambda work, change: store_result(
                work, begun[-1], _result(change.table_id, change.description)
            ),
        )
    return answer(_result(applied.table_id, applied.description))


def _begin(work: Work, call: Call, kind: OperationKind) -> UUID:
    """Claim the approval of a gated write, or record a write that needs none."""
    run_id, tool_call_id, args = call.context.run_id, str(call.tool_call_id), call_args(call)
    if kind in APPROVAL_REQUIRED:
        return claim_operation(work, run_id, tool_call_id, args)
    return record_operation(work, run_id, tool_call_id, kind, args)


@contextmanager
def _recording_failure(call: Call, kind: OperationKind) -> Iterator[None]:
    """Mark an approved operation as failed when its write is refused and rolled back."""
    try:
        yield
    except (RowError, StructureError) as e:
        if kind in APPROVAL_REQUIRED:
            with unit_of_work(call.context.runtime) as work:
                fail_operation(work, call.context.run_id, str(call.tool_call_id), str(e))
        raise


# --- Answers -------------------------------------------------------------------------------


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
