"""Applying structure changes: DDL, schema description and journal in one transaction (§5.6).

Each change takes the data store lock exclusively, reads the live schema
description, plans its DDL, runs it with a short lock timeout, writes the schema
description and journals the change. A table lock held elsewhere for longer than
the timeout makes the whole transaction retry with backoff, so a structure change
never queues readers behind it for long.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID, uuid4

import jsonpatch
import psycopg
from psycopg import sql
from sqlalchemy.exc import DBAPIError

from crud.ddl import PlannedChange, StructureError, plan_change
from crud.journal import SchemaChangeEntry, record_schema_change
from crud.locks import lock_structure, retry_when_busy
from crud.schema_description import load_schema, render_json_schema, render_table, save_table
from runtime import Runtime, Work, unit_of_work
from schema.operations import AddColumn, Operation

ARCHIVED_NAME_CHARS = 50  # of a table's name, so that a unique ending fits in 63


@dataclass(frozen=True)
class StructureResult:
    """An applied structure change."""

    change: str
    table: str
    table_id: UUID
    column_id: UUID | None
    archive_ref: str | None
    schema_change_id: int
    description: dict[str, Any]
    """The changed table as JSON Schema, or `{"name": ..., "removed": true}`."""


def change_structure(
    runtime: Runtime,
    run_id: UUID,
    operation: Operation,
    *,
    claim: Callable[[Work], UUID] | None = None,
    on_applied: Callable[[Work, StructureResult], None] | None = None,
) -> StructureResult:
    """Apply a structure operation, retrying if a table lock is held elsewhere.

    Args:
        runtime: The worker's runtime.
        run_id: The run making the change; it's journaled and stamped on new tables.
        operation: The validated operation.
        claim: Called inside the transaction once the data store is locked, to record
            or claim the `operations` row the change belongs to; it returns the row's
            id. If it raises, nothing is changed.
        on_applied: Called inside the same transaction once the change is applied,
            for work that must commit or fail with it.

    Returns:
        What was changed, and the table's description afterwards.

    Raises:
        StructureError: If the change conflicts with the live schema, PostgreSQL
            refuses it, or the tables stay locked past every retry.
    """

    def _change() -> StructureResult:
        with unit_of_work(runtime) as work:
            lock_structure(work, timeout=True)
            operation_id = claim(work) if claim is not None else None
            result = _apply(work, run_id, operation, operation_id)
            if on_applied is not None:
                on_applied(work, result)
        return result

    busy = "The data store is busy: another query held the table too long. "
    try:
        return retry_when_busy(_change, busy=StructureError(f"{busy}Try the change again shortly."))
    except (DBAPIError, psycopg.Error) as e:
        raise _refused(e.orig if isinstance(e, DBAPIError) else e) from e


def _refused(original: BaseException | None) -> StructureError:
    detail = (
        original.diag.message_primary
        if isinstance(original, psycopg.Error) and original.diag.message_primary
        else str(original)
    )
    return StructureError(f"PostgreSQL refused the change: {detail}")


def _apply(
    work: Work, run_id: UUID, operation: Operation, operation_id: UUID | None
) -> StructureResult:
    connection = work.connection
    before = load_schema(connection, work.tables)
    archive_name = f"{operation.table[:ARCHIVED_NAME_CHARS]}_{uuid4().hex[:12]}"
    planned = plan_change(before, operation, archive_name=archive_name)
    cursor = cast("psycopg.Connection[Any]", connection.connection.driver_connection).cursor()
    if isinstance(operation, AddColumn):
        _check_column_can_be_added(cursor, operation, planned)
    for statement in planned.statements:
        cursor.execute(statement)

    before_table = before.get(operation.table)
    after_table = planned.after.get(planned.table)
    table_id, column_ids = save_table(work, run_id, before_table, after_table)
    column_id = None
    if planned.column is not None:
        column_id = column_ids.get(planned.column)
        if column_id is None and before_table is not None:
            removed = before_table.column(planned.column)
            column_id = removed.id if removed else None
    before_doc, after_doc = render_json_schema(before), render_json_schema(planned.after)
    change_id = record_schema_change(
        work,
        SchemaChangeEntry(
            run_id=run_id,
            operation_id=operation_id,
            table_id=table_id,
            column_id=column_id,
            change=planned.change,
            patch=jsonpatch.make_patch(before_doc, after_doc).patch,
            inverse_patch=jsonpatch.make_patch(after_doc, before_doc).patch,
            ddl=";\n".join(s.as_string() for s in planned.statements),
            inverse_ddl=";\n".join(s.as_string() for s in planned.inverse),
            archive_ref=planned.archive_ref,
        ),
    )
    return StructureResult(
        change=planned.change,
        table=planned.table,
        table_id=table_id,
        column_id=column_id,
        archive_ref=planned.archive_ref,
        schema_change_id=change_id,
        description=(
            render_table(after_table)
            if after_table is not None
            else {"name": planned.table, "removed": True}
        ),
    )


def _check_column_can_be_added(
    cursor: "psycopg.Cursor[Any]", operation: AddColumn, planned: PlannedChange
) -> None:
    """Refuse a required or key column on a table that already has rows."""
    if operation.value.nullable and not operation.value.primary_key:
        return
    cursor.execute(
        sql.SQL("SELECT EXISTS (SELECT 1 FROM {})").format(sql.Identifier("data", planned.table))
    )
    row = cursor.fetchone()
    if row is not None and row[0]:
        raise StructureError(
            f"The table {planned.table} has rows, so a new column must allow nulls "
            "(x-nullable true) and can't be part of the primary key."
        )
