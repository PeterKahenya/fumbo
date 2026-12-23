"""Reading notifications. The agent writes them (architecture §6.6)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from errors import not_found
from models import Notification
from utils.pagination import cut_page


async def list_notifications(
    session: AsyncSession, user_id: UUID, *, before: UUID | None, limit: int
) -> tuple[Sequence[Notification], bool]:
    """Return a page of a user's notifications, newest first, and whether there are more."""
    query = (
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.id.desc())  # ids sort by when they were made
        .limit(limit + 1)
    )
    if before is not None:
        query = query.where(Notification.id < before)
    return cut_page((await session.scalars(query)).all(), limit)


async def count_unread(session: AsyncSession, user_id: UUID) -> int:
    """Return how many of a user's notifications are unread."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


async def mark_read(session: AsyncSession, user_id: UUID, notification_id: UUID) -> Notification:
    """Mark a user's notification as read, unless it already is.

    Raises:
        ApiError: 404 if they have no such notification.
    """
    notification = await session.get(Notification, notification_id)
    if notification is None or notification.user_id != user_id:
        raise not_found("That notification")
    notification.read_at = notification.read_at or datetime.now(UTC)
    return notification
