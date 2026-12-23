"""System settings, setup and self sign-up (spec 1, 3, 4)."""

import asyncio

import httpx
import pytest

from tests.conftest import AddPerson, Connection, wait_until_blocked

NEW_PASSWORD = "a brand new password"
DEFAULTS = {
    "is_setup_complete": False,
    "setup_completed_at": None,
    "self_signup_enabled": False,
    "watch_interval_seconds": 60,
    "approval_timeout_minutes": 60,
    "email_on_approval_needed": True,
    "email_on_run_failed": True,
    "email_on_approval_timeout": True,
    "email_on_unhandled_file": True,
    "new_table_visibility": "granted",
}


async def test_the_settings_start_with_the_defaults(admin: httpx.AsyncClient) -> None:
    settings = (await admin.get("/api/settings")).json()

    assert {name: settings[name] for name in DEFAULTS} == DEFAULTS


async def test_an_admin_changes_only_the_settings_they_send(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    change = {
        "watch_interval_seconds": 15,
        "email_on_run_failed": False,
        "new_table_visibility": "all",
    }

    response = await admin.patch("/api/settings", json=change)

    assert response.status_code == 200
    saved = (await admin.get("/api/settings")).json()
    assert {name: saved[name] for name in DEFAULTS} == DEFAULTS | change
    row = postgresql.execute(
        "SELECT u.email, s.updated_at > u.created_at FROM management.system_settings s"
        " JOIN management.users u ON u.id = s.updated_by"
    ).fetchone()
    assert row == ("admin@example.com", True)


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"watch_interval_seconds": 14}, "watch_interval_seconds"),
        ({"watch_interval_seconds": 86_401}, "watch_interval_seconds"),
        ({"watch_interval_seconds": None}, "watch_interval_seconds"),
        ({"approval_timeout_minutes": 0}, "approval_timeout_minutes"),
        ({"approval_timeout_minutes": 7 * 24 * 60 + 1}, "approval_timeout_minutes"),
        ({"new_table_visibility": "nobody"}, "new_table_visibility"),
        ({"is_setup_complete": True}, "is_setup_complete"),
    ],
)
async def test_a_setting_outside_its_limits_is_refused(
    admin: httpx.AsyncClient, change: dict[str, object], field: str
) -> None:
    response = await admin.patch("/api/settings", json=change)

    assert response.status_code == 422
    assert list(response.json()["fields"]) == [field]


async def test_only_the_superuser_can_open_sign_up(
    admin: httpx.AsyncClient, superuser: httpx.AsyncClient
) -> None:
    refused = await admin.patch(
        "/api/settings", json={"self_signup_enabled": True, "watch_interval_seconds": 30}
    )
    assert (refused.status_code, refused.json()["code"]) == (403, "superuser_only")
    unchanged = (await admin.get("/api/settings")).json()
    assert (unchanged["self_signup_enabled"], unchanged["watch_interval_seconds"]) == (False, 60)

    allowed = await superuser.patch("/api/settings", json={"self_signup_enabled": True})
    assert (allowed.status_code, allowed.json()["self_signup_enabled"]) == (200, True)


async def test_setup_is_completed_once(admin: httpx.AsyncClient) -> None:
    first = await admin.post("/api/setup/complete")
    assert first.status_code == 200
    assert first.json()["is_setup_complete"] is True

    second = await admin.post("/api/setup/complete")

    assert second.json()["setup_completed_at"] == first.json()["setup_completed_at"] is not None


async def test_two_admins_completing_setup_at_once_keep_the_first_time(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    postgresql.execute(
        "UPDATE management.system_settings"
        " SET is_setup_complete = true, setup_completed_at = '2026-12-01T08:00:00Z'"
    )

    second = asyncio.create_task(admin.post("/api/setup/complete"))
    await wait_until_blocked(postgresql)
    postgresql.commit()

    assert (await second).json()["setup_completed_at"] == "2026-12-01T08:00:00Z"


async def test_who_completed_setup_is_recorded(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    await admin.post("/api/setup/complete")

    row = postgresql.execute(
        "SELECT u.email FROM management.system_settings s"
        " JOIN management.users u ON u.id = s.updated_by"
    ).fetchone()
    assert row == ("admin@example.com",)


# --- Self sign-up --------------------------------------------------------------------------


async def _sign_up(
    client: httpx.AsyncClient, email: str = "jane@example.com", password: str = NEW_PASSWORD
) -> httpx.Response:
    body = {"name": "Jane Doe", "email": email, "password": password}
    return await client.post("/api/auth/signup", json=body)


async def test_the_sign_in_page_learns_only_whether_sign_up_is_open(
    client: httpx.AsyncClient, superuser: httpx.AsyncClient
) -> None:
    assert (await client.get("/api/auth/config")).json() == {"self_signup_enabled": False}

    await superuser.patch("/api/settings", json={"self_signup_enabled": True})

    assert (await client.get("/api/auth/config")).json() == {"self_signup_enabled": True}


async def test_nobody_can_sign_up_while_it_is_closed(client: httpx.AsyncClient) -> None:
    response = await _sign_up(client)

    assert (response.status_code, response.json()["code"]) == (403, "signup_closed")


async def test_someone_who_signs_up_is_an_explorer_and_signed_in(
    client: httpx.AsyncClient, superuser: httpx.AsyncClient
) -> None:
    await superuser.patch("/api/settings", json={"self_signup_enabled": True})

    response = await _sign_up(client, "Jane@Example.com")

    assert response.status_code == 201
    assert response.json()["role"] == "explorer"
    me = (await client.get("/api/auth/me")).json()
    assert (me["name"], me["email"]) == ("Jane Doe", "jane@example.com")


async def test_signing_up_refuses_a_taken_email_and_a_short_password(
    client: httpx.AsyncClient, superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    await superuser.patch("/api/settings", json={"self_signup_enabled": True})
    add_person(email="jane@example.com")

    taken = await _sign_up(client)
    short = await _sign_up(client, "sam@example.com", "short")

    assert (taken.status_code, taken.json()["code"]) == (409, "email_taken")
    assert (short.status_code, list(short.json()["fields"])) == (422, ["password"])


async def test_the_settings_say_who_changed_them_last(admin: httpx.AsyncClient) -> None:
    assert (await admin.get("/api/settings")).json()["updated_by"] is None

    changed = await admin.patch("/api/settings", json={"watch_interval_seconds": 30})

    assert changed.json()["updated_by"] == "admin@example.com"
    assert (await admin.get("/api/settings")).json() == changed.json()
