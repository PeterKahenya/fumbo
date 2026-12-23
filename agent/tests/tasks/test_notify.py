"""Emailing notifications (§6.6, plan F7.1)."""

import time
from uuid import UUID

import httpx
import pytest

from crud.notifications import notify_admins
from mail import Email, SmtpMailer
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


def test_a_refused_address_does_not_keep_the_others_from_their_email(
    postgresql: Connection, runtime: Runtime, mailer: RecordingMailer
) -> None:
    for name in ("ada", "ben", "cat"):
        insert_user(postgresql, f"{name}@example.com", "admin")
    ids = _notify(runtime)
    mailer.refuses = {"ada@example.com"}

    with pytest.raises(OSError, match="No such user"):  # so the task tries it again later
        email_notifications(runtime, ids)

    assert sorted(message.to for message in mailer.sent) == ["ben@example.com", "cat@example.com"]


def test_the_email_task_retries_smtp_failures_with_backoff() -> None:
    assert email.max_retries is not None
    assert email.max_retries >= 3
    # celery-types leaves the retry options out of its stubs
    assert getattr(email, "retry_backoff")  # noqa: B009
    assert OSError in getattr(email, "autoretry_for")  # noqa: B009


def _delivered(text: str) -> dict[str, object]:
    """Wait for the message with `text` in its subject to reach Mailpit."""
    deadline = time.monotonic() + MAILPIT_DEADLINE_SECONDS
    found: list[dict[str, object]] = []
    while not found and time.monotonic() < deadline:
        response = httpx.get(f"{MAILPIT_API}/search", params={"query": f'subject:"{text}"'})
        found = response.json()["messages"]
    assert found
    return found[0]


def test_the_smtp_mailer_delivers_to_a_real_mail_server(runtime: Runtime) -> None:
    subject = f"Fumbo test {time.time_ns()}"
    mailer = SmtpMailer(runtime.settings)

    mailer.send(Email(to="ada@example.com", subject=subject, body="Hello."))

    assert _delivered(subject)["From"] == {"Name": "", "Address": TEST_ENVIRONMENT["EMAIL_FROM"]}


def test_a_line_break_in_a_subject_does_not_stop_the_email(runtime: Runtime) -> None:
    """A file's name can hold one, and is part of some subjects."""
    unique = time.time_ns()

    SmtpMailer(runtime.settings).send(
        Email(to="ada@example.com", subject=f"No task handles {unique}\nb.csv", body="Hello.")
    )

    assert _delivered(str(unique))["Subject"] == f"No task handles {unique} b.csv"
