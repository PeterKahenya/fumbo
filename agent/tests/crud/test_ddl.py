"""Turning structure operations into DDL and its inverse, without a database (plan F8.1)."""

from typing import Any

import pytest

from crud.ddl import PlannedChange, StructureError, default_sql_type, plan_change
from schema.description import ColumnSchema, Reference, Schema, TableSchema
from schema.operations import parse_operation
from tests.schema.test_operations import column, table

ARCHIVE = "rates__archive_1"


def _sql(statements: list[Any]) -> str:
    return "\n".join(statement.as_string() for statement in statements)


def _col(name: str, **overrides: Any) -> ColumnSchema:
    values: dict[str, Any] = {
        "name": name,
        "title": name.title(),
        "description": f"The {name}.",
        "json_type": "string",
        "format": None,
        "sql_type": "TEXT",
        "nullable": True,
        "is_primary_key": False,
        "references": None,
    }
    return ColumnSchema(**(values | overrides))


RATES = TableSchema(
    name="rates",
    title="Rates",
    description="Exchange rates.",
    columns=(
        _col("currency", nullable=False, is_primary_key=True),
        _col("rate", json_type="number", sql_type="NUMERIC"),
    ),
)
CURRENCIES = TableSchema(
    name="currencies",
    title="Currencies",
    description="Currencies.",
    columns=(_col("code", nullable=False, is_primary_key=True),),
)
SCHEMA: Schema = {"rates": RATES, "currencies": CURRENCIES}


def _plan(tool: str, payload: dict[str, Any], before: Schema = SCHEMA) -> PlannedChange:
    return plan_change(before, parse_operation(tool, payload), archive_name=ARCHIVE)


# --- Types ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("json_type", "format_", "expected"),
    [
        ("string", None, "TEXT"),
        ("string", "date", "DATE"),
        ("string", "date-time", "TIMESTAMPTZ"),
        ("string", "uuid", "UUID"),
        ("number", None, "NUMERIC"),
        ("integer", None, "BIGINT"),
        ("boolean", None, "BOOLEAN"),
        ("object", None, "JSONB"),
        ("array", None, "JSONB"),
    ],
)
def test_json_types_map_to_postgresql_types(
    json_type: str, format_: str | None, expected: str
) -> None:
    assert default_sql_type(json_type, format_) == expected


# --- create_table --------------------------------------------------------------------------


def _create_fx() -> PlannedChange:
    return _plan(
        "create_table",
        {
            "op": "add",
            "path": "/properties/fx",
            "value": table(
                "fx",
                currency=column(
                    **{
                        "x-primary-key": True,
                        "x-references": {"table": "currencies", "column": "code"},
                    }
                ),
                day=column(
                    format="date",
                    title="Day",
                    description="Trading day.",
                    **{"x-primary-key": True},
                ),
                rate=column(
                    type="number",
                    title="Rate",
                    description="KES.",
                    **{"x-sql-type": "NUMERIC(12,4)"},
                ),
            ),
        },
    )


def test_create_table_adds_the_data_columns_key_and_system_columns() -> None:
    ddl = _sql(_create_fx().statements)

    assert 'CREATE TABLE "data"."fx"' in ddl
    assert '"currency" TEXT NOT NULL' in ddl
    assert '"day" DATE NOT NULL' in ddl
    assert '"rate" NUMERIC(12,4)' in ddl
    assert 'CONSTRAINT "fx.pkey" PRIMARY KEY ("currency", "day")' in ddl
    assert '"_row_id" BIGINT GENERATED ALWAYS AS IDENTITY' in ddl
    assert 'CONSTRAINT "fx._row_id.key" UNIQUE ("_row_id")' in ddl
    assert '"_run_id" UUID NOT NULL REFERENCES "management"."runs" ("id")' in ddl
    assert '"_source_section" INTEGER' in ddl
    assert '"_inserted_at" TIMESTAMPTZ NOT NULL DEFAULT now()' in ddl


def test_create_table_indexes_the_run_and_each_reference() -> None:
    ddl = _sql(_create_fx().statements)

    assert 'CREATE INDEX "fx._run_id.idx" ON "data"."fx" ("_run_id")' in ddl
    assert (
        'CONSTRAINT "fx.currency.fkey" FOREIGN KEY ("currency") '
        'REFERENCES "data"."currencies" ("code")'
    ) in ddl
    assert 'CREATE INDEX "fx.currency.idx" ON "data"."fx" ("currency")' in ddl


def test_create_table_writes_descriptions_as_comments() -> None:
    ddl = _sql(_create_fx().statements)

    assert """COMMENT ON TABLE "data"."fx" IS 'Exchange rates.'""" in ddl
    assert """COMMENT ON COLUMN "data"."fx"."day" IS 'Trading day.'""" in ddl


def test_create_table_is_undone_by_dropping_it() -> None:
    assert _sql(_create_fx().inverse) == 'DROP TABLE "data"."fx"'


def test_create_table_adds_the_table_to_the_schema_description() -> None:
    after = _create_fx().after["fx"]

    assert [c.name for c in after.columns] == ["currency", "day", "rate"]
    assert after.column("currency") is not None
    assert after.column("currency").references == Reference("currencies", "code")  # type: ignore[union-attr]
    assert after.primary_key == ["currency", "day"]


def test_a_table_that_already_exists_cannot_be_created() -> None:
    with pytest.raises(StructureError, match="already exists"):
        _plan("create_table", {"op": "add", "path": "/properties/rates", "value": table()})


@pytest.mark.parametrize(
    ("reference", "message"),
    [
        ({"table": "nope", "column": "code"}, "no table"),
        ({"table": "rates", "column": "rate"}, "primary key"),
    ],
)
def test_a_reference_must_name_another_tables_single_key_column(
    reference: dict[str, str], message: str
) -> None:
    with pytest.raises(StructureError, match=message):
        _plan(
            "create_table",
            {
                "op": "add",
                "path": "/properties/fx",
                "value": table(
                    "fx", currency=column(**{"x-primary-key": True, "x-references": reference})
                ),
            },
        )


def test_hostile_text_in_descriptions_is_quoted_as_a_literal() -> None:
    plan = _plan(
        "change_table",
        {"op": "replace", "path": "/properties/rates/description", "value": "x'; DROP TABLE y; --"},
    )

    assert _sql(plan.statements) == """COMMENT ON TABLE "data"."rates" IS 'x''; DROP TABLE y; --'"""


# --- change_table --------------------------------------------------------------------------


def test_changing_a_tables_title_needs_no_ddl() -> None:
    plan = _plan(
        "change_table", {"op": "replace", "path": "/properties/rates/title", "value": "FX"}
    )

    assert plan.statements == []
    assert plan.after["rates"].title == "FX"


def test_renaming_a_table_renames_its_key_and_indexes_and_can_be_undone() -> None:
    plan = _plan(
        "change_table", {"op": "move", "from": "/properties/rates", "path": "/properties/fx"}
    )

    ddl = _sql(plan.statements)
    assert 'ALTER TABLE "data"."rates" RENAME TO "fx"' in ddl
    assert 'ALTER TABLE "data"."fx" RENAME CONSTRAINT "rates.pkey" TO "fx.pkey"' in ddl
    assert 'ALTER INDEX "data"."rates._run_id.idx" RENAME TO "fx._run_id.idx"' in ddl
    assert 'ALTER TABLE "data"."fx" RENAME TO "rates"' in _sql(plan.inverse)
    assert "fx" in plan.after
    assert "rates" not in plan.after


def test_renaming_to_a_name_in_use_is_refused() -> None:
    with pytest.raises(StructureError, match="already exists"):
        _plan(
            "change_table",
            {"op": "move", "from": "/properties/rates", "path": "/properties/currencies"},
        )


# --- remove_table --------------------------------------------------------------------------


def test_removing_a_table_moves_it_to_the_archive_and_can_be_undone() -> None:
    plan = _plan("remove_table", {"op": "remove", "path": "/properties/rates"})

    ddl, inverse = _sql(plan.statements), _sql(plan.inverse)
    assert f'ALTER TABLE "data"."rates" RENAME TO "{ARCHIVE}"' in ddl
    assert f'ALTER INDEX "data"."rates._run_id.idx" RENAME TO "{ARCHIVE}._run_id.idx"' in ddl
    assert ddl.endswith(f'ALTER TABLE "data"."{ARCHIVE}" SET SCHEMA "data_archive"')
    assert inverse.startswith(f'ALTER TABLE "data_archive"."{ARCHIVE}" SET SCHEMA "data"')
    assert f'ALTER TABLE "data"."{ARCHIVE}" RENAME TO "rates"' in inverse
    assert f'ALTER INDEX "data"."{ARCHIVE}._run_id.idx" RENAME TO "rates._run_id.idx"' in inverse
    assert plan.archive_ref == f"data_archive.{ARCHIVE}"
    assert "rates" not in plan.after


def test_a_table_other_tables_refer_to_cannot_be_removed() -> None:
    fx = TableSchema(
        name="fx",
        title="FX",
        description="FX.",
        columns=(
            _col("currency", is_primary_key=True, references=Reference("currencies", "code")),
        ),
    )

    with pytest.raises(StructureError, match="fx refers to it"):
        _plan(
            "remove_table", {"op": "remove", "path": "/properties/currencies"}, {**SCHEMA, "fx": fx}
        )


def test_a_table_that_does_not_exist_cannot_be_changed() -> None:
    with pytest.raises(StructureError, match="no table nope"):
        _plan("remove_table", {"op": "remove", "path": "/properties/nope"})


# --- add_column ----------------------------------------------------------------------------


def test_adding_a_column_adds_it_with_its_comment_and_can_be_undone() -> None:
    plan = _plan(
        "add_column",
        {"op": "add", "path": "/properties/rates/items/properties/note", "value": column()},
    )

    ddl = _sql(plan.statements)
    assert 'ALTER TABLE "data"."rates" ADD COLUMN "note" TEXT' in ddl
    assert 'COMMENT ON COLUMN "data"."rates"."note"' in ddl
    assert _sql(plan.inverse) == 'ALTER TABLE "data"."rates" DROP COLUMN "note"'


def test_adding_a_column_that_exists_is_refused() -> None:
    with pytest.raises(StructureError, match="already has a column rate"):
        _plan(
            "add_column",
            {"op": "add", "path": "/properties/rates/items/properties/rate", "value": column()},
        )


def test_adding_a_key_column_rebuilds_the_primary_key() -> None:
    plan = _plan(
        "add_column",
        {
            "op": "add",
            "path": "/properties/rates/items/properties/day",
            "value": column(format="date", **{"x-primary-key": True}),
        },
    )

    ddl = _sql(plan.statements)
    assert 'ALTER TABLE "data"."rates" DROP CONSTRAINT "rates.pkey"' in ddl
    assert 'ADD CONSTRAINT "rates.pkey" PRIMARY KEY ("currency", "day")' in ddl
    assert 'ADD CONSTRAINT "rates.pkey" PRIMARY KEY ("currency")' in _sql(plan.inverse)


# --- change_column -------------------------------------------------------------------------


def test_changing_a_columns_type_archives_its_values_and_converts_them() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "replace",
            "path": "/properties/rates/items/properties/rate",
            "value": column(
                type="number",
                title="Rate",
                description="The rate.",
                **{"x-sql-type": "NUMERIC(12,4)"},
            ),
        },
    )

    ddl = _sql(plan.statements)
    assert (
        f'CREATE TABLE "data_archive"."{ARCHIVE}" AS SELECT "_row_id", "rate" FROM "data"."rates"'
    ) in ddl
    assert (
        'ALTER TABLE "data"."rates" ALTER COLUMN "rate" TYPE NUMERIC(12,4) '
        'USING "rate"::NUMERIC(12,4)'
    ) in ddl
    inverse = _sql(plan.inverse)
    assert 'ALTER COLUMN "rate" TYPE NUMERIC USING "rate"::TEXT::NUMERIC' in inverse
    assert (
        f'UPDATE "data"."rates" SET "rate" = "a"."rate" FROM "data_archive"."{ARCHIVE}"' in inverse
    )
    assert plan.archive_ref == f"data_archive.{ARCHIVE}"


def test_changing_only_a_columns_description_changes_its_comment() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "replace",
            "path": "/properties/rates/items/properties/rate",
            "value": column(type="number", title="Rate", description="KES per unit."),
        },
    )

    assert _sql(plan.statements) == """COMMENT ON COLUMN "data"."rates"."rate" IS 'KES per unit.'"""
    assert _sql(plan.inverse) == """COMMENT ON COLUMN "data"."rates"."rate" IS 'The rate.'"""
    assert plan.archive_ref is None


def test_making_a_column_required_sets_not_null_and_can_be_undone() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "replace",
            "path": "/properties/rates/items/properties/rate",
            "value": column(
                type="number", title="Rate", description="The rate.", **{"x-nullable": False}
            ),
        },
    )

    assert 'ALTER COLUMN "rate" SET NOT NULL' in _sql(plan.statements)
    assert 'ALTER COLUMN "rate" DROP NOT NULL' in _sql(plan.inverse)


def test_adding_a_reference_adds_a_foreign_key_and_index() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "replace",
            "path": "/properties/rates/items/properties/currency",
            "value": column(
                title="Currency",
                description="The currency.",
                **{
                    "x-primary-key": True,
                    "x-nullable": False,
                    "x-references": {"table": "currencies", "column": "code"},
                },
            ),
        },
    )

    ddl = _sql(plan.statements)
    assert 'ADD CONSTRAINT "rates.currency.fkey" FOREIGN KEY ("currency")' in ddl
    assert 'CREATE INDEX "rates.currency.idx"' in ddl
    inverse = _sql(plan.inverse)
    assert 'DROP CONSTRAINT "rates.currency.fkey"' in inverse
    assert 'DROP INDEX "data"."rates.currency.idx"' in inverse


def test_the_last_key_column_cannot_stop_being_part_of_the_key() -> None:
    with pytest.raises(StructureError, match="primary key"):
        _plan(
            "change_column",
            {
                "op": "replace",
                "path": "/properties/rates/items/properties/currency",
                "value": column(title="Currency", description="The currency."),
            },
        )


def test_renaming_a_column_renames_it_and_can_be_undone() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "move",
            "from": "/properties/rates/items/properties/rate",
            "path": "/properties/rates/items/properties/kes_per_unit",
        },
    )

    assert 'RENAME COLUMN "rate" TO "kes_per_unit"' in _sql(plan.statements)
    assert 'RENAME COLUMN "kes_per_unit" TO "rate"' in _sql(plan.inverse)
    assert plan.after["rates"].column("kes_per_unit") is not None


def test_a_column_that_does_not_exist_cannot_be_changed() -> None:
    with pytest.raises(StructureError, match="no column nope"):
        _plan(
            "change_column",
            {"op": "replace", "path": "/properties/rates/items/properties/nope", "value": column()},
        )


# --- remove_column -------------------------------------------------------------------------


def test_removing_a_column_archives_its_values_then_drops_it() -> None:
    plan = _plan(
        "remove_column", {"op": "remove", "path": "/properties/rates/items/properties/rate"}
    )

    assert _sql(plan.statements) == (
        f'CREATE TABLE "data_archive"."{ARCHIVE}" AS SELECT "_row_id", "rate" FROM "data"."rates"\n'
        'ALTER TABLE "data"."rates" DROP COLUMN "rate"'
    )
    inverse = _sql(plan.inverse)
    assert 'ALTER TABLE "data"."rates" ADD COLUMN "rate" NUMERIC' in inverse
    assert f'FROM "data_archive"."{ARCHIVE}"' in inverse
    assert plan.after["rates"].column("rate") is None


def test_the_only_key_column_cannot_be_removed() -> None:
    with pytest.raises(StructureError, match="primary key"):
        _plan(
            "remove_column",
            {"op": "remove", "path": "/properties/rates/items/properties/currency"},
        )


def test_a_column_another_table_refers_to_cannot_be_removed() -> None:
    fx = TableSchema(
        name="fx",
        title="FX",
        description="FX.",
        columns=(
            _col("id", is_primary_key=True),
            _col("currency", references=Reference("currencies", "code")),
        ),
    )
    currencies = TableSchema(
        name="currencies",
        title="Currencies",
        description="Currencies.",
        columns=(_col("code", is_primary_key=True), _col("id2", is_primary_key=True)),
    )

    with pytest.raises(StructureError, match="fx refers to it"):
        _plan(
            "remove_column",
            {"op": "remove", "path": "/properties/currencies/items/properties/code"},
            {"fx": fx, "currencies": currencies},
        )


# --- Edge cases ----------------------------------------------------------------------------

FX = TableSchema(
    name="fx",
    title="FX",
    description="FX.",
    columns=(
        _col("day", is_primary_key=True, nullable=False),
        _col(
            "currency",
            is_primary_key=True,
            nullable=False,
            references=Reference("currencies", "code"),
        ),
        _col("rate", json_type="number", sql_type="NUMERIC", nullable=False),
    ),
)
WITH_FX: Schema = {**SCHEMA, "fx": FX}


def test_long_constraint_names_are_shortened_with_a_hash_to_63_characters() -> None:
    name = "a" * 63
    plan = _plan(
        "create_table",
        {"op": "add", "path": f"/properties/{name}", "value": table(name)},
        {},
    )

    ddl = _sql(plan.statements)
    long_names = [part for part in ddl.split('"') if part.startswith("aaaa") and part != name]
    assert long_names
    assert all(len(part) <= 63 for part in long_names)
    assert len(set(long_names)) == len(long_names)


def test_a_reference_must_have_the_same_type_as_its_target() -> None:
    with pytest.raises(StructureError, match="same type"):
        _plan(
            "add_column",
            {
                "op": "add",
                "path": "/properties/rates/items/properties/code",
                "value": column(
                    type="integer", **{"x-references": {"table": "currencies", "column": "code"}}
                ),
            },
        )


def test_adding_a_column_with_a_reference_adds_its_foreign_key() -> None:
    plan = _plan(
        "add_column",
        {
            "op": "add",
            "path": "/properties/rates/items/properties/base",
            "value": column(**{"x-references": {"table": "currencies", "column": "code"}}),
        },
    )

    assert 'ADD CONSTRAINT "rates.base.fkey" FOREIGN KEY ("base")' in _sql(plan.statements)


def test_a_referenced_key_cannot_change_type() -> None:
    with pytest.raises(StructureError, match="refer to it"):
        _plan(
            "change_column",
            {
                "op": "replace",
                "path": "/properties/currencies/items/properties/code",
                "value": column(
                    type="integer", title="Code", description="Code.", **{"x-primary-key": True}
                ),
            },
            WITH_FX,
        )


def test_dropping_a_reference_drops_its_foreign_key_and_can_be_undone() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "replace",
            "path": "/properties/fx/items/properties/currency",
            "value": column(
                title="Currency", description="The currency.", **{"x-primary-key": True}
            ),
        },
        WITH_FX,
    )

    assert 'DROP CONSTRAINT "fx.currency.fkey"' in _sql(plan.statements)
    assert 'ADD CONSTRAINT "fx.currency.fkey"' in _sql(plan.inverse)


def test_taking_a_column_out_of_the_key_rebuilds_the_key_both_ways() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "replace",
            "path": "/properties/fx/items/properties/day",
            "value": column(title="Day", description="The day.", **{"x-nullable": False}),
        },
        WITH_FX,
    )

    assert 'PRIMARY KEY ("currency")' in _sql(plan.statements)
    assert 'PRIMARY KEY ("day", "currency")' in _sql(plan.inverse)


def test_renaming_a_table_renames_its_foreign_keys_and_follows_references() -> None:
    plan = _plan(
        "change_table",
        {"op": "move", "from": "/properties/currencies", "path": "/properties/iso"},
        WITH_FX,
    )

    assert plan.after["fx"].column("currency").references == Reference("iso", "code")  # type: ignore[union-attr]
    fx_plan = _plan(
        "change_table",
        {"op": "move", "from": "/properties/fx", "path": "/properties/rates2"},
        WITH_FX,
    )
    ddl = _sql(fx_plan.statements)
    assert 'RENAME CONSTRAINT "fx.currency.fkey" TO "rates2.currency.fkey"' in ddl
    assert 'ALTER INDEX "data"."fx.currency.idx" RENAME TO "rates2.currency.idx"' in ddl


def test_renaming_a_referenced_column_follows_the_reference() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "move",
            "from": "/properties/currencies/items/properties/code",
            "path": "/properties/currencies/items/properties/iso",
        },
        WITH_FX,
    )

    assert plan.after["fx"].column("currency").references == Reference("currencies", "iso")  # type: ignore[union-attr]


def test_renaming_a_column_with_a_reference_renames_its_foreign_key() -> None:
    plan = _plan(
        "change_column",
        {
            "op": "move",
            "from": "/properties/fx/items/properties/currency",
            "path": "/properties/fx/items/properties/code",
        },
        WITH_FX,
    )

    assert 'RENAME CONSTRAINT "fx.currency.fkey" TO "fx.code.fkey"' in _sql(plan.statements)


def test_renaming_a_column_onto_another_is_refused() -> None:
    with pytest.raises(StructureError, match="already has a column rate"):
        _plan(
            "change_column",
            {
                "op": "move",
                "from": "/properties/fx/items/properties/day",
                "path": "/properties/fx/items/properties/rate",
            },
            WITH_FX,
        )


def test_removing_one_key_column_keeps_the_rest_of_the_key_and_can_be_undone() -> None:
    plan = _plan(
        "remove_column",
        {"op": "remove", "path": "/properties/fx/items/properties/currency"},
        WITH_FX,
    )

    assert 'PRIMARY KEY ("day")' in _sql(plan.statements)
    inverse = _sql(plan.inverse)
    assert 'PRIMARY KEY ("day", "currency")' in inverse
    assert 'ADD CONSTRAINT "fx.currency.fkey"' in inverse


def test_removing_a_required_column_restores_not_null_when_undone() -> None:
    plan = _plan(
        "remove_column", {"op": "remove", "path": "/properties/fx/items/properties/rate"}, WITH_FX
    )

    assert 'ALTER COLUMN "rate" SET NOT NULL' in _sql(plan.inverse)
