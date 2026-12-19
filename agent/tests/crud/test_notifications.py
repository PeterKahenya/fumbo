"""Notifications for admins, and the emails that go with them (§6.6, plan F7.1)."""

from uuid import UUID

import pytest

from crud.notifications import notify_admins, run_name
from runtime import Runtime, unit_of_work
from tests.conftest import Connection
from tests.doubles import RecordingSender
from tests.factories import insert_run, insert_task, insert_user, update_settings


@pytest.fixture
def people(postgresql: Connection) -> dict[str, UUID]:
    """A superuser, an admin, an inactive admin and an explorer."""
    return {
        "superuser": insert_user(postgresql, "root@example.com", "superuser"),
        "admin": insert_user(postgresql, "ada@example.com", "admin"),
        "inactive": insert_user(postgresql, "old@example.com", "admin", is_active=False),
        "explorer": insert_user(postgresql, "eve@example.com", "explorer"),
    }


def _notifications(postgresql: Connection) -> list[tuple[object, ...]]:
    rows = postgresql.execute(
        "SELECT user_id, kind, title, email_wanted FROM management.notifications ORDER BY user_id"
    ).fetchall()
    return [tuple(row) for row in rows]


def test_every_active_admin_and_the_superuser_is_notified(
    postgresql: Connection, runtime: Runtime, people: dict[str, UUID]
) -> None:
    with unit_of_work(runtime) as work:
        notify_admins(work, "unhandled_file", title="No task handles a.pdf")

    recipients = {row[0] for row in _notifications(postgresql)}
    assert recipients == {people["superuser"], people["admin"]}


@pytest.mark.parametrize("email_on", [True, False])
def test_email_wanted_copies_the_kinds_email_setting_at_that_moment(
    postgresql: Connection, runtime: Runtime, people: dict[str, UUID], email_on: bool
) -> None:
    update_settings(postgresql, email_on_run_failed=email_on)

    with unit_of_work(runtime) as work:
        notify_admins(work, "run_failed", title="Rates #3 failed")
    update_settings(postgresql, email_on_run_failed=not email_on)

    assert {row[3] for row in _notifications(postgresql)} == {email_on}


def test_notifications_that_want_email_are_sent_to_notify_email_after_commit(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    people: dict[str, UUID],
) -> None:
    with unit_of_work(runtime) as work:
        ids = notify_admins(work, "unhandled_file", title="No task handles a.pdf")
        assert sender.sent == []

    assert sender.sent == [("notify.email", tuple(sorted(str(i) for i in ids)))]


def test_no_email_is_sent_when_the_kinds_setting_is_off(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    people: dict[str, UUID],
) -> None:
    update_settings(postgresql, email_on_unhandled_file=False)

    with unit_of_work(runtime) as work:
        notify_admins(work, "unhandled_file", title="No task handles a.pdf")

    assert sender.sent == []


def test_a_run_is_named_by_its_task_and_number(postgresql: Connection, runtime: Runtime) -> None:
    task_id = insert_task(postgresql, name="CBK weekly bulletin")
    insert_run(postgresql, task_id)
    run_id = insert_run(postgresql, task_id)

    with unit_of_work(runtime) as work:
        assert run_name(work, run_id) == "CBK weekly bulletin #2"
