"""Notifications for admins, which may also be emailed (architecture §6.6)."""

from typing import Literal
from uuid import UUID

from sqlalchemy import insert, select

from runtime import Work

type NotificationKind = Literal[
    "approval_needed", "run_failed", "approval_timed_out", "unhandled_file"
]

ADMIN_ROLES = ("superuser", "admin")

_EMAIL_SETTINGS: dict[NotificationKind, str] = {
    "approval_needed": "email_on_approval_needed",
    "run_failed": "email_on_run_failed",
    "approval_timed_out": "email_on_approval_timeout",
    "unhandled_file": "email_on_unhandled_file",
}


def notify_admins(
    work: Work,
    kind: NotificationKind,
    *,
    title: str,
    body: str = "",
    run_id: UUID | None = None,
    approval_id: UUID | None = None,
    file_id: UUID | None = None,
) -> list[UUID]:
    """Notify every active admin, the superuser included, and queue their emails.

    Whether each notification is emailed is copied from the kind's email setting
    now, so changing the setting later doesn't change notifications already made.
    Those to be emailed are sent to `notify.email` once the transaction commits.

    Args:
        work: The unit of work to create the notifications in.
        kind: What happened.
        title: The one-line title, naming a run by its task and number.
        body: More detail, shown under the title and in the email.
        run_id: The run it's about, if any.
        approval_id: The approval it's about, if any. Emails then link to it.
        file_id: The file it's about, if any.

    Returns:
        The new notifications' ids, one per admin.
    """
    users, settings = work.tables.users, work.tables.system_settings
    notifications = work.tables.notifications
    email_wanted = bool(work.connection.scalar(select(settings.c[_EMAIL_SETTINGS[kind]])))
    admins = work.connection.scalars(
        select(users.c.id).where(users.c.role.in_(ADMIN_ROLES), users.c.is_active)
    ).all()
    if not admins:
        return []
    ids = list(
        work.connection.scalars(
            insert(notifications).returning(notifications.c.id),
            [
                {
                    "user_id": admin,
                    "kind": kind,
                    "title": title,
                    "body": body,
                    "run_id": run_id,
                    "approval_id": approval_id,
                    "file_id": file_id,
                    "email_wanted": email_wanted,
                }
                for admin in admins
            ],
        )
    )
    if email_wanted:
        work.send("notify.email", *sorted(str(i) for i in ids))
    return ids


def run_name(work: Work, run_id: UUID) -> str:
    """Return how people see a run: its task's name and its number, as in "Rates #148"."""
    runs, tasks = work.tables.runs, work.tables.tasks
    row = work.connection.execute(
        select(tasks.c.name, runs.c.number)
        .join(tasks, tasks.c.id == runs.c.task_id)
        .where(runs.c.id == run_id)
    ).one()
    return f"{row.name} #{row.number}"
