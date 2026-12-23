"""Signing in and out, and sessions (architecture §6.1)."""

import asyncio
import logging
import uuid
from http.cookies import SimpleCookie

import httpx
import pytest
import time_machine
from fastapi import FastAPI

import security
from config import Settings
from main import create_app
from tests.conftest import (
    PASSWORD,
    PASSWORD_HASH,
    AddPerson,
    Connection,
    make_client,
    sign_in,
    wait_until_blocked,
)
from tests.doubles import RecordingSender

WRONG = {"code": "wrong_credentials", "message": "That email and password don't match."}


async def _login(client: httpx.AsyncClient, email: str, password: str = PASSWORD) -> httpx.Response:
    return await client.post("/api/auth/login", json={"email": email, "password": password})


# --- Signing in ----------------------------------------------------------------------------


async def test_signing_in_answers_with_the_user_and_starts_a_session(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person("admin", email="jane@example.com", name="Jane Doe")

    response = await _login(client, "jane@example.com")

    assert response.status_code == 200
    assert response.json() == {
        "id": str(jane.id),
        "email": "jane@example.com",
        "name": "Jane Doe",
        "role": "admin",
        "must_change_password": False,
    }
    assert (await client.get("/api/auth/me")).json() == response.json()


async def test_the_session_cookie_is_protected(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()

    response = await _login(client, jane.email)

    cookie = SimpleCookie(response.headers["set-cookie"])["fumbo_session"]
    assert cookie["httponly"] is True
    assert cookie["secure"] is True
    assert cookie["samesite"] == "lax"
    assert cookie["path"] == "/"
    assert cookie["max-age"] == str(12 * 3600)


async def test_the_cookie_works_over_plain_http_in_development(
    settings: Settings, redis_prefix: str, add_person: AddPerson
) -> None:
    jane = add_person()
    development = settings.model_copy(update={"environment": "development"})
    app = create_app(development, sender=RecordingSender(), redis_prefix=redis_prefix)

    async with make_client(app) as client:
        response = await _login(client, jane.email)

    assert SimpleCookie(response.headers["set-cookie"])["fumbo_session"]["secure"] == ""


async def test_signing_in_ignores_the_case_of_the_email(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    add_person(email="jane@example.com")

    assert (await _login(client, "Jane@Example.COM")).status_code == 200


async def test_signing_in_records_when(
    client: httpx.AsyncClient, add_person: AddPerson, postgresql: Connection
) -> None:
    jane = add_person()

    await _login(client, jane.email)

    row = postgresql.execute(
        "SELECT last_login_at IS NOT NULL FROM management.users WHERE id = %s", [jane.id]
    ).fetchone()
    assert row == (True,)


async def test_a_wrong_password_and_an_unknown_email_look_the_same(
    client: httpx.AsyncClient, add_person: AddPerson, monkeypatch: pytest.MonkeyPatch
) -> None:
    jane = add_person()
    checked: list[str] = []
    verify = security.verify_password

    def _spy(password: str, password_hash: str) -> bool:
        checked.append(password_hash)
        return verify(password, password_hash)

    monkeypatch.setattr(security, "verify_password", _spy)

    wrong = await _login(client, jane.email, "not the password")
    unknown = await _login(client, "nobody@example.com", "not the password")

    assert (wrong.status_code, wrong.json()) == (401, WRONG)
    assert (unknown.status_code, unknown.json()) == (401, WRONG)
    # The unknown email costs one bcrypt check too, so the time doesn't give it away.
    assert [h[:7] for h in checked] == [PASSWORD_HASH[:7]] * 2


async def test_a_deactivated_user_cannot_sign_in(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person(is_active=False)

    response = await _login(client, jane.email)

    assert (response.status_code, response.json()) == (401, WRONG)


async def test_neither_the_password_nor_its_hash_is_shown_or_logged(
    client: httpx.AsyncClient, add_person: AddPerson, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    jane = add_person()

    good = await _login(client, jane.email)
    bad = await _login(client, jane.email, "not the password")
    malformed = await client.post("/api/auth/login", json={"password": PASSWORD})

    for text in (good.text, bad.text, malformed.text, caplog.text):
        assert PASSWORD not in text
        assert PASSWORD_HASH not in text


# --- Too many attempts ---------------------------------------------------------------------


async def test_the_sixth_failed_attempt_in_fifteen_minutes_has_to_wait(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()
    for _ in range(5):
        assert (await _login(client, jane.email, "wrong")).status_code == 401

    # Even with the right password, so that guessing on gains nothing.
    response = await _login(client, jane.email)

    assert response.status_code == 429
    assert response.json()["code"] == "too_many_attempts"
    assert 0 < int(response.headers["retry-after"]) <= 15 * 60


async def test_guessing_in_parallel_gets_no_more_attempts(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()

    responses = await asyncio.gather(*(_login(client, jane.email, "wrong") for _ in range(12)))

    assert sorted(r.status_code for r in responses) == [401] * 5 + [429] * 7


async def test_the_wait_is_fifteen_minutes_from_the_first_attempt(
    app: FastAPI, client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()
    redis = app.state.runtime.redis
    await _login(client, jane.email, "wrong")
    [key] = [k async for k in redis.scan_iter(f"{app.state.runtime.redis_prefix}:attempts:*")]
    assert 890 <= await redis.ttl(key) <= 900

    await redis.expire(key, 100)
    await _login(client, jane.email, "wrong")

    assert await redis.ttl(key) <= 100


async def test_no_database_connection_is_held_while_a_password_is_checked(
    app: FastAPI, client: httpx.AsyncClient, add_person: AddPerson, monkeypatch: pytest.MonkeyPatch
) -> None:
    jane = add_person()
    held: list[int] = []
    verify = security.verify_password

    def _spy(password: str, password_hash: str) -> bool:
        held.append(app.state.runtime.engine.pool.checkedout())
        return verify(password, password_hash)

    monkeypatch.setattr(security, "verify_password", _spy)

    assert (await _login(client, jane.email)).status_code == 200
    assert held == [0]


async def test_attempts_are_counted_for_each_email_and_address(
    app: FastAPI, client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane, sam = add_person(), add_person()
    for _ in range(6):
        await _login(client, jane.email, "wrong")

    assert (await _login(client, sam.email)).status_code == 200
    elsewhere = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("203.0.113.9", 4000)),
        base_url=client.base_url,
        headers=client.headers,
    )
    async with elsewhere:
        assert (await _login(elsewhere, jane.email)).status_code == 200


async def test_signing_in_clears_the_failed_attempts(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()
    for _ in range(4):
        await _login(client, jane.email, "wrong")
    assert (await _login(client, jane.email)).status_code == 200

    for _ in range(4):
        await _login(client, jane.email, "wrong")

    assert (await _login(client, jane.email)).status_code == 200


# --- Sessions ------------------------------------------------------------------------------


async def test_someone_who_is_not_signed_in_is_told_so(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json() == {"code": "not_signed_in", "message": "Sign in to continue."}


async def test_a_changed_token_is_refused(client: httpx.AsyncClient, add_person: AddPerson) -> None:
    sign_in(client, add_person())
    header, claims, signature = client.cookies["fumbo_session"].split(".")
    changed = signature[:-2] + ("AA" if signature[-2:] != "AA" else "BB")
    client.cookies.set("fumbo_session", f"{header}.{claims}.{changed}")

    assert (await client.get("/api/auth/me")).status_code == 401


async def test_a_session_ends_after_twelve_hours(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    with time_machine.travel("2026-12-23T08:00:00Z", tick=False) as clock:
        sign_in(client, add_person())
        clock.shift(11 * 3600)
        assert (await client.get("/api/auth/me")).status_code == 200
        clock.shift(2 * 3600)
        assert (await client.get("/api/auth/me")).status_code == 401


@pytest.mark.parametrize("change", ["is_active = false", "session_version = session_version + 1"])
async def test_a_session_ends_when_the_user_is_deactivated_or_signed_out_everywhere(
    client: httpx.AsyncClient, add_person: AddPerson, postgresql: Connection, change: str
) -> None:
    sign_in(client, add_person())
    assert (await client.get("/api/auth/me")).status_code == 200

    postgresql.execute(f"UPDATE management.users SET {change}")
    postgresql.commit()

    assert (await client.get("/api/auth/me")).status_code == 401


async def test_a_token_for_someone_who_is_gone_is_refused(
    client: httpx.AsyncClient, settings: Settings
) -> None:
    token = security.create_token(uuid.uuid4(), 1, settings.jwt_secret.get_secret_value())
    client.cookies.set("fumbo_session", token)

    assert (await client.get("/api/auth/me")).status_code == 401


async def test_signing_out_ends_the_session_everywhere(
    app: FastAPI, client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()
    await _login(client, jane.email)
    async with make_client(app) as laptop:
        await _login(laptop, jane.email)
        kept = client.cookies["fumbo_session"]

        response = await client.post("/api/auth/logout")

        assert response.status_code == 204
        assert "fumbo_session" not in client.cookies
        client.cookies.set("fumbo_session", kept)
        assert (await client.get("/api/auth/me")).status_code == 401
        assert (await laptop.get("/api/auth/me")).status_code == 401


# --- Requests from other sites -------------------------------------------------------------


@pytest.mark.parametrize(
    "origin", [None, "null", "https://evil.example.com", "http://fumbo.example.com"]
)
async def test_a_change_asked_for_by_another_site_is_refused(
    app: FastAPI, add_person: AddPerson, origin: str | None
) -> None:
    jane = add_person()

    async with make_client(app, origin=origin) as client:
        response = await _login(client, jane.email)
        assert response.status_code == 403
        assert response.json()["code"] == "wrong_origin"

        sign_in(client, jane)
        assert (await client.post("/api/auth/logout")).status_code == 403
        # Reading needs no Origin header: browsers don't send one.
        assert (await client.get("/api/auth/me")).status_code == 200


# --- Changing a password -------------------------------------------------------------------

NEW_PASSWORD = "a brand new password"


async def test_a_new_password_replaces_the_old_one_and_every_other_session(
    app: FastAPI, client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()
    async with make_client(app) as laptop:
        await _login(client, jane.email)
        await _login(laptop, jane.email)

        response = await client.post(
            "/api/auth/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )

        assert response.status_code == 200
        assert (await client.get("/api/auth/me")).status_code == 200
        assert (await laptop.get("/api/auth/me")).status_code == 401
        assert (await _login(laptop, jane.email)).status_code == 401
        assert (await _login(laptop, jane.email, NEW_PASSWORD)).status_code == 200


async def test_the_current_password_is_needed_to_change_it(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    sign_in(client, add_person())

    response = await client.post(
        "/api/auth/password", json={"current_password": "wrong", "new_password": NEW_PASSWORD}
    )

    assert response.status_code == 422
    assert response.json()["fields"] == {"current_password": "That isn't your current password."}


async def test_guessing_the_current_password_is_limited_too(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    sign_in(client, add_person())
    guess = {"current_password": "wrong", "new_password": NEW_PASSWORD}
    for _ in range(5):
        assert (await client.post("/api/auth/password", json=guess)).status_code == 422

    assert (await client.post("/api/auth/password", json=guess)).status_code == 429


async def test_a_password_change_cannot_undo_a_reset_made_at_the_same_time(
    client: httpx.AsyncClient, add_person: AddPerson, postgresql: Connection
) -> None:
    sign_in(client, add_person())
    postgresql.execute(
        "UPDATE management.users SET password_hash = 'reset', session_version = session_version + 1"
    )

    change = asyncio.create_task(
        client.post(
            "/api/auth/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )
    )
    await wait_until_blocked(postgresql)
    postgresql.commit()

    assert (await change).status_code == 401
    row = postgresql.execute("SELECT password_hash FROM management.users").fetchone()
    assert row == ("reset",)


async def test_changing_a_password_clears_the_failed_attempts(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    sign_in(client, add_person())
    current = PASSWORD
    for number in range(6):
        new = f"{NEW_PASSWORD} {number}"
        response = await client.post(
            "/api/auth/password", json={"current_password": current, "new_password": new}
        )
        assert response.status_code == 200
        current = new


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("short", "Use at least 12 characters."),
        (PASSWORD, "Choose a password you aren't using now."),
    ],
)
async def test_a_new_password_has_to_follow_the_rule(
    client: httpx.AsyncClient, add_person: AddPerson, password: str, message: str
) -> None:
    sign_in(client, add_person())

    response = await client.post(
        "/api/auth/password", json={"current_password": PASSWORD, "new_password": password}
    )

    assert response.status_code == 422
    assert response.json()["fields"] == {"new_password": message}


async def test_a_temporary_password_has_to_be_changed_first(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    sign_in(client, add_person("superuser", must_change_password=True))

    assert (await client.get("/api/auth/me")).json()["must_change_password"] is True
    blocked = await client.get("/api/settings")
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "password_change_required"

    await client.post(
        "/api/auth/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    )

    assert (await client.get("/api/auth/me")).json()["must_change_password"] is False
    assert (await client.get("/api/settings")).status_code == 200


async def test_signing_out_works_with_a_temporary_password(
    client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    sign_in(client, add_person(must_change_password=True))

    assert (await client.post("/api/auth/logout")).status_code == 204
