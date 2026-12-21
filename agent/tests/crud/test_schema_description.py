"""The schema description: JSON Schema, search, and the agent's view of it (§4.4)."""

import json
from typing import Any
from uuid import UUID

import pytest

from crud.schema_description import describe_table, load_schema, render_json_schema, schema_view
from runtime import Runtime, unit_of_work
from tests.conftest import Connection
from tests.factories import insert_run, insert_task
from tests.structure_helpers import create_example_tables

# Architecture §4.4's example, as JSON.
EXAMPLE: dict[str, Any] = {
    "exchange_rates": {
        "name": "exchange_rates",
        "title": "Exchange rates",
        "description": (
            "Daily mean exchange rates from CBK weekly bulletins, "
            "one row per currency and trading day."
        ),
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "currency": {
                    "type": "string",
                    "title": "Currency",
                    "description": "ISO 4217 currency code.",
                    "x-nullable": False,
                    "x-primary-key": True,
                    "x-references": {"table": "currencies", "column": "code"},
                },
                "observation_date": {
                    "type": "string",
                    "format": "date",
                    "title": "Date",
                    "description": "Trading day.",
                    "x-nullable": False,
                    "x-primary-key": True,
                },
                "kes_per_unit": {
                    "type": "number",
                    "title": "KES per unit",
                    "description": "Mean rate in Kenyan shillings.",
                    "x-nullable": True,
                    "x-sql-type": "NUMERIC(12,4)",
                },
            },
        },
    }
}


@pytest.fixture
def run_id(postgresql: Connection) -> UUID:
    """A running run to make the changes as."""
    return insert_run(postgresql, insert_task(postgresql), status="running")


def test_the_schema_description_renders_as_the_architectures_example(
    runtime: Runtime, run_id: UUID
) -> None:
    create_example_tables(runtime, run_id)

    with unit_of_work(runtime) as work:
        rendered = render_json_schema(load_schema(work.connection, work.tables))

    assert rendered["properties"]["exchange_rates"] == EXAMPLE["exchange_rates"]
    assert list(rendered["properties"]["exchange_rates"]["items"]["properties"]) == [
        "currency",
        "observation_date",
        "kes_per_unit",
    ]


@pytest.mark.parametrize("query", ["shilling", "currency", "exchange", "observation"])
def test_search_finds_a_table_by_its_and_its_columns_words(
    postgresql: Connection, runtime: Runtime, run_id: UUID, query: str
) -> None:
    create_example_tables(runtime, run_id)

    rows = postgresql.execute(
        "SELECT name FROM management.data_tables "
        "WHERE search_vector @@ plainto_tsquery('english', %s) ORDER BY name",
        [query],
    ).fetchall()

    assert ("exchange_rates",) in rows


def test_the_agent_sees_the_whole_schema_when_it_fits(runtime: Runtime, run_id: UUID) -> None:
    create_example_tables(runtime, run_id)

    with unit_of_work(runtime) as work:
        view = schema_view(load_schema(work.connection, work.tables), budget_chars=100_000)

    assert view["mode"] == "full"
    assert "exchange_rates" in view["schema"]["properties"]


def test_past_the_budget_the_agent_sees_names_and_descriptions_only(
    runtime: Runtime, run_id: UUID
) -> None:
    create_example_tables(runtime, run_id)

    with unit_of_work(runtime) as work:
        schema = load_schema(work.connection, work.tables)
    view = schema_view(schema, budget_chars=200)

    assert view["mode"] == "compact"
    assert {
        "name": "currencies",
        "title": "Currencies",
        "description": schema["currencies"].description,
    } in view["tables"]
    assert "describe_table" in view["note"]
    assert describe_table(schema, "exchange_rates") == EXAMPLE["exchange_rates"]
    assert len(json.dumps(view)) < len(json.dumps(render_json_schema(schema)))


def test_describing_a_table_that_does_not_exist_says_so(runtime: Runtime) -> None:
    with pytest.raises(LookupError, match="no table nope"):
        describe_table({}, "nope")
