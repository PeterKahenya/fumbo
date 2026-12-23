"""The health endpoints that probes call (architecture §9.6)."""

import httpx
import pytest

from config import Settings
from main import create_app
from tests.conftest import make_client
from tests.doubles import RecordingSender

NOWHERE = "localhost:1"  # nothing listens there


async def test_health_answers_without_touching_the_database(settings: Settings) -> None:
    broken = settings.model_copy(
        update={"service_database_url": f"postgresql+psycopg://fumbo_service@{NOWHERE}/fumbo"}
    )
    async with make_client(create_app(broken, sender=RecordingSender())) as client:
        response = await client.get("/api/health")

    assert (response.status_code, response.json()) == (200, {"status": "ok"})


async def test_ready_answers_when_postgresql_and_redis_do(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/ready")

    assert (response.status_code, response.json()) == (200, {"status": "ready"})


@pytest.mark.parametrize(
    ("setting", "url", "named"),
    [
        (
            "service_database_url",
            f"postgresql+psycopg://fumbo_service@{NOWHERE}/fumbo",
            "PostgreSQL",
        ),
        ("redis_url", f"redis://{NOWHERE}/0", "Redis"),
    ],
)
async def test_ready_names_what_does_not_answer(
    settings: Settings, setting: str, url: str, named: str
) -> None:
    app = create_app(settings.model_copy(update={setting: url}), sender=RecordingSender())
    async with make_client(app) as client:
        response = await client.get("/api/ready")

    assert response.status_code == 503
    assert response.json() == {"code": "not_ready", "message": f"{named} isn't answering."}
