"""What admins are told about, in the app and by email. The agent writes them."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, pg_enum

type NotificationKind = Literal[
    "approval_needed", "run_failed", "approval_timed_out", "unhandled_file"
]


class Notification(Base):
    """One message to one admin."""

    __tablename__ = "notifications"
    __table_args__ = (Index("notifications_user_created_at", "user_id", text("created_at DESC")),)

    id: Mapped[NewId]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("management.users.id"))
    kind: Mapped[NotificationKind] = mapped_column(pg_enum(NotificationKind, "notification_kind"))
    title: Mapped[str]
    body: Mapped[str] = mapped_column(server_default="")
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.runs.id"))
    approval_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.approvals.id"))
    file_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.files.id"))
    email_wanted: Mapped[bool]
    emailed_at: Mapped[datetime | None]
    read_at: Mapped[datetime | None]
    created_at: Mapped[CreatedAt]
