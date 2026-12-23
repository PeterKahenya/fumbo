"""Runs of tasks, what they read, their logs and their rollbacks."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, pg_enum

type SourceKind = Literal["file", "web_page"]
type RunTrigger = Literal["one_off", "recurring", "file_arrival", "rerun"]
type RunStatus = Literal[
    "queued", "running", "awaiting_approval", "completed", "failed", "rolled_back", "cancelled"
]
type RunEventType = Literal[
    "status",
    "message",
    "tool_call",
    "tool_result",
    "plan",
    "values",
    "approval",
    "error",
    "summary",
    "rollback",
]
type RollbackStatus = Literal[
    "planning", "awaiting_confirmation", "cancelled", "running", "completed", "failed"
]


class Source(Base):
    """Exactly what a run read, kept by its hash."""

    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("sha256", "origin_uri"),)

    id: Mapped[NewId]
    kind: Mapped[SourceKind] = mapped_column(pg_enum(SourceKind, "source_kind"))
    origin_uri: Mapped[str]
    sha256: Mapped[str]
    snapshot_path: Mapped[str]
    mime_type: Mapped[str | None]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sections: Mapped[list[Any]] = mapped_column(server_default="[]")
    retrieved_at: Mapped[CreatedAt]


class Run(Base):
    """One run of a task. Its id is also the agent's conversation id."""

    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint("task_id", "number"),
        Index(
            "runs_one_active_per_task",
            "task_id",
            unique=True,
            postgresql_where=text(
                "status IN ('running', 'awaiting_approval')"
                " OR (status = 'queued' AND dispatched_at IS NOT NULL)"
            ),
        ),
        Index("runs_status_queued_at", "status", "queued_at"),
        Index("runs_task_queued_at", "task_id", text("queued_at DESC")),
    )

    id: Mapped[NewId]
    task_id: Mapped[UUID] = mapped_column(ForeignKey("management.tasks.id"))
    number: Mapped[int]
    trigger: Mapped[RunTrigger] = mapped_column(pg_enum(RunTrigger, "run_trigger"))
    trigger_file_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.files.id"))
    rerun_of_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.runs.id"))
    triggered_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    source_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.sources.id"))
    status: Mapped[RunStatus] = mapped_column(
        pg_enum(RunStatus, "run_status"), server_default="queued"
    )
    queued_at: Mapped[CreatedAt]
    dispatched_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    heartbeat_at: Mapped[datetime | None]
    recoveries: Mapped[int] = mapped_column(server_default=text("0"))
    cancel_requested_at: Mapped[datetime | None]
    cancelled_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    finished_at: Mapped[datetime | None]
    error: Mapped[str | None]
    summary: Mapped[dict[str, Any] | None]


class RunEvent(Base):
    """One entry of a run's log, numbered 1, 2, 3 within the run."""

    __tablename__ = "run_events"
    __table_args__ = (UniqueConstraint("run_id", "seq"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("management.runs.id"))
    seq: Mapped[int]
    type: Mapped[RunEventType] = mapped_column(pg_enum(RunEventType, "run_event_type"))
    payload: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    created_at: Mapped[CreatedAt]


class Rollback(Base):
    """An admin's request to undo a run."""

    __tablename__ = "rollbacks"
    __table_args__ = (Index("rollbacks_run", "run_id"),)

    id: Mapped[NewId]
    run_id: Mapped[UUID] = mapped_column(ForeignKey("management.runs.id"))
    status: Mapped[RollbackStatus] = mapped_column(
        pg_enum(RollbackStatus, "rollback_status"), server_default="planning"
    )
    plan: Mapped[dict[str, Any] | None]
    requested_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    requested_at: Mapped[CreatedAt]
    confirmed_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    confirmed_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    heartbeat_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    error: Mapped[str | None]
