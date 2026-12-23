"""Undoing a run: every change it can, newest first, in one transaction (§5.10).

Undoing in exactly the reverse order means that each step finds the tables as they
were right after the change it undoes. Every constraint that held then holds again.
"""

from collections.abc import Iterable
from datetime import datetime
from itertools import groupby
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import Table, select, update

from crud.ddl import DATA
from crud.locks import LOCK_CONFLICTS
from crud.rollback_plan import RollbackPlan, RowChange, StructureChange
from crud.schema_description import SYSTEM_COLUMNS, find_drift, restore_description
from runtime import Work


class RollbackError(Exception):
    """A rollback can't be done. The message, in plain words, is shown to admins."""


def apply_rollback(work: Work, plan: RollbackPlan, rollback_id: UUID) -> None:
    """Undo what a plan says can be undone, and mark it in the journal.

    The caller holds the data store lock and made the plan in the same transaction,
    so nothing can have changed in between. If anything fails, the transaction must be
    rolled back as a whole.

    Args:
        work: The unit of work to change the data store in.
        plan: The plan.
        rollback_id: The rollback to mark the journal entries with.

    Raises:
        LockNotAvailable: If another query holds a table for longer than `lock_timeout`.
        DeadlockDetected: If it and another transaction waited for each other.
        RollbackError: If PostgreSQL refuses a step, or the tables don't match their
            description afterwards.
    """
    undo = _Undo(work, plan)
    changes: list[StructureChange | RowChange] = [
        *plan.structure,
        *(row for row in plan.rows if row.id not in plan.unneeded),
    ]
    changes.sort(key=lambda change: change.at, reverse=True)
    try:
        for at, together in groupby(changes, key=lambda c: c.at):
            undo.delete_inserted(after=at)
            undo.revert(list(together))
        undo.delete_inserted(after=None)
    except LOCK_CONFLICTS:
        raise  # the caller may try again
    except psycopg.Error as e:
        raise RollbackError(
            f"PostgreSQL refused a step, so nothing was changed: {e.diag.message_primary or e}"
        ) from e
    _mark(work, work.tables.schema_changes, plan.structure, rollback_id)
    _mark(work, work.tables.row_changes, plan.rows, rollback_id)
    if drift := find_drift(work.connection, work.tables):
        raise RollbackError(
            f"The tables wouldn't match their description afterwards, so nothing was "
            f"changed. {' '.join(drift)}"
        )


def _mark(
    work: Work, journal: Table, changes: Iterable[StructureChange | RowChange], rollback_id: UUID
) -> None:
    work.connection.execute(
        update(journal)
        .where(journal.c.id.in_([c.id for c in changes]))
        .values(reverted_by=rollback_id)
    )


class _Undo:
    """The steps of one rollback, and the run's inserted rows still to be deleted."""

    def __init__(self, work: Work, plan: RollbackPlan) -> None:
        self.work, self.plan = work, plan
        driver: Any = work.connection.connection.driver_connection
        self.cursor: psycopg.Cursor[Any] = driver.cursor()
        self.batches: set[tuple[datetime, UUID]] = set()
        """When the run inserted rows, and in which table."""
        tables = work.tables.data_tables
        for table_id in work.connection.scalars(
            select(tables.c.id).where(tables.c.removed_at.is_(None))
        ).all():
            self._find_batches(table_id)

    def _place(self, table_id: UUID) -> sql.Identifier:
        """Return the table by the name it has at this point of the rollback."""
        tables = self.work.tables.data_tables
        name = self.work.connection.scalar(select(tables.c.name).where(tables.c.id == table_id))
        return sql.Identifier(DATA, str(name))

    def _find_batches(self, table_id: UUID) -> None:
        query = sql.SQL('SELECT DISTINCT "_inserted_at" FROM {} WHERE "_run_id" = %s')
        self.cursor.execute(query.format(self._place(table_id)), [self.plan.run_id])
        self.batches |= {(row[0], table_id) for row in self.cursor.fetchall()}

    def delete_inserted(self, *, after: datetime | None) -> None:
        """Delete what the run inserted after a moment, newest first, except what stays."""
        due = {b for b in self.batches if after is None or b[0] > after}
        self.batches -= due
        for at, table_id in sorted(due, reverse=True):
            self.cursor.execute(
                sql.SQL(
                    'DELETE FROM {} WHERE "_run_id" = %s AND "_inserted_at" = %s '
                    'AND "_row_id" <> ALL(%s)'
                ).format(self._place(table_id)),
                [self.plan.run_id, at, self.plan.kept_rows.get(table_id, [])],
            )

    def revert(self, changes: list[StructureChange | RowChange]) -> None:
        """Undo what was done in one transaction: a structure change, or rows of a table."""
        rows = []
        for change in changes:
            if isinstance(change, RowChange):
                rows.append(change)
            else:
                self._revert_structure(change)
        if rows:
            self._revert_rows(rows)

    def _revert_structure(self, change: StructureChange) -> None:
        if change.inverse_ddl:
            self.cursor.execute(change.inverse_ddl.encode())
        restore_description(
            self.work, change.change, change.table_id, change.column_id, change.inverse_patch
        )
        if change.change == "remove_table":
            self._find_batches(change.table_id)

    def _revert_rows(self, changes: list[RowChange]) -> None:
        """Put rows of one table back from their before-images, in one statement."""
        first = changes[0]
        place = self._place(first.table_id)
        images = self._images(changes)
        columns = [sql.Identifier(name) for name in images[0] if name != "_row_id"]
        if first.kind == "update" and not columns:
            return  # only values of columns that are gone
        if first.kind == "update":
            self.cursor.execute(
                sql.SQL(
                    "UPDATE {} AS t SET {} FROM jsonb_populate_recordset(NULL::{}, %s) AS b "
                    'WHERE t."_row_id" = b."_row_id"'
                ).format(
                    place,
                    sql.SQL(", ").join(sql.SQL("{0} = b.{0}").format(c) for c in columns),
                    place,
                ),
                [Jsonb(images)],
            )
            return
        listed = sql.SQL(", ").join([sql.Identifier("_row_id"), *columns])
        self.cursor.execute(
            sql.SQL(
                "INSERT INTO {} ({}) OVERRIDING SYSTEM VALUE "
                "SELECT {} FROM jsonb_populate_recordset(NULL::{}, %s)"
            ).format(place, listed, listed, place),
            [Jsonb(images)],
        )
        own = str(self.plan.run_id)
        self.batches |= {
            (datetime.fromisoformat(c.before["_inserted_at"]), first.table_id)
            for c in changes
            if c.before["_run_id"] == own
        }

    def _images(self, changes: list[RowChange]) -> list[dict[str, Any]]:
        """Return the before-images by the names the columns have at this point.

        A column that is no longer there is left out. Its values can only have been
        empty, or the plan would have kept it. A reference to a row that is gone is
        emptied, or left as it is if the column can't be empty.
        """
        columns = self.work.tables.data_columns
        names, nullable = {}, set()
        for row in self.work.connection.execute(
            select(columns.c.id, columns.c.name, columns.c.nullable).where(
                columns.c.table_id == changes[0].table_id, columns.c.removed_at.is_(None)
            )
        ):
            names[row.id] = row.name
            if row.nullable:
                nullable.add(row.id)

        def _values(change: RowChange) -> dict[str, Any]:
            orphaned = self.plan.orphaned.get(change.id, set())
            return {
                names[id]: None if id in orphaned else value
                for id, value in change.images[0].items()
                if id in names and (id not in orphaned or id in nullable)
            }

        return [
            {name: value for name, value in change.before.items() if name in SYSTEM_COLUMNS}
            | _values(change)
            | {"_row_id": change.row_id}
            for change in changes
        ]
