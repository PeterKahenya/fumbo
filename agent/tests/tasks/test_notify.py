"""Emailing notifications (§6.6, plan F7.1)."""

import time
from uuid import UUID

import httpx
import pytest

from crud.notifications import notify_admins
from mail import SmtpMailer
from runtime import Runtime, unit_of_work
from tasks.notify import email, email_notifications
from tests.conftest import TEST_ENVIRONMENT, Connection
from tests.doubles import RecordingMailer
from tests.factories import insert_row, insert_run, insert_task, insert_user

MAILPIT_API = "http://localhost:8025/api/v1"
MAILPIT_DEADLINE_SECONDS = 5


def _notify(runtime: Runtime, **refs: UUID) -> list[UUID]:
    with unit_of_work(runtime) as work:
        return notify_admins(work, "run_failed", title="Rates #1 failed", body="It broke.", **refs)


def _emailed(postgresql: Connection) -> list[bool]:
    rows = postgresql.execute(
        "SELECT emailed_at IS NOT NULL FROM management.notifications ORDER BY id"
    ).fetchall()
    return [row[0] for row in rows]


def test_each_notification_is_emailed_to_its_recipient_with_a_link(
    postgresql: Connection, runtime: Runtime, mailer: RecordingMailer
) -> None:
    insert_user(postgresql, "ada@example.com", "admin")
    run_id = insert_run(postgresql, insert_task(postgresql))
    ids = _notify(runtime, run_id=run_id)

    email_notifications(runtime, ids)

    [message] = mailer.sent
    assert message.to == "ada@example.com"
    assert message.subject == "Rates #1 failed"
    assert f"http://localhost:3000/runs/{run_id}" in message.body
    assert "It broke." in message.body
    assert _emailed(postgresql) == [True]


def test_an_approval_notification_links_to_the_approval(
    postgresql: Connection, runtime: Runtime, mailer: RecordingMailer
) -> None:
    insert_user(postgresql, "ada@example.com", "admin")
    run_id = insert_run(postgresql, insert_task(postgresql))
    approval_id = insert_row(
        postgresql,
        "approvals",
        {"run_id": run_id, "interrupt": "{}", "expires_at": "2026-12-18T16:30:00Z"},
    )
    ids = _notify(runtime, run_id=run_id, approval_id=approval_id)

    email_notifications(runtime, ids)

    assert f"http://localhost:3000/approvals/{approval_id}" in mailer.sent[0].body


def test_a_notification_already_emailed_is_skipped(
    postgresql: Connection, runtime: Runtime, mailer: RecordingMailer
) -> None:
    insert_user(postgresql, "ada@example.com", "admin")
    ids = _notify(runtime)

    email_notifications(runtime, ids)
    email_notifications(runtime, ids)

    assert len(mailer.sent) == 1


def test_an_smtp_failure_raises_and_leaves_the_notification_unemailed(
    postgresql: Connection, runtime: Runtime, mailer: RecordingMailer
) -> None:
    insert_user(postgresql, "ada@example.com", "admin")
    ids = _notify(runtime)
    mailer.fail = True

    with pytest.raises(OSError, match="hung up"):
        email_notifications(runtime, ids)

    assert _emailed(postgresql) == [False]


def test_the_email_task_retries_smtp_failures_with_backoff() -> None:
    assert email.max_retries is not None
    assert email.max_retries >= 3
    # celery-types leaves the retry options out of its stubs
    assert getattr(email, "retry_backoff")  # noqa: B009
    assert OSError in getattr(email, "autoretry_for")  # noqa: B009


def test_the_smtp_mailer_delivers_to_a_real_mail_server(runtime: Runtime) -> None:
    subject = f"Fumbo test {time.time_ns()}"
    mailer = SmtpMailer(runtime.settings)

    from mail import Email

    mailer.send(Email(to="ada@example.com", subject=subject, body="Hello."))

    deadline = time.monotonic() + MAILPIT_DEADLINE_SECONDS
    found: list[dict[str, object]] = []
    while not found and time.monotonic() < deadline:
        response = httpx.get(f"{MAILPIT_API}/search", params={"query": f'subject:"{subject}"'})
        found = response.json()["messages"]
    assert found
    assert found[0]["From"] == {"Name": "", "Address": TEST_ENVIRONMENT["EMAIL_FROM"]}
