"""No route tells an explorer anything about a table they can't see (spec 12, plan §2.6).

Every route that returns extracted data is called here as an explorer with no grants. A route
that isn't registered fails the build.
"""

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from main import app as the_service
from seed import World
from tests.doubles import ListeningModel, turn
from tests.test_route_access import ACCESS, SIGNED_IN, routes_of

SECRETS = (
    "domestic",
    "amount outstanding",
    "settled in",
    "pension funds",
    "parastatals",
    "2410000",
)
"""Found only in Domestic debt: its title, columns and values, in lower case."""

type Calls = Callable[[World], list[dict[str, Any]]]


def _every_table(path: str, **params: Any) -> Calls:
    """Call a route for each table, the hidden one too."""

    def _calls(world: World) -> list[dict[str, Any]]:
        return [
            {"url": path.format(table_id=table.id), "params": params}
            for table in world.tables.values()
        ]

    return _calls


def _provenance(world: World) -> list[dict[str, Any]]:
    return [
        {
            "url": f"/api/data/{table.id}/rows/1/provenance",
            "params": {"column_id": str(column_id)},
        }
        for table in world.tables.values()
        for column_id in table.columns.values()
    ]


def _query(world: World) -> list[dict[str, Any]]:
    return [
        {
            "url": "/api/data/query",
            "json": {
                "table_id": str(table.id),
                "select": [{"column_id": str(column_id)} for column_id in table.columns.values()],
                "limit": 500,
            },
        }
        for table in world.tables.values()
    ]


# Routes for everyone that return nothing extracted.
WITHOUT_DATA = {
    "GET /api/auth/me",
    "POST /api/auth/password",
    "POST /api/auth/logout",
}
CALLS: dict[str, Calls] = {
    "GET /api/catalogue": lambda _: [
        {"url": "/api/catalogue", "params": {"q": q}} for q in ("", "domestic debt", "currency")
    ],
    "GET /api/catalogue/{table_id}": _every_table("/api/catalogue/{table_id}"),
    "GET /api/catalogue/{table_id}/view": _every_table("/api/catalogue/{table_id}/view"),
    "GET /api/data/{table_id}/rows": _every_table("/api/data/{table_id}/rows", limit=200),
    "GET /api/data/{table_id}/rows/{row_id}/provenance": _provenance,
    "POST /api/data/query": _query,
}


def test_every_route_that_returns_data_is_checked() -> None:
    for_explorers = {route for route in routes_of(the_service) if ACCESS[route] == SIGNED_IN}

    assert for_explorers - WITHOUT_DATA == set(CALLS)


async def _answers(browser: httpx.AsyncClient, route: str, world: World) -> str:
    method = route.split(" ", 1)[0]
    answers = [await browser.request(method, **call) for call in CALLS[route](world)]
    assert all(answer.status_code < 500 for answer in answers)
    assert any(answer.status_code < 300 for answer in answers)
    return " ".join(answer.text for answer in answers).lower()


@pytest.fixture(autouse=True)
def _indiscreet_model(assistant: ListeningModel, world: World) -> None:
    """Have the model bring up the hidden table wherever it can."""
    assistant.says(
        turn(
            "",
            (
                "StartingLayout",
                {
                    "widgets": [
                        {
                            "title": title,
                            "kind": "table",
                            "table": table,
                            "select": [{"agg": "count"}],
                        }
                        for title, table in (
                            ("Domestic debt by holder", "domestic_debt"),
                            ("Beside Domestic debt", "currencies"),
                            ("How many", "currencies"),
                        )
                    ]
                },
            ),
        )
    )


@pytest.mark.parametrize("route", sorted(CALLS))
async def test_nothing_of_a_hidden_table_is_told(
    route: str, with_access: httpx.AsyncClient, without_access: httpx.AsyncClient, world: World
) -> None:
    told = await _answers(without_access, route, world)

    assert [secret for secret in SECRETS if secret in told] == []
    # Someone who may see it is told, so there was something to leak.
    told_with_access = await _answers(with_access, route, world)
    assert any(secret in told_with_access for secret in SECRETS)
