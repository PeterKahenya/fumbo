"""The operations a run performs, one row per writing tool call (architecture §5.4, §5.6).

An operation is recorded in the same transaction as what it changes. Its tool call
is therefore applied at most once: a call that is replayed after a lost worker finds
its row and returns the recorded result.
"""

import hashlib
import json
from collections.abc import Mapping
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import func, insert, select, update

from runtime import Work

type OperationKind = Literal[
    "create_table",
    "change_table",
    "remove_table",
    "add_column",
    "change_column",
    "remove_column",
    "insert_row",
    "insert_rows",
    "update_rows",
    "delete_rows",
]


# Appendix A of the spec. A test pins it: changing it means changing the spec.
APPROVAL_REQUIRED: frozenset[OperationKind] = frozenset(
    {"create_table", "remove_table", "change_column", "remove_column", "update_rows", "delete_rows"}
)


class ApprovalError(Exception):
    """A change that needs approval has none for these exact arguments."""


def args_digest(args: Mapping[str, Any]) -> str:
    """Return the SHA-256 of a call's arguments, the same whatever their order."""
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def recorded_result(work: Work, run_id: UUID, tool_call_id: str) -> dict[str, Any] | None:
    """Return the result of a call that was already applied, or None."""
    operations = work.tables.operations
    result: dict[str, Any] | None = work.connection.scalar(
        select(operations.c.result).where(
            operations.c.run_id == run_id,
            operations.c.tool_call_id == tool_call_id,
            operations.c.status == "applied",
        )
    )
    return result


def record_operation(
    work: Work, run_id: UUID, tool_call_id: str, kind: OperationKind, args: Mapping[str, Any]
) -> UUID:
    """Record a write that needs no approval as applied, in the write's own transaction."""
    operations = work.tables.operations
    operation_id: UUID = work.connection.scalar(
        insert(operations)
        .values(
            run_id=run_id,
            seq=next_operation_seq(work, run_id),
            tool_call_id=tool_call_id,
            kind=kind,
            args=dict(args),
            args_digest=args_digest(args),
            status="applied",
            applied_at=work.changed_at,
        )
        .returning(operations.c.id)
    )
    return operation_id


def is_recorded(work: Work, run_id: UUID, tool_call_id: str) -> bool:
    """Tell whether the call already has an operation, whatever its status."""
    operations = work.tables.operations
    return (
        work.connection.scalar(
            select(operations.c.id).where(
                operations.c.run_id == run_id, operations.c.tool_call_id == tool_call_id
            )
        )
        is not None
    )


def propose_operation(
    work: Work,
    run_id: UUID,
    tool_call_id: str,
    kind: OperationKind,
    args: Mapping[str, Any],
    *,
    preview: Mapping[str, Any],
    target_rows: list[dict[str, Any]] | None,
) -> None:
    """Record a change that needs approval, with what it would do. Nothing is applied."""
    operations = work.tables.operations
    work.connection.execute(
        insert(operations).values(
            run_id=run_id,
            seq=next_operation_seq(work, run_id),
            tool_call_id=tool_call_id,
            kind=kind,
            args=dict(args),
            args_digest=args_digest(args),
            preview=dict(preview),
            target_rows=target_rows,
            status="proposed",
        )
    )


def claim_operation(work: Work, run_id: UUID, tool_call_id: str, args: Mapping[str, Any]) -> UUID:
    """Use up the approval of one call, in the transaction that makes its change.

    Args:
        work: The unit of work that makes the change. If it rolls back, so does the claim.
        run_id: The run.
        tool_call_id: The approved call.
        args: The arguments the call is about to run with.

    Returns:
        The operation's id.

    Raises:
        ApprovalError: If the call isn't approved, was already applied, or its
            arguments aren't the ones that were approved.
    """
    operations = work.tables.operations
    operation_id: UUID | None = work.connection.scalar(
        update(operations)
        .where(
            operations.c.run_id == run_id,
            operations.c.tool_call_id == tool_call_id,
            operations.c.status == "approved",
            operations.c.args_digest == args_digest(args),
        )
        .values(status="applied", applied_at=work.changed_at)
        .returning(operations.c.id)
    )
    if operation_id is None:
        raise ApprovalError("This change has no approval for these exact arguments.")
    return operation_id


def fail_operation(work: Work, run_id: UUID, tool_call_id: str, error: str) -> None:
    """Record that an approved change could not be made."""
    operations = work.tables.operations
    work.connection.execute(
        update(operations)
        .where(
            operations.c.run_id == run_id,
            operations.c.tool_call_id == tool_call_id,
            operations.c.status == "approved",
        )
        .values(status="failed", error=error)
    )


def drop_unfinished_operations(work: Work, run_id: UUID) -> None:
    """Cancel what an ending run proposed or got approved but never carried out."""
    operations = work.tables.operations
    work.connection.execute(
        update(operations)
        .where(operations.c.run_id == run_id, operations.c.status.in_(("proposed", "approved")))
        .values(status="cancelled")
    )


def next_operation_seq(work: Work, run_id: UUID) -> int:
    """Return the number of the run's next operation, holding the run's row until commit."""
    runs, operations = work.tables.runs, work.tables.operations
    work.connection.execute(
        select(runs.c.id).where(runs.c.id == run_id).with_for_update(key_share=True)
    )
    seq: int = work.connection.scalar(
        select(func.coalesce(func.max(operations.c.seq), 0) + 1).where(
            operations.c.run_id == run_id
        )
    )
    return seq


def store_result(work: Work, operation_id: UUID, result: Mapping[str, Any]) -> None:
    """Record what an applied operation returned."""
    operations = work.tables.operations
    work.connection.execute(
        update(operations).where(operations.c.id == operation_id).values(result=dict(result))
    )
