"""The bell: what the caller has been told about (architecture §6.6)."""

from uuid import UUID

from fastapi import APIRouter, Depends

from crud.notifications import count_unread, list_notifications, mark_read
from dependencies import CurrentUser, WorkDep, require_role
from models import Notification
from schema.base import PageSize
from schema.notifications import NotificationList, NotificationOut, UnreadCount

router = APIRouter(
    prefix="/notifications", tags=["Notifications"], dependencies=[Depends(require_role("admin"))]
)


@router.get("")
async def read_notifications(
    user: CurrentUser, work: WorkDep, before: UUID | None = None, limit: PageSize = 20
) -> NotificationList:
    """List the caller's notifications, newest first."""
    page, has_more = await list_notifications(work.session, user.id, before=before, limit=limit)
    return NotificationList(
        notifications=[NotificationOut.model_validate(notification) for notification in page],
        next=page[-1].id if has_more else None,
    )


@router.get("/unread-count")
async def read_unread_count(user: CurrentUser, work: WorkDep) -> UnreadCount:
    """Count the caller's unread notifications."""
    return UnreadCount(unread=await count_unread(work.session, user.id))


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def read_notification(
    notification_id: UUID, user: CurrentUser, work: WorkDep
) -> Notification:
    """Mark one of the caller's notifications as read."""
    return await mark_read(work.session, user.id, notification_id)
