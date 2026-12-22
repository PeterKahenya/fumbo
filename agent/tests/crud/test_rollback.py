"""Planning and applying a rollback (F15.1, F15.2).

Runs change the data store through the same functions as the agent's tools.
"""

import contextlib
import os
import random
from collections.abc import Callable
from typing import Any, Self
from uuid import UUID

import pytest

from crud.ddl import StructureError
from crud.locks import lock_structure
from crud.rollback import apply_rollback
from crud.rollback_plan import RollbackPlan, plan_rollback
from crud.rows import (
    RowError,
    RowFilter,
    SourceSection,
    apply_delete,
    apply_update,
    insert_rows,
    preview_delete,
    preview_update,
    value_provenance,
)
from crud.schema_description import find_drift, load_schema, render_json_schema
from runtime import Runtime, unit_of_work
from schema.description import ColumnSchema
from tests.conftest import Connection
from tests.factories import insert_row, insert_run, insert_task
from tests.structure_helpers import (
    CURRENCIES_TABLE,
    EXCHANGE_RATES_TABLE,
    apply,
    create_example_tables,
)

SECTIONS = [SourceSection(1, "rates", [1])]
CODE = "/properties/currencies/items/properties"
RATES = "/properties/exchange_rates"
RATE_COLUMNS = f"{RATES}/items/properties"

NOTE = {"type": "string", "title": "Note", "description": "Free text."}
RATE_AS_TEXT = {"type": "string", "title": "KES per unit", "description": "As printed."}


class Store:
    """The data store, changed by one run or another. Each change returns the store."""

    def __init__(self, runtime: Runtime, postgresql: Connection) -> None:
        self.runtime, self.postgresql = runtime, postgresql

    def run(self, name: str = "CBK rates") -> UUID:
        task = insert_task(self.postgresql, name=name)
        return insert_run(self.postgresql, task, status="completed")

    def change(self, run: UUID, tool: str, op: str, path: str, value: Any = None) -> Self:
        payload: dict[str, Any] = {"op": op, "path": path}
        if op == "move":
            payload |= {"from": path, "path": value}
        elif value is not None:
            payload["value"] = value
        apply(self.runtime, run, tool, payload)
        return self

    def insert(self, run: UUID, table: str, *rows: dict[str, Any]) -> Self:
        with unit_of_work(self.runtime) as work:
            insert_rows(work, run, table, list(rows), section=1, sections=SECTIONS)
        return self

    def update(self, run: UUID, table: str, where: dict[str, Any], **values: Any) -> Self:
        filters = [RowFilter(column=c, op="=", value=v) for c, v in where.items()]
        with unit_of_work(self.runtime) as work:
            preview = preview_update(
                work, run, table, filters, values, revision=False, section=1, sections=SECTIONS
            )
            assert preview.count
            apply_update(work, run, preview)
        return self

    def delete(self, run: UUID, table: str, **where: Any) -> Self:
        filters = [RowFilter(column=c, op="=", value=v) for c, v in where.items()]
        with unit_of_work(self.runtime) as work:
            preview = preview_delete(work, run, table, filters, section=1, sections=SECTIONS)
            assert preview.count
            apply_delete(work, run, preview)
        return self

    def plan(self, run: UUID) -> RollbackPlan:
        with unit_of_work(self.runtime) as work:
            return plan_rollback(work, run)

    def roll_back(self, run: UUID) -> RollbackPlan:
        rollback = insert_row(self.postgresql, "rollbacks", {"run_id": run, "status": "running"})
        with unit_of_work(self.runtime) as work:
            lock_structure(work)
            plan = plan_rollback(work, run)
            apply_rollback(work, plan, rollback)
        return plan

    def rows(self, table: str) -> list[dict[str, Any]]:
        found = self.postgresql.execute(
            f"SELECT to_jsonb(t) FROM data.{table} t ORDER BY _row_id"
        ).fetchall()
        self.postgresql.commit()
        return [row[0] for row in found]

    def everything(self) -> dict[str, Any]:
        """All a rollback must restore: rows, columns, constraints, indexes, description."""
        with unit_of_work(self.runtime) as work:
            assert find_drift(work.connection, work.tables) == []
            schema = load_schema(work.connection, work.tables)
        catalogue = [
            "SELECT table_name, column_name, data_type, numeric_precision, numeric_scale, "
            "is_nullable FROM information_schema.columns WHERE table_schema = 'data' "
            "ORDER BY 1, 2",
            "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) "
            "FROM pg_constraint WHERE connamespace = 'data'::regnamespace AND contype <> 'n' "
            "ORDER BY 1, 2",
            "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'data' ORDER BY 1",
        ]
        state: dict[str, Any] = {
            "description": render_json_schema(schema),
            "ids": {name: {c.name: c.id for c in t.columns} for name, t in schema.items()},
            "rows": {name: self.rows(name) for name in schema},
            "catalogue": [self.postgresql.execute(q).fetchall() for q in catalogue],
        }
        self.postgresql.commit()
        return state


@pytest.fixture
def store(runtime: Runtime, postgresql: Connection) -> Store:
    """A store where an earlier run left the example tables, two currencies and two rates."""
    found = Store(runtime, postgresql)
    earlier = found.run("Earlier")
    create_example_tables(runtime, earlier)
    found.insert(earlier, "currencies", {"code": "USD"}, {"code": "EUR"})
    found.insert(
        earlier,
        "exchange_rates",
        {"currency": "USD", "observation_date": "2026-12-14", "kes_per_unit": 129.33},
        {"currency": "EUR", "observation_date": "2026-12-14", "kes_per_unit": 151.2},
    )
    return found


def rate(currency: str, day: int, value: float | None = 1.5, **more: Any) -> dict[str, Any]:
    date = f"2026-12-{day}"
    return {"currency": currency, "observation_date": date, "kes_per_unit": value, **more}


def _banks(name: str = "banks") -> dict[str, Any]:
    value = {**CURRENCIES_TABLE["value"], "name": name, "title": "Banks"}
    properties = {
        **value["items"]["properties"],
        "home": {
            "type": "string",
            "title": "Home currency",
            "description": "What it reports in.",
            "x-references": {"table": "currencies", "column": "code"},
        },
    }
    return {**value, "items": {"type": "object", "properties": properties}}


# --- Nothing after the run -----------------------------------------------------------------

type Change = Callable[[Store, UUID], object]

CHANGES: dict[str, Change] = {
    "insert rows": lambda s, r: s.insert(r, "exchange_rates", rate("USD", 15)),
    "insert a row and what refers to it": lambda s, r: (
        s.insert(r, "currencies", {"code": "GBP"}),
        s.insert(r, "exchange_rates", rate("GBP", 15)),
    ),
    "point an old row at a new one": lambda s, r: (
        s.change(r, "add_column", "add", f"{CODE}/peg", {**NOTE, "title": "Peg"}),
        s.insert(r, "currencies", {"code": "GBP"}),
        s.update(r, "currencies", {"code": "USD"}, peg="GBP"),
    ),
    "update a row twice": lambda s, r: (
        s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=1),
        s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=2),
    ),
    "update then delete a row": lambda s, r: (
        s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=None),
        s.delete(r, "exchange_rates", currency="USD"),
    ),
    "replace a row": lambda s, r: (
        s.delete(r, "exchange_rates", currency="USD"),
        s.insert(r, "exchange_rates", rate("USD", 14)),
    ),
    "insert, update and delete its own row": lambda s, r: (
        s.insert(r, "exchange_rates", rate("USD", 15)),
        s.update(
            r,
            "exchange_rates",
            {"currency": "USD", "observation_date": "2026-12-15"},
            kes_per_unit=2,
        ),
        s.delete(r, "exchange_rates", currency="USD", observation_date="2026-12-15"),
    ),
    "create and fill a table": lambda s, r: (
        s.change(r, "create_table", "add", "/properties/banks", _banks()),
        s.insert(r, "banks", {"code": "KCB", "home": "USD"}),
    ),
    "rename a table": lambda s, r: s.change(
        r, "change_table", "move", RATES, "/properties/fx_rates"
    ),
    "describe a table": lambda s, r: (
        s.change(r, "change_table", "replace", f"{RATES}/title", "FX"),
        s.change(r, "change_table", "replace", f"{RATES}/description", "It's; new."),
    ),
    "remove two tables of one name": lambda s, r: [
        s.change(r, "remove_table", "remove", RATES),
        s.change(r, "create_table", "add", RATES, EXCHANGE_RATES_TABLE["value"]),
        s.insert(r, "exchange_rates", rate("USD", 20)),
        s.change(r, "remove_table", "remove", RATES),
    ],
    "remove a table": lambda s, r: s.change(r, "remove_table", "remove", RATES),
    "fill, then remove a table": lambda s, r: (
        s.insert(r, "exchange_rates", rate("USD", 15)),
        s.change(r, "remove_table", "remove", RATES),
    ),
    "remove a table and make another by its name": lambda s, r: (
        s.change(r, "remove_table", "remove", RATES),
        s.change(r, "create_table", "add", RATES, _banks("exchange_rates")),
        s.insert(r, "exchange_rates", {"code": "KCB", "home": "EUR"}),
    ),
    "add and fill a column": lambda s, r: (
        s.change(r, "add_column", "add", f"{RATE_COLUMNS}/note", NOTE),
        s.insert(r, "exchange_rates", rate("USD", 15, note="n")),
        s.update(r, "exchange_rates", {"currency": "EUR"}, note="old row"),
    ),
    "retype a column, then store what only fits the new type": lambda s, r: (
        s.change(r, "change_column", "replace", f"{RATE_COLUMNS}/kes_per_unit", RATE_AS_TEXT),
        s.insert(r, "exchange_rates", {**rate("USD", 15), "kes_per_unit": "n/a"}),
        s.update(r, "exchange_rates", {"currency": "EUR"}, kes_per_unit="about 150"),
    ),
    "update, rename and update a column again": lambda s, r: (
        s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=1),
        s.change(
            r, "change_column", "move", f"{RATE_COLUMNS}/kes_per_unit", f"{RATE_COLUMNS}/rate"
        ),
        s.update(r, "exchange_rates", {"currency": "USD"}, rate=2),
    ),
    "rename a column others refer to": lambda s, r: s.change(
        r, "change_column", "move", f"{CODE}/code", f"{CODE}/iso_code"
    ),
    "remove a column": lambda s, r: s.change(
        r, "remove_column", "remove", f"{RATE_COLUMNS}/kes_per_unit"
    ),
    "drop a reference": lambda s, r: s.change(
        r,
        "change_column",
        "replace",
        f"{RATE_COLUMNS}/currency",
        {
            "type": "string",
            "title": "Currency",
            "description": "Any text.",
            "x-nullable": False,
            "x-primary-key": True,
        },
    ),
}


@pytest.mark.parametrize("name", CHANGES)
def test_a_run_with_nothing_after_it_is_undone_completely(store: Store, name: str) -> None:
    before = store.everything()
    run = store.run()
    CHANGES[name](store, run)
    assert store.everything() != before or name == "insert, update and delete its own row"

    plan = store.roll_back(run)

    assert store.everything() == before
    assert plan.to_json()["complete"] is True
    assert plan.to_json()["blocked"] == []
    again = store.plan(run).to_json()
    assert (again["complete"], again["reverts"]) == (True, [])


def test_a_run_that_did_everything_is_undone_in_one_go(store: Store) -> None:
    before = store.everything()
    run = store.run()
    store.change(run, "add_column", "add", f"{RATE_COLUMNS}/note", NOTE)
    store.insert(run, "exchange_rates", rate("USD", 15, note="n"))
    CHANGES["create and fill a table"](store, run)
    CHANGES["insert a row and what refers to it"](store, run)
    store.delete(run, "exchange_rates", currency="EUR")
    CHANGES["update, rename and update a column again"](store, run)
    CHANGES["rename a column others refer to"](store, run)
    CHANGES["rename a table"](store, run)
    store.change(run, "remove_table", "remove", "/properties/fx_rates")

    store.roll_back(run)

    assert store.everything() == before


def test_the_plan_says_what_will_be_reverted(store: Store) -> None:
    run = store.run()
    store.change(run, "add_column", "add", f"{RATE_COLUMNS}/note", NOTE)
    store.insert(run, "exchange_rates", rate("USD", 15), rate("USD", 16))
    store.update(run, "exchange_rates", {"currency": "EUR"}, note="x")

    assert store.plan(run).to_json() == {
        "complete": True,
        "reverts": [
            {"change": "add_column", "table": "Exchange rates", "column": "Note", "count": 1},
            {"change": "insert_rows", "table": "Exchange rates", "column": None, "count": 2},
            {"change": "update_rows", "table": "Exchange rates", "column": None, "count": 1},
        ],
        "blocked": [],
        "warnings": [],
    }


def test_reverted_changes_are_marked_and_no_longer_explain_values(
    store: Store, postgresql: Connection
) -> None:
    run = store.run()
    store.update(run, "exchange_rates", {"currency": "USD"}, kes_per_unit=1)
    store.change(run, "add_column", "add", f"{RATE_COLUMNS}/note", NOTE)
    row = next(r for r in store.rows("exchange_rates") if r["currency"] == "USD")

    store.roll_back(run)

    for table in ("schema_changes", "row_changes"):
        marked = postgresql.execute(
            f"SELECT count(*), count(reverted_by) FROM management.{table} WHERE run_id = %s",
            [run],
        ).fetchone()
        assert marked == (1, 1)
    with unit_of_work(store.runtime) as work:
        source = value_provenance(work, "exchange_rates", row["_row_id"], "kes_per_unit")
    assert str(source.run_id) == row["_run_id"]


# --- Later runs ----------------------------------------------------------------------------


BLOCKED: dict[str, tuple[Change, Change, set[str]]] = {
    "rows in a table it created": (
        CHANGES["create and fill a table"],
        lambda s, r: s.insert(r, "banks", {"code": "NCBA"}),
        {"create_table"},
    ),
    "values in a column it added": (
        CHANGES["add and fill a column"],
        lambda s, r: s.insert(r, "exchange_rates", rate("USD", 16, note="later")),
        {"add_column"},
    ),
    "an update in a column it added": (
        lambda s, r: s.change(r, "add_column", "add", f"{RATE_COLUMNS}/note", NOTE),
        lambda s, r: s.update(r, "exchange_rates", {"currency": "USD"}, note="later"),
        {"add_column"},
    ),
    "a change to a column it added": (
        lambda s, r: s.change(r, "add_column", "add", f"{RATE_COLUMNS}/note", NOTE),
        lambda s, r: s.change(
            r, "change_column", "move", f"{RATE_COLUMNS}/note", f"{RATE_COLUMNS}/remark"
        ),
        {"add_column"},
    ),
    "a column in a table it created": (
        lambda s, r: s.change(r, "create_table", "add", "/properties/banks", _banks()),
        lambda s, r: s.change(
            r, "add_column", "add", "/properties/banks/items/properties/note", NOTE
        ),
        {"create_table"},
    ),
    "a table that refers to one it created": (
        lambda s, r: s.change(
            r,
            "create_table",
            "add",
            "/properties/regions",
            {**CURRENCIES_TABLE["value"], "name": "regions", "title": "Regions"},
        ),
        lambda s, r: s.change(
            r,
            "add_column",
            "add",
            f"{RATE_COLUMNS}/region",
            {**NOTE, "x-references": {"table": "regions", "column": "code"}},
        ),
        {"create_table"},
    ),
    "a row it inserted, updated": (
        CHANGES["insert rows"],
        lambda s, r: s.update(
            r, "exchange_rates", {"observation_date": "2026-12-15"}, kes_per_unit=9
        ),
        {"insert_rows"},
    ),
    "a row it inserted, deleted": (
        CHANGES["insert rows"],
        lambda s, r: s.delete(r, "exchange_rates", observation_date="2026-12-15"),
        {"insert_rows"},
    ),
    "a row it updated, updated again": (
        lambda s, r: s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=1),
        lambda s, r: s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=2),
        {"update_rows"},
    ),
    "a row it updated, deleted": (
        lambda s, r: s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=1),
        lambda s, r: s.delete(r, "exchange_rates", currency="USD"),
        {"update_rows"},
    ),
    "a row it deleted, stored again": (
        lambda s, r: s.delete(r, "exchange_rates", currency="USD"),
        lambda s, r: s.insert(r, "exchange_rates", rate("USD", 14)),
        {"delete_rows"},
    ),
    "the row that one it deleted referred to": (
        lambda s, r: s.delete(r, "exchange_rates", currency="USD"),
        lambda s, r: s.delete(r, "currencies", code="USD"),
        {"delete_rows"},
    ),
    "a reference to a row it inserted": (
        lambda s, r: s.insert(r, "currencies", {"code": "GBP"}),
        lambda s, r: s.insert(r, "exchange_rates", rate("GBP", 15)),
        {"insert_rows"},
    ),
    "values stored after it changed their type": (
        lambda s, r: s.change(
            r, "change_column", "replace", f"{RATE_COLUMNS}/kes_per_unit", RATE_AS_TEXT
        ),
        lambda s, r: s.insert(r, "exchange_rates", {**rate("USD", 15), "kes_per_unit": "n/a"}),
        {"change_column"},
    ),
    "a table made under the name of one it removed": (
        lambda s, r: s.change(r, "remove_table", "remove", RATES),
        lambda s, r: s.change(r, "create_table", "add", RATES, _banks("exchange_rates")),
        {"remove_table"},
    ),
    "a new name for a table it renamed": (
        CHANGES["rename a table"],
        lambda s, r: s.change(
            r, "change_table", "move", "/properties/fx_rates", "/properties/rates"
        ),
        {"change_table"},
    ),
    "the table its rows are in, removed": (
        CHANGES["insert rows"],
        lambda s, r: s.change(r, "remove_table", "remove", RATES),
        {"insert_rows"},
    ),
    "the column it updated, retyped": (
        lambda s, r: s.update(r, "exchange_rates", {"currency": "USD"}, kes_per_unit=1),
        lambda s, r: s.change(
            r, "change_column", "replace", f"{RATE_COLUMNS}/kes_per_unit", RATE_AS_TEXT
        ),
        {"update_rows"},
    ),
}


@pytest.mark.parametrize("name", BLOCKED)
def test_what_a_later_run_depends_on_stays_until_that_run_is_rolled_back(
    store: Store, name: str
) -> None:
    first, second, expected = BLOCKED[name]
    before = store.everything()
    run, later = store.run("Weekly"), store.run("Daily")
    first(store, run)
    second(store, later)

    plan = store.roll_back(run).to_json()

    assert plan["complete"] is False
    assert {b["change"] for b in plan["blocked"]} == expected
    assert {(b["run_id"], b["run"]) for b in plan["blocked"]} == {(str(later), "Daily #1")}
    assert all(b["reason"] for b in plan["blocked"])

    assert store.roll_back(later).to_json()["complete"] is True
    assert store.roll_back(run).to_json()["complete"] is True
    assert store.everything() == before


def test_what_is_free_is_reverted_and_the_rest_stays(store: Store) -> None:
    run, later = store.run("Weekly"), store.run("Daily")
    CHANGES["add and fill a column"](store, run)
    store.insert(run, "currencies", {"code": "GBP"}, {"code": "JPY"})
    store.insert(later, "exchange_rates", rate("GBP", 16))

    plan = store.roll_back(run).to_json()

    assert {c["code"] for c in store.rows("currencies")} == {"USD", "EUR", "GBP"}
    assert "note" not in store.rows("exchange_rates")[0]
    assert {(r["change"], r["count"]) for r in plan["reverts"]} == {
        ("add_column", 1),
        ("insert_rows", 1),
        ("update_rows", 1),
    }
    assert [(b["change"], b["count"]) for b in plan["blocked"]] == [("insert_rows", 1)]
    store.everything()  # no drift


def test_a_change_stays_when_another_change_of_the_run_that_needs_it_stays(
    store: Store,
) -> None:
    run, later = store.run("Weekly"), store.run("Daily")
    regions = {**CURRENCIES_TABLE["value"], "name": "regions", "title": "Regions"}
    store.change(run, "create_table", "add", "/properties/regions", regions)
    store.insert(run, "regions", {"code": "EA"})
    store.change(
        run,
        "add_column",
        "add",
        f"{RATE_COLUMNS}/region",
        {**NOTE, "x-references": {"table": "regions", "column": "code"}},
    )
    store.insert(run, "exchange_rates", rate("USD", 15, region="EA"))
    store.update(later, "exchange_rates", {"observation_date": "2026-12-15"}, kes_per_unit=7)

    plan = store.roll_back(run).to_json()

    assert plan["reverts"] == []
    assert {(b["change"], b["table"], b["run"]) for b in plan["blocked"]} == {
        ("create_table", "Regions", "Daily #1"),
        ("insert_rows", "Regions", "Daily #1"),
        ("add_column", "Exchange rates", "Daily #1"),
        ("insert_rows", "Exchange rates", "Daily #1"),
    }


@pytest.mark.parametrize(
    "later_change",
    [
        lambda s, r: s.insert(r, "currencies", {"code": "GBP"}),
        lambda s, r: s.change(r, "add_column", "add", f"{RATE_COLUMNS}/other", NOTE),
        lambda s, r: s.insert(r, "exchange_rates", rate("EUR", 16)),
        lambda s, r: s.update(r, "exchange_rates", {"currency": "EUR"}, kes_per_unit=3),
    ],
    ids=["other table", "other column", "rows without the new column", "other row"],
)
def test_a_later_run_that_depends_on_nothing_blocks_nothing(
    store: Store, later_change: Change
) -> None:
    run, later = store.run("Weekly"), store.run("Daily")
    store.change(run, "add_column", "add", f"{RATE_COLUMNS}/note", NOTE)
    store.insert(run, "exchange_rates", rate("USD", 15, note="n"))
    later_change(store, later)

    assert store.roll_back(run).to_json()["blocked"] == []
    store.everything()  # no drift


def test_a_failure_halfway_changes_nothing(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    run = store.run()
    CHANGES["add and fill a column"](store, run)
    before = store.everything()

    def _fail(*_: object, **__: object) -> None:
        raise RuntimeError("halfway")

    monkeypatch.setattr("crud.rollback.restore_description", _fail)
    with pytest.raises(RuntimeError, match="halfway"):
        store.roll_back(run)

    assert store.everything() == before


# --- Any order of changes ------------------------------------------------------------------


def _random_change(store: Store, run: UUID, choose: random.Random) -> None:
    """Make one random change that suits the tables as they are now."""
    with unit_of_work(store.runtime) as work:
        schema = load_schema(work.connection, work.tables)
    if not schema:
        return
    table = schema[choose.choice(sorted(schema))]
    path, columns = f"/properties/{table.name}", f"/properties/{table.name}/items/properties"
    column = choose.choice(table.columns)
    new_name = f"n{choose.randrange(6)}"
    rows = store.rows(table.name)
    keys = {
        name: [row[key] for row in store.rows(name)]
        for name, other in schema.items()
        if len(other.primary_key) == 1
        for key in other.primary_key
    }

    def _value(of: ColumnSchema) -> Any:
        if of.references is not None:
            return choose.choice(keys[of.references.table] or [None])
        if of.format == "date":
            return f"2026-12-{choose.randrange(10, 16)}"
        return choose.randrange(5) if of.json_type == "number" else choose.choice("ABCDEF")

    row = choose.choice(rows) if rows else {}
    where = {k: row.get(k) for k in table.primary_key}
    plain = [c for c in table.columns if not c.is_primary_key]
    link = choose.choice(sorted(schema))
    match choose.randrange(14):
        case 0 | 1 | 2 | 3:
            store.insert(run, table.name, {c.name: _value(c) for c in table.columns})
        case 4 | 5 | 6 if plain:
            changed = choose.choice(plain)
            store.update(run, table.name, where, **{changed.name: _value(changed)})
        case 7:
            store.delete(run, table.name, **where)
        case 8 if len(schema[link].primary_key) == 1:
            target = {"table": link, "column": schema[link].primary_key[0]}
            store.change(
                run, "add_column", "add", f"{columns}/{new_name}", {**NOTE, "x-references": target}
            )
        case 9:
            store.change(run, "add_column", "add", f"{columns}/{new_name}", NOTE)
        case 10:
            value = {**_banks(new_name), "title": new_name}
            store.change(run, "create_table", "add", f"/properties/{new_name}", value)
        case 11:
            if choose.random() < 0.5:
                store.change(run, "change_table", "move", path, f"/properties/{new_name}")
            else:
                store.change(run, "remove_table", "remove", path)
        case 12:
            if choose.random() < 0.5:
                store.change(
                    run,
                    "change_column",
                    "move",
                    f"{columns}/{column.name}",
                    f"{columns}/{new_name}",
                )
            else:
                store.change(run, "remove_column", "remove", f"{columns}/{column.name}")
        case 13 if column.references is None and not column.is_primary_key:
            store.change(run, "change_column", "replace", f"{columns}/{column.name}", RATE_AS_TEXT)


FOUND_A_BUG = (1049, 1062, 1134, 1179, 1180, 1184, 1289, 2021, 2143, 3010, 3014, 3103, 3245, 5005)
"""Histories that once couldn't be undone: names used again, rows that were gone and more."""

MORE_SEEDS = range(int(os.environ.get("ROLLBACK_SEEDS", "0")))
"""Set ROLLBACK_SEEDS to a number to try that many other histories after changing the planner."""


@pytest.mark.parametrize("seed", [*FOUND_A_BUG, *MORE_SEEDS])
def test_runs_that_made_any_changes_can_all_be_undone(store: Store, seed: int) -> None:
    """Whatever three runs did, in turns or not, rolling them all back leaves no trace."""
    choose = random.Random(seed)  # noqa: S311 - picks test data
    before = store.everything()
    runs = [store.run(name) for name in ("Weekly", "Daily", "Hourly")]
    one_by_one = seed % 3 == 0
    for turn in range(27):
        run = runs[turn // 9] if one_by_one else choose.choice(runs)
        with contextlib.suppress(StructureError, RowError, AssertionError):
            _random_change(store, run, choose)

    for round_ in range(20):
        newest_first = one_by_one and round_ == 0
        order = runs[::-1] if newest_first else choose.sample(runs, 3)
        reverted = False
        for run in order:
            plan = store.plan(run)
            assert not (newest_first and plan.blocked)
            reverted = reverted or bool(plan.reverts)
            store.roll_back(run)
            store.everything()  # no drift, even after a partial rollback
        if not reverted:
            break

    assert [store.plan(run).blocked for run in runs] == [[], [], []]
    assert store.everything() == before
