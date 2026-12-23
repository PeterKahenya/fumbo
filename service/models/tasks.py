"""Extraction tasks, and the files they read."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, UpdatedAt, pg_enum

type TaskSource = Literal["file", "web_page", "watched"]
type TriggerKind = Literal["one_off", "recurring", "file_arrival"]
type FileOrigin = Literal["upload", "watched"]
type FileStatus = Literal["new", "handled", "unhandled", "ignored"]


class File(Base):
    """An uploaded file, or one that arrived in the watched folder."""

    __tablename__ = "files"
    __table_args__ = (UniqueConstraint("origin", "path", "sha256"),)

    id: Mapped[NewId]
    origin: Mapped[FileOrigin] = mapped_column(pg_enum(FileOrigin, "file_origin"))
    path: Mapped[str]
    """Relative to the files root."""
    original_name: Mapped[str]
    sha256: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    mime_type: Mapped[str | None]
    status: Mapped[FileStatus] = mapped_column(
        pg_enum(FileStatus, "file_status"), server_default="new"
    )
    uploaded_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    discovered_at: Mapped[CreatedAt]


class Task(Base):
    """What to read, when, and what to tell the agent about it."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "(trigger = 'file_arrival') = (source = 'watched')", name="file_arrival_iff_watched"
        ),
        CheckConstraint(
            "source <> 'watched' OR watch_pattern IS NOT NULL", name="watched_has_pattern"
        ),
        CheckConstraint("trigger <> 'recurring' OR cron IS NOT NULL", name="recurring_has_cron"),
        CheckConstraint("source <> 'web_page' OR source_url IS NOT NULL", name="web_page_has_url"),
        CheckConstraint(
            "source <> 'file' OR num_nonnulls(upload_id, source_path) = 1",
            name="file_has_one_location",
        ),
        Index(
            "tasks_name_unique", "name", unique=True, postgresql_where=text("deleted_at IS NULL")
        ),
    )

    id: Mapped[NewId]
    name: Mapped[str]
    description: Mapped[str] = mapped_column(server_default="")
    source: Mapped[TaskSource] = mapped_column(pg_enum(TaskSource, "task_source"))
    upload_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.files.id"))
    source_path: Mapped[str | None]
    source_url: Mapped[str | None]
    watch_pattern: Mapped[str | None]
    trigger: Mapped[TriggerKind] = mapped_column(pg_enum(TriggerKind, "trigger_kind"))
    cron: Mapped[str | None]
    timezone: Mapped[str] = mapped_column(server_default="UTC")
    next_run_at: Mapped[datetime | None]
    last_run_number: Mapped[int] = mapped_column(server_default=text("0"))
    special_instructions: Mapped[str] = mapped_column(server_default="")
    is_enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
    deleted_at: Mapped[datetime | None]
    """A deleted task keeps its row, and so its runs' history."""
