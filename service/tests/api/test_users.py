"""The superuser's list of users (spec 2)."""

import httpx
import pytest
from fastapi import FastAPI

from tests.conftest import PASSWORD, AddPerson, Connection, make_client, sign_in


async def _add(client: httpx.AsyncClient, email: str, role: str = "explorer") -> httpx.Response:
    body = {"email": email, "name": "Jane Doe", "role": role}
    return await client.post("/api/users", json=body)


async def _login(client: httpx.AsyncClient, email: str, password: str) -> int:
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    return response.status_code


async def test_adding_a_user_gives_a_temporary_password_once(
    superuser: httpx.AsyncClient, client: httpx.AsyncClient, postgresql: Connection
) -> None:
    response = await _add(superuser, "Jane@Example.com", "admin")

    assert response.status_code == 201
    body = response.json()
    temporary = body["temporary_password"]
    assert len(temporary) == 20
    assert body["user"]["email"] == "jane@example.com"
    assert body["user"]["role"] == "admin"
    assert body["user"]["must_change_password"] is True
    assert await _login(client, "jane@example.com", temporary) == 200

    listed = await superuser.get("/api/users")
    stored = postgresql.execute("SELECT password_hash FROM management.users").fetchall()
    assert temporary not in listed.text
    assert "password_hash" not in listed.text
    assert (temporary,) not in stored


async def test_users_are_listed_by_email(
    superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    add_person(email="zoe@example.com")
    add_person("admin", email="adam@example.com", is_active=False)

    users = (await superuser.get("/api/users")).json()["users"]

    assert [(u["email"], u["role"], u["is_active"]) for u in users] == [
        ("adam@example.com", "admin", False),
        ("root@example.com", "superuser", True),
        ("zoe@example.com", "explorer", True),
    ]
    assert {"id", "created_at", "last_login_at"} <= users[0].keys()


async def test_a_second_superuser_cannot_be_added(superuser: httpx.AsyncClient) -> None:
    response = await _add(superuser, "jane@example.com", "superuser")

    assert response.status_code == 422
    assert list(response.json()["fields"]) == ["role"]


async def test_an_email_can_only_be_used_once(
    superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    add_person(email="jane@example.com")

    response = await _add(superuser, "JANE@example.com")

    assert (response.status_code, response.json()["code"]) == (409, "email_taken")


async def test_a_change_of_role_works_from_the_next_request(
    app: FastAPI, superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person("explorer")
    async with make_client(app) as theirs:
        sign_in(theirs, jane)
        assert (await theirs.get("/api/settings")).status_code == 403

        promoted = await superuser.patch(f"/api/users/{jane.id}", json={"role": "admin"})
        assert (promoted.status_code, promoted.json()["role"]) == (200, "admin")
        assert (await theirs.get("/api/settings")).status_code == 200

        await superuser.patch(f"/api/users/{jane.id}", json={"role": "explorer"})
        assert (await theirs.get("/api/settings")).status_code == 403


async def test_deactivating_a_user_signs_them_out_for_good(
    app: FastAPI, superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()
    async with make_client(app) as theirs:
        sign_in(theirs, jane)

        response = await superuser.patch(f"/api/users/{jane.id}", json={"is_active": False})
        assert (response.status_code, response.json()["is_active"]) == (200, False)
        assert (await theirs.get("/api/auth/me")).status_code == 401

        # An old session doesn't come back to life with the account.
        await superuser.patch(f"/api/users/{jane.id}", json={"is_active": True})
        assert (await theirs.get("/api/auth/me")).status_code == 401
        assert await _login(theirs, jane.email, PASSWORD) == 200


@pytest.mark.parametrize("change", [{"role": "admin"}, {"is_active": False}])
async def test_the_superuser_cannot_be_changed(
    superuser: httpx.AsyncClient, change: dict[str, object]
) -> None:
    me = (await superuser.get("/api/auth/me")).json()

    response = await superuser.patch(f"/api/users/{me['id']}", json=change)

    assert (response.status_code, response.json()["code"]) == (409, "superuser_protected")
    assert (await superuser.get("/api/auth/me")).json() == me


async def test_nobody_can_be_made_superuser(
    superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person("admin")

    response = await superuser.patch(f"/api/users/{jane.id}", json={"role": "superuser"})

    assert response.status_code == 422


@pytest.mark.parametrize(
    "change", [{"role": None}, {"is_active": None}, {"name": " "}, {"email": "x@y.com"}]
)
async def test_a_change_that_makes_no_sense_is_refused(
    superuser: httpx.AsyncClient, add_person: AddPerson, change: dict[str, object]
) -> None:
    jane = add_person()

    assert (await superuser.patch(f"/api/users/{jane.id}", json=change)).status_code == 422


async def test_a_reset_replaces_the_password_and_ends_every_session(
    app: FastAPI, superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person()
    async with make_client(app) as theirs:
        sign_in(theirs, jane)

        response = await superuser.post(f"/api/users/{jane.id}/password-reset")

        assert response.status_code == 200
        temporary = response.json()["temporary_password"]
        assert response.json()["user"]["must_change_password"] is True
        assert (await theirs.get("/api/auth/me")).status_code == 401
        assert await _login(theirs, jane.email, PASSWORD) == 401
        assert await _login(theirs, jane.email, temporary) == 200


async def test_the_superusers_own_password_cannot_be_reset(superuser: httpx.AsyncClient) -> None:
    me = (await superuser.get("/api/auth/me")).json()

    response = await superuser.post(f"/api/users/{me['id']}/password-reset")

    assert (response.status_code, response.json()["code"]) == (409, "superuser_protected")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", "/api/users/0198c5a0-0000-7000-8000-000000000001"),
        ("POST", "/api/users/0198c5a0-0000-7000-8000-000000000001/password-reset"),
    ],
)
async def test_an_unknown_user_is_not_found(
    superuser: httpx.AsyncClient, method: str, path: str
) -> None:
    response = await superuser.request(method, path, json={"role": "admin"})

    assert (response.status_code, response.json()["message"]) == (404, "That user doesn't exist.")


async def test_a_user_is_added_with_a_name(superuser: httpx.AsyncClient) -> None:
    body = {"email": "jane@example.com", "name": "  Jane Doe ", "role": "explorer"}

    added = (await superuser.post("/api/users", json=body)).json()["user"]

    assert (added["name"], added["email"]) == ("Jane Doe", "jane@example.com")


async def test_someone_without_a_name_goes_by_their_email_until_they_get_one(
    superuser: httpx.AsyncClient, add_person: AddPerson
) -> None:
    jane = add_person(email="jane@example.com")
    users = (await superuser.get("/api/users")).json()["users"]
    assert [u["name"] for u in users] == ["jane@example.com", "root@example.com"]

    changed = await superuser.patch(f"/api/users/{jane.id}", json={"name": "Jane Doe"})

    assert changed.json()["name"] == "Jane Doe"


async def test_the_superuser_can_change_their_own_name(superuser: httpx.AsyncClient) -> None:
    me = (await superuser.get("/api/auth/me")).json()

    changed = await superuser.patch(f"/api/users/{me['id']}", json={"name": "Amina Wanjiru"})

    assert changed.status_code == 200
    assert (await superuser.get("/api/auth/me")).json()["name"] == "Amina Wanjiru"
