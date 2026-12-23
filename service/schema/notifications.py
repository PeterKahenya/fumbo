"""What admins are told about."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models.notifications import NotificationKind


class NotificationOut(BaseModel):
    """One message to the caller, with what it's about."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: NotificationKind
    title: str
    body: str
    run_id: UUID | None
    approval_id: UUID | None
    file_id: UUID | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    """The caller's notifications, newest first."""

    notifications: list[NotificationOut]
    next: UUID | None
    """Pass it as `before` to get the next page; empty on the last."""


class UnreadCount(BaseModel):
    """How many of the caller's notifications are unread."""

    unread: int
