"""No route tells an explorer anything about a table they can't see (spec 12, plan §2.6).

Every route that returns extracted data is called here as an explorer with no grants. A route
that isn't registered fails the build.
"""

from collections.abc import Callable
from typing import Any
from uuid import UUID

import httpx
import pytest

from main import app as the_service
from seed import EXPLORER, GRANTED_EXPLORER, SUPERUSER, World
from tests.conftest import Connection
from tests.doubles import ListeningModel, turn
from tests.factories import insert_row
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

type Call = dict[str, Any]
type Calls = Callable[[World], list[Call]]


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


SHARED = UUID("0198c5a0-0000-7000-8000-00000000da5b")
WIDGETS = {
    name: UUID(f"0198c5a0-0000-7000-8000-00000000000{n}")
    for n, name in enumerate(("currencies", "domestic_debt"))
}


def _widgets(path: str, **more: Any) -> Calls:
    """Call a route for each widget of the shared dashboard, the hidden one too."""
    return lambda _: [
        {"url": path.format(dashboard_id=SHARED, widget_id=id), **more} for id in WIDGETS.values()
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


CONVERSATIONS = {
    person: {
        "conversation": UUID(f"0198c5a0-0000-7000-8000-0000000c000{n}"),
        "message": UUID(f"0198c5a0-0000-7000-8000-0000000e000{n}"),
    }
    for n, person in enumerate((EXPLORER, GRANTED_EXPLORER))
}
"""The same conversation for each of them, as if both could see the hidden table once."""
OWED = "SELECT holder, amount_outstanding FROM domestic_debt"


def _conversations(path: str, **more: Any) -> Calls:
    """Call a route for each explorer's conversation. Only their own is found."""
    return lambda _: [{"url": path.format(**ids), **more} for ids in CONVERSATIONS.values()]


# Routes for everyone that return nothing extracted.
WITHOUT_DATA = {
    "GET /api/auth/me",
    "POST /api/auth/password",
    "POST /api/auth/logout",
    # Only the titles of dashboards, which people choose. A table's view that is hidden is
    # left out, which has its own test.
    "GET /api/dashboards",
    # Only their own questions.
    "GET /api/conversations",
    "POST /api/conversations",
    # Only the IDs of what was made. Pinning what is hidden has its own test.
    "POST /api/messages/{message_id}/parts/{index}/pin",
    # Changes to one's own dashboards answer with what `GET` does.
    "POST /api/dashboards",
    "PATCH /api/dashboards/{dashboard_id}",
    "DELETE /api/dashboards/{dashboard_id}",
    "POST /api/dashboards/{dashboard_id}/widgets",
    "PATCH /api/dashboards/{dashboard_id}/widgets/{widget_id}",
    "DELETE /api/dashboards/{dashboard_id}/widgets/{widget_id}",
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
    "GET /api/dashboards/{dashboard_id}": lambda _: [{"url": f"/api/dashboards/{SHARED}"}],
    "GET /api/dashboards/{dashboard_id}/widgets/{widget_id}/data": _widgets(
        "/api/dashboards/{dashboard_id}/widgets/{widget_id}/data"
    ),
    "GET /api/conversations/{conversation_id}": _conversations("/api/conversations/{conversation}"),
    "POST /api/conversations/{conversation_id}/messages": _conversations(
        "/api/conversations/{conversation}/messages", json={"text": "Who is owed the most?"}
    ),
    "GET /api/messages/{message_id}/parts/{index}/data": lambda _: [
        {"url": f"/api/messages/{ids['message']}/parts/{index}/data"}
        for ids in CONVERSATIONS.values()
        for index in (1, 2)
    ],
    "GET /api/home": lambda _: [{"url": "/api/home"}],
    "GET /api/search": lambda _: [
        {"url": "/api/search", "params": {"q": q}} for q in ("domestic", "holder", "currencies")
    ],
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
def _shared_dashboard(postgresql: Connection, world: World) -> None:
    """Lead Home with a dashboard that has a widget on each of two tables, one hidden."""
    shared = {
        "id": SHARED,
        "owner_id": world.people[SUPERUSER],
        "title": "Macro weekly",
        "scope": "shared",
        "published_at": "2026-12-18T00:00:00Z",
    }
    insert_row(postgresql, "dashboards", shared)
    for name, widget_id in WIDGETS.items():
        table = world.tables[name]
        select = [{"column_id": str(column_id)} for column_id in table.columns.values()]
        widget = {
            "id": widget_id,
            "dashboard_id": SHARED,
            "kind": "table",
            "title": f"Latest of {name.replace('_', ' ')}",
            "spec": {"kind": "table", "query": {"table_id": str(table.id), "select": select}},
            "layout": {"x": 0, "y": 0, "w": 6, "h": 5},
        }
        insert_row(postgresql, "widgets", widget)
        postgresql.execute(
            "INSERT INTO management.widget_tables VALUES (%s, %s)", [widget_id, table.id]
        )
    postgresql.execute("UPDATE management.system_settings SET home_dashboard_id = %s", [SHARED])
    postgresql.commit()


@pytest.fixture(autouse=True)
def _conversations_about_it(postgresql: Connection, world: World) -> None:
    """Give each explorer an answer that draws on the hidden table, and on another."""
    debt, currencies = world.tables["domestic_debt"], world.tables["currencies"]
    parts: list[tuple[UUID, dict[str, Any]]] = [
        (debt.id, {"kind": "text", "text": "Pension funds are owed the most."})
    ]
    for table, columns in ((debt, ("holder", "amount_outstanding")), (currencies, ("code",))):
        selected = ", ".join(f'"t"."{table.columns[name]}" AS "{name}"' for name in columns)
        query = {
            "sql": f'SELECT {selected} FROM "data"."{table.id}" AS "t"',
            "table_ids": [str(table.id)],
            "titles": [None] * len(columns),
        }
        spec = {"kind": "table", "query": query}
        parts.append((table.id, {"kind": "table", "title": "What there is", "spec": spec}))
    for person, ids in CONVERSATIONS.items():
        conversation = {"id": ids["conversation"], "user_id": world.people[person], "title": "Hi"}
        insert_row(postgresql, "conversations", conversation)
        message = {
            "id": ids["message"],
            "conversation_id": ids["conversation"],
            "role": "assistant",
            "parts": [part for _, part in parts],
        }
        insert_row(postgresql, "messages", message)
        for index, (table_id, _) in enumerate(parts):
            postgresql.execute(
                "INSERT INTO management.message_tables VALUES (%s, %s, %s)",
                [ids["message"], index, table_id],
            )
    postgresql.commit()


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
        ),
        # For a question, as the conversation already has one answer.
        turn("", ("run_query", {"sql": OWED})),
        turn("", ("Answer", {"parts": [{"kind": "table", "title": "Owed", "sql": OWED}]})),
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
