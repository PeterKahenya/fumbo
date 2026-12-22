"""Emailing notifications (architecture §6.6)."""

import logging
import smtplib
from uuid import UUID

from celery import shared_task
from sqlalchemy import func, select, update

from mail import Email
from runtime import Runtime, unit_of_work, worker_runtime

logger = logging.getLogger(__name__)

EMAIL_MAX_RETRIES = 8  # with backoff, about an hour of retries before giving up
EMAIL_RETRY_BACKOFF_MAX_SECONDS = 15 * 60


def email_notifications(runtime: Runtime, notification_ids: list[UUID]) -> None:
    """Email each notification that hasn't been emailed yet, with a link into Fumbo.

    Each notification is marked emailed in its own transaction right after it's
    sent, so a failure part-way leaves the rest to be retried and never sends one twice
    because of a retry.

    Args:
        runtime: The worker's runtime.
        notification_ids: The notifications to email.

    Raises:
        OSError: If the mail server can't be reached, or refused a message. The others
            were still sent, and the Celery task retries this one with backoff.
    """
    refused: list[smtplib.SMTPException] = []
    for notification_id in notification_ids:
        try:
            _email(runtime, notification_id)
        except smtplib.SMTPException as e:
            logger.warning("The mail server refused an email: %s", e)
            refused.append(e)
    if refused:
        raise refused[0]


def _email(runtime: Runtime, notification_id: UUID) -> None:
    """Email one notification and mark it as emailed, unless it already is."""
    base_url = str(runtime.settings.public_base_url).rstrip("/")
    with unit_of_work(runtime) as work:
        notifications, users = work.tables.notifications, work.tables.users
        row = work.connection.execute(
            select(
                users.c.email,
                notifications.c.title,
                notifications.c.body,
                notifications.c.run_id,
                notifications.c.approval_id,
            )
            .join(users, users.c.id == notifications.c.user_id)
            .where(notifications.c.id == notification_id, notifications.c.emailed_at.is_(None))
            .with_for_update(of=notifications, skip_locked=True)
        ).one_or_none()
        if row is None:
            return
        if row.approval_id is not None:
            link = f"{base_url}/approvals/{row.approval_id}"
        elif row.run_id is not None:
            link = f"{base_url}/runs/{row.run_id}"
        else:
            link = f"{base_url}/tasks"
        body = "\n\n".join(part for part in (row.body, f"Open it in Fumbo: {link}") if part)
        runtime.mailer.send(Email(to=row.email, subject=row.title, body=body))
        work.connection.execute(
            update(notifications)
            .where(notifications.c.id == notification_id)
            .values(emailed_at=func.now())
        )


@shared_task(
    name="notify.email",
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_backoff_max=EMAIL_RETRY_BACKOFF_MAX_SECONDS,
    max_retries=EMAIL_MAX_RETRIES,
)
def email(*notification_ids: str) -> None:
    """Celery task: email the given notifications."""
    email_notifications(worker_runtime(), [UUID(i) for i in notification_ids])
