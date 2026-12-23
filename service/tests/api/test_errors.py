"""Every error is JSON with a code and a plain message."""

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from errors import ApiError


class _Order(BaseModel):
    count: int = Field(ge=1)


async def test_an_unknown_route_answers_in_json(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/nothing-here")

    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "There's nothing at this address."}


async def test_a_wrong_method_answers_in_json(client: httpx.AsyncClient) -> None:
    response = await client.delete("/api/health")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"


async def test_a_validation_error_says_what_to_fix_by_field(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    @app.post("/api/orders")
    async def create(order: _Order) -> None: ...

    response = await client.post("/api/orders", json={"count": 0})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid"
    assert body["message"] == "Some of what you entered needs fixing."
    assert body["fields"] == {"count": "Input should be greater than or equal to 1"}


async def test_a_validation_error_never_repeats_what_was_sent(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    @app.post("/api/orders")
    async def create(order: _Order) -> None: ...

    response = await client.post("/api/orders", json={"count": "my-password"})

    assert "my-password" not in response.text


class _Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")


async def test_a_field_named_like_a_part_of_the_request_keeps_its_name(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    @app.post("/api/uploads")
    async def create(upload: _Upload) -> None: ...

    response = await client.post("/api/uploads", json={"path": "x"})

    assert list(response.json()["fields"]) == ["path"]


async def test_a_body_over_one_megabyte_is_refused(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/auth/login", content=b"x" * (1024 * 1024 + 1))

    assert response.status_code == 413


async def test_an_expected_error_carries_its_own_status_and_code(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    @app.get("/api/taken")
    async def taken() -> None:
        raise ApiError(409, "taken", "That name is taken.")

    response = await client.get("/api/taken")

    assert response.status_code == 409
    assert response.json() == {"code": "taken", "message": "That name is taken."}


async def test_an_unexpected_error_says_nothing_about_its_cause(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    @app.get("/api/broken")
    async def broken() -> None:
        raise RuntimeError("password=hunter2")

    response = await client.get("/api/broken")

    assert response.status_code == 500
    assert response.json()["code"] == "unexpected"
    assert "hunter2" not in response.text
