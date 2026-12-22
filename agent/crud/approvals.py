"""Approvals: opening one when a run pauses, and reading what was decided (§5.7)."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import func, insert, select, update

from crud.events import append_event
from crud.notifications import notify_admins, run_name
from runtime import Work

_IN_WORDS = {
    "create_table": "Create a table",
    "remove_table": "Remove a table",
    "change_column": "Change a column",
    "remove_column": "Remove a column",
    "update_rows": "Correct stored rows",
    "delete_rows": "Delete stored rows",
}


def open_approval(work: Work, run_id: UUID, interrupt: Any) -> UUID:
    """Ask the admins about a paused run's proposed operations.

    In one transaction, the approval is stored with its expiry, the operations are
    attached to it, the run starts waiting and the admins are notified.

    Args:
        work: The unit of work.
        run_id: The run that paused.
        interrupt: What the agent paused with, kept with the approval.

    Returns:
        The approval's id.
    """
    runs, approvals, operations = work.tables.runs, work.tables.approvals, work.tables.operations
    minutes = work.connection.scalar(select(work.tables.system_settings.c.approval_timeout_minutes))
    approval = work.connection.execute(
        insert(approvals)
        .values(
            run_id=run_id,
            interrupt=interrupt,
            requested_at=func.now(),
            expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, minutes),
        )
        .returning(approvals.c.id, approvals.c.expires_at)
    ).one()
    work.connection.execute(
        update(operations)
        .where(
            operations.c.run_id == run_id,
            operations.c.status == "proposed",
            operations.c.approval_id.is_(None),
        )
        .values(approval_id=approval.id)
    )
    work.connection.execute(
        update(runs)
        .where(runs.c.id == run_id, runs.c.status == "running")
        .values(status="awaiting_approval")
    )
    previews = work.connection.scalars(
        select(operations.c.preview)
        .where(operations.c.approval_id == approval.id)
        .order_by(operations.c.seq)
    )
    append_event(
        work,
        run_id,
        "approval",
        approval_payload(work, approval.id) | {"expires_at": approval.expires_at.isoformat()},
    )
    append_event(work, run_id, "status", {"status": "awaiting_approval"})
    notify_admins(
        work,
        "approval_needed",
        title=f"{run_name(work, run_id)} needs your decision",
        body="\n".join(_in_words(preview) for preview in previews),
        run_id=run_id,
        approval_id=approval.id,
    )
    return UUID(str(approval.id))


def _in_words(preview: Mapping[str, Any]) -> str:
    subject = preview["table_title"]
    if "column_title" in preview:
        subject = f"{preview['column_title']} in {subject}"
    return f"{_IN_WORDS[preview['change']]}: {subject}. {preview['reason']}"


def approval_payload(work: Work, approval_id: UUID) -> dict[str, JsonValue]:
    """Return the `approval` event for an approval as it stands: its status and operations."""
    approvals, operations = work.tables.approvals, work.tables.operations
    status = work.connection.scalar(select(approvals.c.status).where(approvals.c.id == approval_id))
    rows = work.connection.execute(
        select(operations.c.id, operations.c.kind, operations.c.status)
        .where(operations.c.approval_id == approval_id)
        .order_by(operations.c.seq)
    )
    return {
        "approval_id": str(approval_id),
        "status": status,
        "operations": [{"id": str(r.id), "kind": r.kind, "status": r.status} for r in rows],
    }


def read_decisions(
    work: Work, run_id: UUID, tool_call_ids: Sequence[str]
) -> list[dict[str, Any]] | None:
    """Return the decision on each proposed call, as the agent resumes with them.

    Args:
        work: The unit of work.
        run_id: The run that paused.
        tool_call_ids: The calls it paused on, in order.

    Returns:
        An `approve`, or a `reject` with a message for the model, per call; None while
        any of them is still waiting for a decision.
    """
    operations = work.tables.operations
    rows = {
        row.tool_call_id: row
        for row in work.connection.execute(
            select(operations.c.tool_call_id, operations.c.status, operations.c.feedback).where(
                operations.c.run_id == run_id, operations.c.tool_call_id.in_(tool_call_ids)
            )
        )
    }
    if any(rows[i].status == "proposed" for i in tool_call_ids):
        return None
    return [_decision(rows[i].status, rows[i].feedback) for i in tool_call_ids]


def _decision(status: str, feedback: str | None) -> dict[str, Any]:
    if status == "timed_out":
        message = "No admin decided in time, so this change was not made. Carry on without it."
    elif status in ("rejected", "cancelled") and feedback:
        message = f"An admin rejected this change, so it was not made. They said: {feedback}"
    elif status in ("rejected", "cancelled"):
        message = (
            "An admin rejected this change, so it was not made. "
            "Carry on without it, and don't propose it again."
        )
    else:
        return {"type": "approve"}
    return {"type": "reject", "message": message}
