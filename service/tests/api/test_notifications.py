"""What admins are told about (architecture §6.6)."""

from uuid import UUID

import httpx

from tests.conftest import AddPerson, Connection
from tests.factories import insert_row, insert_run, insert_task, value_of


def user_id(postgresql: Connection, email: str) -> UUID:
    found = value_of(postgresql, "SELECT id FROM management.users WHERE email = %s", email)
    return UUID(str(found))


def notify(postgresql: Connection, person: UUID, title: str, **overrides: object) -> UUID:
    values = {"user_id": person, "kind": "run_failed", "title": title, "email_wanted": False}
    return insert_row(postgresql, "notifications", values | overrides)


async def test_people_see_only_their_own_newest_first(
    admin: httpx.AsyncClient, add_person: AddPerson, postgresql: Connection
) -> None:
    me = user_id(postgresql, "admin@example.com")
    run_id = insert_run(postgresql, insert_task(postgresql), status="failed")
    notify(postgresql, me, "First")
    notify(postgresql, add_person("admin").id, "Someone else's")
    notify(postgresql, me, "Second", body="Why it failed.", run_id=run_id)

    listed = (await admin.get("/api/notifications")).json()

    assert [n["title"] for n in listed["notifications"]] == ["Second", "First"]
    newest = listed["notifications"][0]
    assert (newest["kind"], newest["body"], newest["run_id"], newest["read_at"]) == (
        "run_failed",
        "Why it failed.",
        str(run_id),
        None,
    )


async def test_notifications_are_paged(admin: httpx.AsyncClient, postgresql: Connection) -> None:
    me = user_id(postgresql, "admin@example.com")
    for number in range(3):
        notify(postgresql, me, str(number))

    first = (await admin.get("/api/notifications", params={"limit": 2})).json()
    second = (
        await admin.get("/api/notifications", params={"limit": 2, "before": first["next"]})
    ).json()

    assert [n["title"] for n in first["notifications"]] == ["2", "1"]
    assert ([n["title"] for n in second["notifications"]], second["next"]) == (["0"], None)


async def test_reading_one_lowers_the_unread_count(
    admin: httpx.AsyncClient, add_person: AddPerson, postgresql: Connection
) -> None:
    me = user_id(postgresql, "admin@example.com")
    notify(postgresql, add_person("admin").id, "Someone else's")
    notify(postgresql, me, "First")
    second = notify(postgresql, me, "Second")

    assert (await admin.get("/api/notifications/unread-count")).json() == {"unread": 2}
    first_time = (await admin.post(f"/api/notifications/{second}/read")).json()["read_at"]
    again = (await admin.post(f"/api/notifications/{second}/read")).json()["read_at"]

    assert first_time == again is not None
    assert (await admin.get("/api/notifications/unread-count")).json() == {"unread": 1}


async def test_someone_elses_notification_is_not_found(
    admin: httpx.AsyncClient, add_person: AddPerson, postgresql: Connection
) -> None:
    theirs = notify(postgresql, add_person("admin").id, "Someone else's")

    assert (await admin.post(f"/api/notifications/{theirs}/read")).status_code == 404
    assert value_of(postgresql, "SELECT read_at FROM management.notifications") is None
