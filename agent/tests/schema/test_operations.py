"""Validating the structure operations the model proposes (architecture §4.3, plan F8.1)."""

from typing import Any

import pytest
from pydantic import ValidationError

from schema.operations import (
    AddColumn,
    ChangeColumn,
    ChangeTable,
    CreateTable,
    RemoveColumn,
    RemoveTable,
    parse_operation,
)


def column(**overrides: Any) -> dict[str, Any]:
    """A valid column spec; `overrides` replace or add keys."""
    return {"type": "string", "title": "Currency", "description": "ISO 4217 code."} | overrides


def table(name: str = "rates", **columns: dict[str, Any]) -> dict[str, Any]:
    """A valid table value with the given columns, or one primary-key column."""
    return {
        "name": name,
        "title": "Rates",
        "description": "Exchange rates.",
        "type": "array",
        "items": {
            "type": "object",
            "properties": columns or {"currency": column(**{"x-primary-key": True})},
        },
    }


def test_a_create_table_operation_is_parsed() -> None:
    operation = parse_operation(
        "create_table", {"op": "add", "path": "/properties/rates", "value": table()}
    )

    assert isinstance(operation, CreateTable)
    assert operation.table == "rates"
    assert operation.value.items.properties["currency"].primary_key is True


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("_x", "reserved"),
        ("1a", "lower-case"),
        ("Rates", "lower-case"),
        ("a" * 64, "63"),
        ("a;drop", "lower-case"),
        ("é", "lower-case"),
    ],
)
def test_unsafe_or_reserved_table_names_are_refused(name: str, reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        parse_operation(
            "create_table", {"op": "add", "path": f"/properties/{name}", "value": table(name)}
        )


def test_unsafe_column_names_are_refused() -> None:
    with pytest.raises(ValidationError, match="reserved"):
        parse_operation(
            "create_table",
            {"op": "add", "path": "/properties/rates", "value": table(_row_id=column())},
        )


def test_the_path_and_the_tables_name_must_agree() -> None:
    with pytest.raises(ValidationError, match="must match"):
        parse_operation(
            "create_table", {"op": "add", "path": "/properties/other", "value": table()}
        )


@pytest.mark.parametrize("missing", ["title", "description"])
def test_a_column_needs_a_title_and_a_description(missing: str) -> None:
    spec = column(**{"x-primary-key": True})
    del spec[missing]

    with pytest.raises(ValidationError, match=missing):
        parse_operation(
            "create_table",
            {"op": "add", "path": "/properties/rates", "value": table(currency=spec)},
        )


def test_a_table_needs_at_least_one_column() -> None:
    value = table()
    value["items"]["properties"] = {}

    with pytest.raises(ValidationError, match="at least one column"):
        parse_operation("create_table", {"op": "add", "path": "/properties/rates", "value": value})


def test_a_new_table_needs_a_primary_key() -> None:
    with pytest.raises(ValidationError, match="primary key"):
        parse_operation(
            "create_table",
            {"op": "add", "path": "/properties/rates", "value": table(currency=column())},
        )


@pytest.mark.parametrize("type", ["object", "array"])
def test_a_key_column_holds_a_plain_value(type: str) -> None:
    key = column(type=type) | {"x-primary-key": True}

    with pytest.raises(ValidationError, match="can't be part of the primary key"):
        parse_operation(
            "create_table",
            {"op": "add", "path": "/properties/rates", "value": table(tags=key)},
        )


def test_unknown_keys_are_refused() -> None:
    with pytest.raises(ValidationError, match="nullable"):
        parse_operation(
            "add_column",
            {
                "op": "add",
                "path": "/properties/rates/items/properties/note",
                "value": column(nullable=True),
            },
        )


@pytest.mark.parametrize(
    "sql_type", ["NUMERIC(12,4)", "numeric(6, 3)", "VARCHAR(20)", "DOUBLE PRECISION"]
)
def test_allowed_sql_types_are_accepted(sql_type: str) -> None:
    json_type = "string" if sql_type.upper().startswith("VARCHAR") else "number"
    operation = parse_operation(
        "add_column",
        {
            "op": "add",
            "path": "/properties/rates/items/properties/rate",
            "value": column(type=json_type, **{"x-sql-type": sql_type}),
        },
    )

    assert isinstance(operation, AddColumn)


@pytest.mark.parametrize(
    "sql_type",
    ["TEXT); DROP TABLE x; --", "NUMERIC(2000,1)", "NUMERIC(4,6)", "MONEY", "serial", "TEXT[]"],
)
def test_sql_types_off_the_allow_list_are_refused(sql_type: str) -> None:
    with pytest.raises(ValidationError, match="x-sql-type"):
        parse_operation(
            "add_column",
            {
                "op": "add",
                "path": "/properties/rates/items/properties/rate",
                "value": column(type="number", **{"x-sql-type": sql_type}),
            },
        )


def test_an_sql_type_must_suit_the_json_type() -> None:
    with pytest.raises(ValidationError, match="doesn't suit"):
        parse_operation(
            "add_column",
            {
                "op": "add",
                "path": "/properties/rates/items/properties/rate",
                "value": column(type="string", **{"x-sql-type": "NUMERIC"}),
            },
        )


@pytest.mark.parametrize(
    ("tool", "payload", "kind"),
    [
        (
            "change_table",
            {"op": "replace", "path": "/properties/rates/description", "value": "x"},
            ChangeTable,
        ),
        (
            "change_table",
            {"op": "replace", "path": "/properties/rates/title", "value": "x"},
            ChangeTable,
        ),
        (
            "change_table",
            {"op": "move", "from": "/properties/rates", "path": "/properties/fx"},
            ChangeTable,
        ),
        ("remove_table", {"op": "remove", "path": "/properties/rates"}, RemoveTable),
        (
            "change_column",
            {"op": "replace", "path": "/properties/rates/items/properties/c", "value": column()},
            ChangeColumn,
        ),
        (
            "change_column",
            {
                "op": "move",
                "from": "/properties/rates/items/properties/c",
                "path": "/properties/rates/items/properties/d",
            },
            ChangeColumn,
        ),
        (
            "remove_column",
            {"op": "remove", "path": "/properties/rates/items/properties/c"},
            RemoveColumn,
        ),
    ],
)
def test_each_structure_tool_parses_its_operations(
    tool: str, payload: dict[str, Any], kind: type
) -> None:
    assert isinstance(parse_operation(tool, payload), kind)


def test_a_column_cannot_be_moved_to_another_table() -> None:
    with pytest.raises(ValidationError, match="same table"):
        parse_operation(
            "change_column",
            {
                "op": "move",
                "from": "/properties/rates/items/properties/c",
                "path": "/properties/other/items/properties/c",
            },
        )


def test_a_path_that_names_the_wrong_thing_is_refused() -> None:
    with pytest.raises(ValidationError, match="/properties/<table>/items/properties/<column>"):
        parse_operation("remove_column", {"op": "remove", "path": "/properties/rates"})
