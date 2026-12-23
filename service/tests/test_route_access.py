"""The role matrix: who may call each route. A route missing from it fails the build."""

import re

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import iter_route_contexts

from main import app as the_service
from tests.conftest import AddPerson, sign_in

ANYONE = frozenset({"nobody", "explorer", "admin", "superuser"})
SIGNED_IN = ANYONE - {"nobody"}
ADMINS = frozenset({"admin", "superuser"})
SUPERUSER = frozenset({"superuser"})

ACCESS = {
    "GET /api/health": ANYONE,
    "GET /api/ready": ANYONE,
    "GET /api/auth/config": ANYONE,
    "POST /api/auth/login": ANYONE,
    "POST /api/auth/signup": ANYONE,
    "GET /api/auth/me": SIGNED_IN,
    "POST /api/auth/password": SIGNED_IN,
    "POST /api/auth/logout": SIGNED_IN,
    "GET /api/users": SUPERUSER,
    "POST /api/users": SUPERUSER,
    "PATCH /api/users/{user_id}": SUPERUSER,
    "POST /api/users/{user_id}/password-reset": SUPERUSER,
    "GET /api/settings": ADMINS,
    "PATCH /api/settings": ADMINS,
    "POST /api/setup/complete": ADMINS,
    "POST /api/files": ADMINS,
    "GET /api/files": ADMINS,
    "PATCH /api/files/{file_id}": ADMINS,
    "GET /api/tasks": ADMINS,
    "POST /api/tasks": ADMINS,
    "GET /api/tasks/{task_id}": ADMINS,
    "PATCH /api/tasks/{task_id}": ADMINS,
    "DELETE /api/tasks/{task_id}": ADMINS,
    "POST /api/tasks/{task_id}/runs": ADMINS,
    "GET /api/runs": ADMINS,
    "GET /api/runs/{run_id}": ADMINS,
    "GET /api/runs/{run_id}/events": ADMINS,
    "GET /api/runs/{run_id}/stream": ADMINS,
    "POST /api/runs/{run_id}/cancel": ADMINS,
    "POST /api/runs/{run_id}/rerun": ADMINS,
    "GET /api/sources/{source_id}/snapshot": ADMINS,
    "GET /api/approvals": ADMINS,
    "GET /api/approvals/{approval_id}": ADMINS,
    "POST /api/approvals/{approval_id}/decisions": ADMINS,
    "POST /api/runs/{run_id}/rollbacks": ADMINS,
    "GET /api/rollbacks/{rollback_id}": ADMINS,
    "POST /api/rollbacks/{rollback_id}/confirm": ADMINS,
    "POST /api/rollbacks/{rollback_id}/cancel": ADMINS,
    "GET /api/runs/{run_id}/rows": ADMINS,
    "GET /api/access": ADMINS,
    "GET /api/access/{user_id}": ADMINS,
    "PUT /api/access/{user_id}": ADMINS,
    "GET /api/catalogue": SIGNED_IN,
    "GET /api/catalogue/{table_id}": SIGNED_IN,
    "PATCH /api/catalogue/{table_id}": ADMINS,
    "GET /api/catalogue/{table_id}/history": ADMINS,
    "GET /api/catalogue/{table_id}/view": SIGNED_IN,
    "POST /api/data/query": SIGNED_IN,
    "GET /api/data/{table_id}/rows": SIGNED_IN,
    "GET /api/data/{table_id}/rows/{row_id}/provenance": SIGNED_IN,
    "GET /api/dashboards": SIGNED_IN,
    "POST /api/dashboards": SIGNED_IN,
    "GET /api/dashboards/{dashboard_id}": SIGNED_IN,
    "PATCH /api/dashboards/{dashboard_id}": SIGNED_IN,
    "DELETE /api/dashboards/{dashboard_id}": SIGNED_IN,
    "POST /api/dashboards/{dashboard_id}/publish": ADMINS,
    "POST /api/dashboards/{dashboard_id}/unpublish": ADMINS,
    "POST /api/dashboards/{dashboard_id}/widgets": SIGNED_IN,
    "PATCH /api/dashboards/{dashboard_id}/widgets/{widget_id}": SIGNED_IN,
    "DELETE /api/dashboards/{dashboard_id}/widgets/{widget_id}": SIGNED_IN,
    "GET /api/dashboards/{dashboard_id}/widgets/{widget_id}/data": SIGNED_IN,
    "GET /api/conversations": SIGNED_IN,
    "POST /api/conversations": SIGNED_IN,
    "GET /api/conversations/{conversation_id}": SIGNED_IN,
    "POST /api/conversations/{conversation_id}/messages": SIGNED_IN,
    "GET /api/messages/{message_id}/parts/{index}/data": SIGNED_IN,
    "POST /api/messages/{message_id}/parts/{index}/pin": SIGNED_IN,
    "GET /api/home": SIGNED_IN,
    "GET /api/search": SIGNED_IN,
    "GET /api/notifications": ADMINS,
    "GET /api/notifications/unread-count": ADMINS,
    "POST /api/notifications/{notification_id}/read": ADMINS,
}
# What someone with a temporary password can still do.
WITH_TEMPORARY_PASSWORD = {
    "GET /api/auth/me",
    "POST /api/auth/password",
    "POST /api/auth/logout",
}
AN_ID = "0198c5a0-0000-7000-8000-000000000001"


def routes_of(app: FastAPI) -> set[str]:
    """Return every route of the application, as `METHOD /path`, without the API's own docs."""
    return {
        f"{method} {route.path}"
        for route in iter_route_contexts(app.routes)
        if route.path not in {app.docs_url, app.openapi_url, app.swagger_ui_oauth2_redirect_url}
        for method in route.methods or ()
    }


def test_every_route_says_who_may_call_it() -> None:
    assert routes_of(the_service) == set(ACCESS)


def test_a_route_left_out_of_the_matrix_is_noticed(app: FastAPI) -> None:
    @app.get("/api/forgotten")
    async def forgotten() -> None: ...

    assert routes_of(app) - set(ACCESS) == {"GET /api/forgotten"}


@pytest.mark.parametrize("route", sorted(ACCESS))
async def test_only_the_roles_in_the_matrix_get_in(
    route: str,
    client: httpx.AsyncClient,
    explorer: httpx.AsyncClient,
    admin: httpx.AsyncClient,
    superuser: httpx.AsyncClient,
) -> None:
    method, path = route.split(" ", 1)
    browsers = {"nobody": client, "explorer": explorer, "admin": admin, "superuser": superuser}
    for role, browser in browsers.items():
        # The body is empty, so a caller who gets in is told what is wrong with it instead.
        response = await browser.request(method, re.sub(r"\{\w+\}", AN_ID, path), json={})
        refusal = response.json().get("code") if response.content else None
        if role in ACCESS[route]:
            assert refusal not in {"not_signed_in", "not_allowed"}, role
        elif role == "nobody":
            assert (response.status_code, refusal) == (401, "not_signed_in")
        else:
            assert (response.status_code, refusal) == (403, "not_allowed"), role


@pytest.mark.parametrize("route", sorted(r for r, who in ACCESS.items() if who != ANYONE))
async def test_a_temporary_password_opens_only_what_is_needed_to_change_it(
    route: str, client: httpx.AsyncClient, add_person: AddPerson
) -> None:
    sign_in(client, add_person("superuser", must_change_password=True))
    method, path = route.split(" ", 1)

    response = await client.request(method, re.sub(r"\{\w+\}", AN_ID, path), json={})

    refusal = response.json().get("code") if response.content else None
    assert (refusal == "password_change_required") == (route not in WITH_TEMPORARY_PASSWORD)
