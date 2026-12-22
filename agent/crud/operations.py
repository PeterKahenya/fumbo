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
            applied_at=func.now(),
        )
        .returning(operations.c.id)
    )
    return operation_id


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
