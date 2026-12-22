"""What a change that needs approval would do, worked out before anyone is asked (§5.7).

A preview is stored with its operation and read by the approval screen. Everything in
it is plain JSON. A change that could never be applied is refused here, so an admin is
only asked about changes that make sense.
"""

from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from sqlalchemy import select

from crud.ddl import DATA, PlannedChange, StructureError, plan_change
from crud.rows import RowsPreview
from crud.schema_description import load_schema, render_table
from runtime import Work
from schema.description import ColumnSchema, TableSchema
from schema.operations import Operation, sql_type_family

_TEXT_FAMILIES = {"TEXT", "VARCHAR"}


def preview_structure(work: Work, operation: Operation) -> dict[str, Any]:
    """Describe what a structure operation would do to the live tables.

    Args:
        work: The unit of work to look in. Nothing is changed.
        operation: The validated operation.

    Returns:
        `table`, `table_title`, `change` and the `ddl`, with what matters for the
        change: the whole table `after` a creation; a removed table's `row_count`; a
        column's `before` and `after`, with the table's `row_count`, whether it
        `rewrites_table` and how many values are `unconvertible`; or how many
        `archived_values` a removed column holds.

    Raises:
        StructureError: If the change conflicts with the live schema, or PostgreSQL
            could never make it.
    """
    before = load_schema(work.connection, work.tables)
    # The archive table's real name is chosen when the change is applied.
    planned = plan_change(before, operation, archive_name="removed_values")
    old, new = before.get(operation.table), planned.after.get(planned.table)
    shown = new or old
    assert shown is not None  # noqa: S101 - a change always has a side
    preview: dict[str, Any] = {
        "table": operation.table,
        "table_title": shown.title,
        "change": planned.change,
        "ddl": ";\n".join(s.as_string() for s in planned.statements),
    }
    match planned.change:
        case "create_table":
            preview["after"] = render_table(shown)
        case "remove_table":
            preview["row_count"] = _count(work, operation.table)
        case "change_column":
            assert old is not None  # noqa: S101 - planning checked that the table exists
            preview |= _column_change(work, old, shown, planned)
        case "remove_column":
            assert old is not None  # noqa: S101 - planning checked that the table exists
            column = _column(old, str(planned.column))
            preview |= {
                "column": column.name,
                "column_title": column.title,
                "row_count": _count(work, old.name),
                "archived_values": _count(work, old.name, column.name),
            }
    return preview


def _column_change(
    work: Work, old: TableSchema, new: TableSchema, planned: PlannedChange
) -> dict[str, Any]:
    after = _column(new, str(planned.column))
    before = next(c for c in old.columns if c.id == after.id)
    rows = _count(work, old.name)
    if before.nullable and not after.nullable:
        missing = rows - _count(work, old.name, before.name)
        if missing:
            raise StructureError(
                f"{missing} rows have no value in {before.name}, so it can't become required."
            )
    retyped = before.sql_type != after.sql_type
    return {
        "column": before.name,
        "column_title": before.title,
        "before": render_table(old)["items"]["properties"][before.name],
        "after": render_table(new)["items"]["properties"][after.name],
        "row_count": rows,
        "rewrites_table": retyped,
        "unconvertible": _unconvertible(work, old.name, before, after) if retyped else 0,
    }


def _column(table: TableSchema, name: str) -> ColumnSchema:
    column = table.column(name)
    assert column is not None  # noqa: S101 - planning checked that the column exists
    return column


def _count(work: Work, table: str, column: str | None = None) -> int:
    """Count a table's rows, or the values one of its columns holds."""
    counted = sql.Identifier(column) if column is not None else sql.SQL("*")
    return _scalar(
        work,
        sql.SQL("SELECT count({}) FROM {}").format(counted, sql.Identifier(DATA, table)),
    )


def _unconvertible(work: Work, table: str, before: ColumnSchema, after: ColumnSchema) -> int:
    """Count the stored values that the column's new type can't hold.

    Text is checked value by value. Between other types PostgreSQL either converts
    everything or can't say how many values fail, so a failure refuses the change.
    """
    column, new_type = sql.Identifier(before.name), sql.SQL(after.sql_type)
    if sql_type_family(before.sql_type) in _TEXT_FAMILIES:
        return _scalar(
            work,
            sql.SQL(
                "SELECT count(*) FROM {} WHERE {} IS NOT NULL AND NOT pg_input_is_valid({}, {})"
            ).format(sql.Identifier(DATA, table), column, column, sql.Literal(after.sql_type)),
        )
    try:
        with work.connection.begin_nested():
            _scalar(
                work,
                sql.SQL("SELECT count({}::{}) FROM {}").format(
                    column, new_type, sql.Identifier(DATA, table)
                ),
            )
    except psycopg.Error as e:
        raise StructureError(
            f"{before.name} can't become {after.sql_type}: {e.diag.message_primary}."
        ) from e
    return 0


def _scalar(work: Work, query: sql.Composed) -> int:
    driver: Any = work.connection.connection.driver_connection
    with driver.cursor() as cursor:
        row = cursor.execute(query).fetchone()
    return int(row[0])


# --- Rows ----------------------------------------------------------------------------------


def render_rows_preview(work: Work, preview: RowsPreview) -> dict[str, Any]:
    """Return a row preview as JSON, without its frozen rows, which are stored apart."""
    return {
        "table": preview.table,
        "table_id": str(preview.table_id),
        "table_title": load_schema(work.connection, work.tables)[preview.table].title,
        "change": f"{preview.kind}_rows",
        "filters": preview.filters,
        "values": preview.values,
        "revision": preview.revision,
        "count": preview.count,
        "sample": preview.sample,
    }


def frozen_preview(work: Work, operation_id: UUID) -> RowsPreview:
    """Return the preview an admin approved, with the rows it froze."""
    operations = work.tables.operations
    row = work.connection.execute(
        select(operations.c.kind, operations.c.preview, operations.c.target_rows).where(
            operations.c.id == operation_id
        )
    ).one()
    preview = row.preview
    return RowsPreview(
        kind="update" if row.kind == "update_rows" else "delete",
        table=preview["table"],
        table_id=UUID(preview["table_id"]),
        filters=preview["filters"],
        values=preview["values"],
        revision=preview["revision"],
        section=preview["section"]["index"],
        count=preview["count"],
        target_rows=row.target_rows,
        sample=preview["sample"],
    )
