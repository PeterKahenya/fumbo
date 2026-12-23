"""What runs ask admins to approve, and every write operation a run performs."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, pg_enum

type ApprovalStatus = Literal["pending", "decided", "timed_out", "cancelled"]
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
type OperationStatus = Literal[
    "proposed", "approved", "rejected", "timed_out", "cancelled", "applied", "failed"
]


class Approval(Base):
    """A pause of a run that waits for an admin."""

    __tablename__ = "approvals"
    __table_args__ = (
        Index("approvals_status_expires_at", "status", "expires_at"),
        Index("approvals_run", "run_id"),
    )

    id: Mapped[NewId]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("management.runs.id"))
    status: Mapped[ApprovalStatus] = mapped_column(
        pg_enum(ApprovalStatus, "approval_status"), server_default="pending"
    )
    interrupt: Mapped[dict[str, Any]]
    requested_at: Mapped[CreatedAt]
    expires_at: Mapped[datetime]
    resolved_at: Mapped[datetime | None]


class Operation(Base):
    """One write operation of a run: proposed, decided on, applied."""

    __tablename__ = "operations"
    __table_args__ = (
        UniqueConstraint("run_id", "tool_call_id"),
        Index("operations_result_table", text("(result ->> 'table_id')"), "applied_at"),
        Index("operations_approval", "approval_id"),
    )

    id: Mapped[NewId]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("management.runs.id"))
    approval_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.approvals.id"))
    seq: Mapped[int]
    tool_call_id: Mapped[str]
    kind: Mapped[OperationKind] = mapped_column(pg_enum(OperationKind, "operation_kind"))
    args: Mapped[dict[str, Any]]
    args_digest: Mapped[str]
    preview: Mapped[dict[str, Any] | None]
    target_rows: Mapped[list[Any] | None]
    status: Mapped[OperationStatus] = mapped_column(pg_enum(OperationStatus, "operation_status"))
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    decided_at: Mapped[datetime | None]
    feedback: Mapped[str | None]
    result: Mapped[dict[str, Any] | None]
    error: Mapped[str | None]
    created_at: Mapped[CreatedAt]
    applied_at: Mapped[datetime | None]
