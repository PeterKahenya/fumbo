"""Working out what a rollback can undo, and which later runs stand in the way (§5.10).

A run's traces are its inserted rows, its journaled row changes and its journaled
structure changes. Each is free to be undone unless something that stays depends on
it. What stays starts with what later runs did, and spreads: a change of the run
itself that has to stay keeps whatever it depends on.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import BigInteger, func, or_, select

from crud.ddl import ARCHIVE, DATA
from runtime import Work

_ALTER_TABLE_RE = re.compile(r'ALTER TABLE "data"\."(\w+)"')
_RENAME_TABLE_RE = re.compile(r'ALTER TABLE "data"\."(\w+)" RENAME TO "(\w+)"')
_RENAME_COLUMN_RE = re.compile(r'RENAME COLUMN "(\w+)" TO "(\w+)"')
_MADE_NAME_RE = re.compile(r'DROP (?:TABLE "data"\.|COLUMN )"(\w+)"')
_REFERENCES_RE = re.compile(r'REFERENCES "data"\."(\w+)"')
# Undoing these reads or checks every stored value of the column.
_CHECKS_VALUES_RE = re.compile(r" TYPE |SET NOT NULL|ADD CONSTRAINT")

_CHANGED_AFTERWARDS = "It changed the same table or column afterwards."
_NEEDS_STRUCTURE = "It stored rows or values that need this."
_CHANGED_ROWS = "It changed or deleted these rows afterwards."
_REFERS = "Its rows refer to these."
_TAKEN = "It stored something else in their place."
_PARENT_GONE = "It deleted the rows that these refer to."


@dataclass(frozen=True, eq=False)
class StructureChange:
    """A journaled structure change that no rollback has reverted."""

    id: int
    run_id: UUID
    table_id: UUID
    column_id: UUID | None
    change: str
    inverse_patch: list[dict[str, Any]]
    inverse_ddl: str
    archive_ref: str | None
    at: datetime

    @property
    def renames_table(self) -> bool:
        """Whether it gave the table another name."""
        return self.change == "change_table" and "RENAME TO" in self.inverse_ddl

    @property
    def renames_column(self) -> bool:
        """Whether it gave the column another name."""
        return self.change == "change_column" and "RENAME COLUMN" in self.inverse_ddl

    @property
    def old_name(self) -> str:
        """The name that undoing a rename gives back."""
        pattern = _RENAME_TABLE_RE if self.renames_table else _RENAME_COLUMN_RE
        found = pattern.search(self.inverse_ddl)
        assert found is not None  # noqa: S101 - callers check that it's a rename
        return found[2]

    @property
    def new_name(self) -> str | None:
        """The name it gave a table or column, by creating or renaming it."""
        if self.renames_table or self.renames_column:
            pattern = _RENAME_TABLE_RE if self.renames_table else _RENAME_COLUMN_RE
        elif self.change in ("create_table", "add_column"):
            pattern = _MADE_NAME_RE
        else:
            return None
        found = pattern.search(self.inverse_ddl)
        return found[1] if found else None

    def undoing_names(self, renamed: "StructureChange", column: str) -> bool:
        """Tell whether undoing it names a column of the table that `renamed` is about."""
        table = _ALTER_TABLE_RE.search(renamed.inverse_ddl)
        return (
            table is not None
            and f'"data"."{table[1]}"' in self.inverse_ddl
            and f'"{column}"' in self.inverse_ddl
        )

    @property
    def touches_key(self) -> bool:
        """Whether undoing it rebuilds the table's primary key."""
        return "PRIMARY KEY" in self.inverse_ddl

    @property
    def only_words(self) -> bool:
        """Whether it changed titles and descriptions only."""
        return "ALTER TABLE" not in self.inverse_ddl and "DROP TABLE" not in self.inverse_ddl


@dataclass(frozen=True, eq=False)
class RowChange:
    """A journaled update or delete of one row that no rollback has reverted."""

    id: int
    run_id: UUID
    table_id: UUID
    row_id: int
    kind: str
    before: dict[str, Any]
    at: datetime
    images: tuple[dict[UUID, Any], dict[UUID, Any]]
    """The row before and after by column id, since names may have changed since."""

    @property
    def inserted_by(self) -> UUID | None:
        """The run that inserted the row, which only a delete's image tells."""
        return UUID(self.before["_run_id"]) if self.kind == "delete" else None

    def touches(self, column_id: UUID | None) -> bool:
        """Tell whether the change's images hold the column."""
        return column_id in self.images[0]

    def holds(self, column_id: UUID | None) -> bool:
        """Tell whether the row had a value in the column before or after the change."""
        return any(
            id == column_id and value is not None
            for image in self.images
            for id, value in image.items()
        )


@dataclass(frozen=True)
class _Column:
    """A column that is in its table now, whether the table is live or archived."""

    id: UUID
    name: str
    table_id: UUID
    is_key: bool
    nullable: bool
    references: UUID | None


type _Row = tuple[UUID, int]  # table id, row id
type _Item = StructureChange | RowChange | _Row
type _Blockers = dict[UUID, str]  # run id → why it stands in the way


@dataclass
class RollbackPlan:
    """What rolling back a run would undo, and what would stay."""

    run_id: UUID
    structure: list[StructureChange]
    """The structure changes to undo."""
    rows: list[RowChange]
    """The updates and deletes to undo."""
    unneeded: set[int]
    """The ids of those that need no work, as the run inserted and deleted the row itself."""
    orphaned: dict[int, set[UUID]]
    """Columns of the before-image, by change id, that refer to a row that is gone for good.
    The rollback deletes these rows too, so the values needn't come back."""
    kept_rows: dict[UUID, list[int]]
    """The run's inserted rows that stay, by table."""
    reverts: list[dict[str, Any]]
    blocked: list[dict[str, Any]]
    warnings: list[dict[str, Any]]

    def to_json(self) -> dict[str, Any]:
        """Return the plan as admins see it, the same whenever nothing changed."""
        return {
            "complete": not self.blocked,
            "reverts": self.reverts,
            "blocked": self.blocked,
            "warnings": self.warnings,
        }


def plan_rollback(work: Work, run_id: UUID) -> RollbackPlan:
    """Plan the rollback of a run from the journal and the live tables.

    Args:
        work: The unit of work to read in. Nothing is changed.
        run_id: The run to roll back.

    Returns:
        The plan. It lists each change that must stay with the run blocking it, and
        the later runs that skipped rows of this one as already stored.
    """
    planner = _Planner(work, run_id)
    while planner.spread():
        pass
    return planner.plan()


class _Planner:
    """Finds what blocks each of a run's changes, going round until nothing new turns up."""

    def __init__(self, work: Work, run_id: UUID) -> None:
        self.work, self.run_id = work, run_id
        self.blocked: dict[_Item, _Blockers] = defaultdict(dict)
        self._column_history: dict[tuple[UUID, int], dict[str, UUID]] = {}
        structure = self._load_structure()
        self.own = [s for s in structure if s.run_id == run_id]
        self.others = [s for s in structure if s.run_id != run_id]
        self.places = self._load_places(structure)
        self.names: dict[UUID, str] = {}
        """The last name of every column there ever was."""
        self.column_tables: dict[UUID, UUID] = {}
        self.refers_to: dict[UUID, UUID] = {}
        """The key that a column refers to, or referred to when it was removed."""
        self.columns = self._load_columns()
        self.inserted = self._load_inserted()
        rows = self._load_rows({s.table_id for s in self.own} | self.inserted.keys())
        self.own_rows = [r for r in rows if r.run_id == run_id]
        self.other_rows = [r for r in rows if r.run_id != run_id]
        self.by_row: dict[_Row, list[RowChange]] = defaultdict(list)
        for change in rows:
            self.by_row[change.table_id, change.row_id].append(change)
        self.inserters = self._load_inserters()
        self.references = self._load_references()
        self.missing_parents = self._load_missing_parents()
        self.retaken = self._load_retaken_keys()
        self.own_keys = self._load_own_keys()
        self.stores = {s: self._load_stores(s) for s in self.own if s.table_id in self.places}

    # --- Reading ---------------------------------------------------------------------------

    def _query(self, query: sql.Composed, *params: Any) -> list[tuple[Any, ...]]:
        driver: Any = self.work.connection.connection.driver_connection
        with driver.cursor() as cursor:
            rows: list[tuple[Any, ...]] = cursor.execute(query, params).fetchall()
        return rows

    def _load_structure(self) -> list[StructureChange]:
        changes = self.work.tables.schema_changes
        return [
            StructureChange(
                id=row.id,
                run_id=row.run_id,
                table_id=row.table_id,
                column_id=row.column_id,
                change=row.change,
                inverse_patch=row.inverse_patch,
                inverse_ddl=row.inverse_ddl,
                archive_ref=row.archive_ref,
                at=row.applied_at,
            )
            for row in self.work.connection.execute(
                select(changes).where(changes.c.reverted_by.is_(None)).order_by(changes.c.id)
            )
        ]

    def _load_places(self, structure: Iterable[StructureChange]) -> dict[UUID, sql.Identifier]:
        """Find where every table's rows are now: in the live table or in its archive."""
        tables = self.work.tables.data_tables
        places = {
            row.id: sql.Identifier(DATA, row.name)
            for row in self.work.connection.execute(
                select(tables.c.id, tables.c.name).where(tables.c.removed_at.is_(None))
            )
        }
        for change in structure:
            if change.change == "remove_table":
                places[change.table_id] = _archive(change)
        return places

    def _load_columns(self) -> dict[UUID, _Column]:
        """Load every column there ever was, and return those that are in a table now."""
        tables, columns = self.work.tables.data_tables, self.work.tables.data_columns
        present = {}
        for row in self.work.connection.execute(
            select(columns, tables.c.removed_at.label("table_removed_at")).join(
                tables, tables.c.id == columns.c.table_id
            )
        ):
            self.names[row.id] = row.name
            self.column_tables[row.id] = row.table_id
            if row.references_column_id is not None:
                self.refers_to[row.id] = row.references_column_id
            # A removed table's last columns were removed at the same moment as the table.
            if row.table_id in self.places and row.removed_at == row.table_removed_at:
                present[row.id] = _Column(
                    id=row.id,
                    name=row.name,
                    table_id=row.table_id,
                    is_key=row.is_primary_key,
                    nullable=row.nullable,
                    references=row.references_column_id,
                )
        return present

    def _load_rows(self, table_ids: Iterable[UUID]) -> list[RowChange]:
        """Load the row changes in the given tables, and in any other the run left traces in.

        Those are the tables whose rows it changed, the ones that refer to these or
        that these refer to, and the ones where a later run deleted a row that it inserted.
        """
        changes = self.work.tables.row_changes
        changed = set(
            self.work.connection.scalars(
                select(changes.c.table_id)
                .distinct()
                .where(
                    or_(
                        changes.c.run_id == self.run_id,
                        changes.c.before["_run_id"].astext == str(self.run_id),
                    )
                )
            )
        )
        involved = changed | set(table_ids)
        related = set()
        for column_id, key_id in self.refers_to.items():
            if key_id in self.columns:
                key_table = self.columns[key_id].table_id
                related.add(key_table)
                if key_table in involved:
                    related.add(self.column_tables[column_id])
        found = []
        for row in self.work.connection.execute(
            select(changes)
            .where(
                changes.c.reverted_by.is_(None),
                changes.c.table_id.in_(involved | related),
            )
            .order_by(changes.c.id)
        ):
            ids = self._columns_at(row.table_id, row.changed_at)
            before, after = (
                {ids[name]: value for name, value in (image or {}).items() if name in ids}
                for image in (row.before, row.after)
            )
            found.append(
                RowChange(
                    id=row.id,
                    run_id=row.run_id,
                    table_id=row.table_id,
                    row_id=row.row_id,
                    kind=row.kind,
                    before=row.before,
                    at=row.changed_at,
                    images=(before, after),
                )
            )
        return found

    def _columns_at(self, table_id: UUID, at: datetime) -> dict[str, UUID]:
        """Return a table's columns by the name each had at a moment."""
        later = [s for s in (*self.own, *self.others) if s.table_id == table_id and s.at > at]
        key = (table_id, len(later))
        if key not in self._column_history:
            ids = {c.name: c.id for c in self.columns.values() if c.table_id == table_id}
            for change in sorted(later, key=lambda s: s.id, reverse=True):
                if change.column_id is None:
                    continue
                if change.change == "add_column":
                    ids = {name: id for name, id in ids.items() if id != change.column_id}
                elif change.change == "remove_column":
                    ids[self.names[change.column_id]] = change.column_id
                elif change.renames_column:
                    ids = {name: id for name, id in ids.items() if id != change.column_id}
                    ids[change.old_name] = change.column_id
            self._column_history[key] = ids
        return self._column_history[key]

    def _load_inserted(self) -> dict[UUID, dict[int, datetime]]:
        """Find the run's rows and when it inserted them, in every table there is."""
        inserted = {}
        for table_id, place in self.places.items():
            rows = self._query(
                sql.SQL('SELECT "_row_id", "_inserted_at" FROM {} WHERE "_run_id" = %s').format(
                    place
                ),
                self.run_id,
            )
            if rows:
                inserted[table_id] = {row[0]: row[1] for row in rows}
        return inserted

    def _foreign_keys(self) -> list[tuple[_Column, _Column]]:
        """List the references between tables: a column, and the key it refers to."""
        return [
            (column, self.columns[column.references])
            for column in self.columns.values()
            if column.references in self.columns
        ]

    def _load_references(self) -> list[tuple[_Row, UUID, UUID, _Row]]:
        """List the rows that refer to a row the run inserted, also in a removed column.

        Returns:
            Each referring row, the run that inserted it, the column and the row it
            refers to.
        """
        found = []
        for column, key in self._foreign_keys():
            if key.table_id not in self.inserted:
                continue
            rows = self._query(
                sql.SQL(
                    'SELECT u."_row_id", u."_run_id", t."_row_id" FROM {} u JOIN {} t '
                    'ON u.{} = t.{} WHERE t."_run_id" = %s'
                ).format(
                    self.places[column.table_id],
                    self.places[key.table_id],
                    sql.Identifier(column.name),
                    sql.Identifier(key.name),
                ),
                self.run_id,
            )
            found += [
                ((column.table_id, u), run, column.id, (key.table_id, t)) for u, run, t in rows
            ]
        for change, column_id, key in self._archived_references():
            if key.table_id not in self.inserted:
                continue
            rows = self._query(
                sql.SQL(
                    'SELECT a."_row_id", u."_run_id", t."_row_id" FROM {} a JOIN {} t '
                    'ON a.{} = t.{} LEFT JOIN {} u ON u."_row_id" = a."_row_id" '
                    'WHERE t."_run_id" = %s'
                ).format(
                    _archive(change),
                    self.places[key.table_id],
                    sql.Identifier(self.names[column_id]),
                    sql.Identifier(key.name),
                    self.places[change.table_id],
                ),
                self.run_id,
            )
            for row_id, run, target in rows:
                row = (change.table_id, row_id)
                # A row deleted since may come back, and its archived value with it.
                inserter = run or self.inserters.get(row)
                if inserter is not None:
                    found.append((row, inserter, column_id, (key.table_id, target)))
        return found

    def _archived_references(self) -> list[tuple[StructureChange, UUID, _Column]]:
        """List the removed columns that referred to a key, with the change that removed them."""
        return [
            (change, change.column_id, self.columns[self.refers_to[change.column_id]])
            for change in (*self.own, *self.others)
            if change.change == "remove_column"
            and change.column_id is not None
            and change.table_id in self.places
            and self.refers_to.get(change.column_id) in self.columns
        ]

    def _load_missing_parents(
        self,
    ) -> list[tuple[RowChange | StructureChange, _Column, str]]:
        """List what the run took away that refers to a row that is no longer there."""
        found: list[tuple[RowChange | StructureChange, _Column, str]] = []
        for column, key in self._foreign_keys():
            images = [
                (r, str(r.images[0][column.id]))
                for r in self.own_rows
                if r.images[0].get(column.id) is not None
            ]
            if not images:
                continue
            present = {
                row[0]
                for row in self._query(
                    sql.SQL("SELECT {0}::text FROM {1} WHERE {0}::text = ANY(%s)").format(
                        sql.Identifier(key.name), self.places[key.table_id]
                    ),
                    [value for _, value in images],
                )
            }
            found += [(r, key, value) for r, value in images if value not in present]
        for change, column_id, key in self._archived_references():
            if change.run_id != self.run_id:
                continue
            rows = self._query(
                sql.SQL(
                    'SELECT DISTINCT a.{0}::text FROM {1} a LEFT JOIN {2} u USING ("_row_id") '
                    'WHERE (u."_row_id" IS NOT NULL OR a."_row_id" = ANY(%s)) '
                    "AND a.{0} IS NOT NULL AND NOT EXISTS "
                    "(SELECT FROM {3} t WHERE t.{4} = a.{0})"
                ).format(
                    sql.Identifier(self.names[column_id]),
                    _archive(change),
                    self.places[change.table_id],
                    self.places[key.table_id],
                    sql.Identifier(key.name),
                ),
                [
                    r.row_id
                    for r in self.own_rows
                    if r.kind == "delete" and r.table_id == change.table_id
                ],
            )
            found += [(change, key, row[0]) for row in rows]
        return found

    def _load_own_keys(self) -> dict[tuple[UUID, str], list[_Row]]:
        """Find the rows the run inserted by the key values that others can refer to."""
        found: dict[tuple[UUID, str], list[_Row]] = defaultdict(list)
        for key_id in {k for k in self.refers_to.values() if k in self.columns}:
            key = self.columns[key_id]
            if key.table_id in self.inserted:
                rows = self._query(
                    sql.SQL('SELECT {}::text, "_row_id" FROM {} WHERE "_run_id" = %s').format(
                        sql.Identifier(key.name), self.places[key.table_id]
                    ),
                    self.run_id,
                )
                for value, row_id in rows:
                    found[key_id, value].append((key.table_id, row_id))
            for change in (*self.own_rows, *self.other_rows):
                if change.inserted_by == self.run_id and key_id in change.images[0]:
                    value = str(change.images[0][key_id])
                    found[key_id, value].append((change.table_id, change.row_id))
        return found

    def _load_inserters(self) -> dict[_Row, UUID]:
        """Find the run that inserted each changed row, whether or not the row is still there."""
        inserters: dict[_Row, UUID] = {}
        there: dict[UUID, list[int]] = defaultdict(list)
        for (table_id, row_id), changes in self.by_row.items():
            inserter = changes[-1].inserted_by
            if inserter is not None:
                inserters[table_id, row_id] = inserter
            else:
                there[table_id].append(row_id)
        query = sql.SQL('SELECT "_row_id", "_run_id" FROM {} WHERE "_row_id" = ANY(%s)')
        for table_id, row_ids in there.items():
            rows = self._query(query.format(self.places[table_id]), row_ids)
            inserters |= {(table_id, row[0]): row[1] for row in rows}
        return inserters

    def _load_retaken_keys(self) -> list[tuple[RowChange, _Row, UUID]]:
        """List the rows the run deleted whose key another row has now, or had since."""
        found = []
        deleted: dict[UUID, dict[int, RowChange]] = defaultdict(dict)
        for change in self.own_rows:
            if change.kind == "delete" and change.table_id in self.places:
                deleted[change.table_id][change.row_id] = change
        for table_id, changes in deleted.items():
            keys = [c for c in self.columns.values() if c.table_id == table_id and c.is_key]
            same_key = sql.SQL(" AND ").join(
                sql.SQL("t.{0} = p.{0}").format(sql.Identifier(k.name)) for k in keys
            )
            images = [
                {"_row_id": c.row_id} | {k.name: c.images[0].get(k.id) for k in keys}
                for c in changes.values()
            ]
            rows = self._query(
                sql.SQL(
                    'SELECT p."_row_id", t."_row_id", t."_run_id", t."_inserted_at" FROM {0} t '
                    "JOIN jsonb_populate_recordset(NULL::{0}, %s) p ON {1}"
                ).format(self.places[table_id], same_key),
                Jsonb(images),
            )
            rekeyed = [
                s.at for s in (*self.own, *self.others) if s.table_id == table_id and s.touches_key
            ]
            for old, new, run, inserted_at in rows:
                # Without a key column removed since, rows that were always apart look alike.
                at = changes[old].at
                if inserted_at > at or not any(moment > at for moment in rekeyed):
                    found.append((changes[old], (table_id, new), run))
            same: dict[tuple[str, ...], list[RowChange]] = defaultdict(list)
            for other in (*self.own_rows, *self.other_rows):
                if other.table_id == table_id and other.kind == "delete":
                    same[_values(other, keys)].append(other)
            for change in changes.values():
                found += [
                    (
                        change,
                        (table_id, other.row_id),
                        self.inserters[table_id, other.row_id]
                        if other.run_id == self.run_id
                        else other.run_id,
                    )
                    for other in same[_values(change, keys)]
                    if other.id > change.id
                ]
        return found

    def _load_stores(self, change: StructureChange) -> list[tuple[int, UUID]]:
        """List the rows that hold something only this change made possible, with their run.

        For a created table that is every row; for an added column, the rows with a
        value in it; for a change whose undoing checks the values, every row stored since.
        Rows that the run deleted count too, since its rollback brings them back.
        """
        deleted = [r for r in self.own_rows if r.kind == "delete" and r.table_id == change.table_id]
        condition: sql.Composable = sql.SQL('"_inserted_at" > %s')
        params: tuple[Any, ...] = (change.at,)
        if change.change == "create_table":
            condition, params = sql.SQL("true"), ()
        elif change.change == "add_column":
            deleted = [r for r in deleted if r.holds(change.column_id)]
            column = self.columns.get(change.column_id) if change.column_id else None
            if column is None:
                return []
            condition, params = sql.SQL("{} IS NOT NULL").format(sql.Identifier(column.name)), ()
        elif _CHECKS_VALUES_RE.search(change.inverse_ddl):
            deleted = [
                r for r in deleted if datetime.fromisoformat(r.before["_inserted_at"]) > change.at
            ]
        else:
            return []
        rows = self._query(
            sql.SQL('SELECT "_row_id", "_run_id" FROM {} WHERE {}').format(
                self.places[change.table_id], condition
            ),
            *params,
        )
        return [(row[0], row[1]) for row in rows] + [
            (r.row_id, self.inserters[r.table_id, r.row_id]) for r in deleted
        ]

    # --- Finding what is blocked -----------------------------------------------------------

    def spread(self) -> bool:
        """Go over every rule once; tell whether anything new turned out to be blocked."""
        before = sum(len(b) for b in self.blocked.values())
        self._block_rows()
        self._block_references()
        self._block_structure()
        return sum(len(b) for b in self.blocked.values()) > before

    def _goes_with_its_row(self, change: RowChange) -> bool:
        """Tell whether undoing a change is pointless, as undoing the insert deletes the row.

        That's so when one run did everything that was done to the row, including
        inserting it. Then nothing can stand in the way either, unless the row must stay.
        """
        row = (change.table_id, change.row_id)
        return (
            self.inserters[row] == change.run_id
            and all(c.run_id == change.run_id for c in self.by_row[row])
            and not self._blockers(row)
        )

    def _deleted_in_the_end(self, change: RowChange) -> bool:
        return self.by_row[change.table_id, change.row_id][-1].kind == "delete"

    def _block(self, item: _Item, blockers: Mapping[UUID, str]) -> None:
        if isinstance(item, RowChange) and self._goes_with_its_row(item):
            return
        for run, reason in blockers.items():
            if run != self.run_id:
                self.blocked[item].setdefault(run, reason)

    def _blockers(self, item: _Item) -> _Blockers:
        return self.blocked.get(item, {})

    def _staying_structure(self) -> list[tuple[StructureChange, _Blockers]]:
        """List the structure changes that stay: other runs', and the run's blocked ones."""
        own = [(s, self._blockers(s)) for s in self.own if self._blockers(s)]
        return [(s, {s.run_id: _CHANGED_AFTERWARDS}) for s in self.others] + own

    def _staying_rows(self) -> list[tuple[RowChange, _Blockers]]:
        """List the row changes that stay: other runs', and the run's blocked ones."""
        own = [(r, self._blockers(r)) for r in self.own_rows if self._blockers(r)]
        others = [
            r
            for r in self.other_rows
            if not (self._deleted_in_the_end(r) and self._goes_with_its_row(r))
        ]
        return [(r, {r.run_id: _CHANGED_ROWS}) for r in others] + own

    def _block_rows(self) -> None:
        """Block changes to rows that something later touched, or that can't go back."""
        for later, blockers in self._staying_rows():
            row = (later.table_id, later.row_id)
            for change in self.by_row[row]:
                if change.run_id == self.run_id and change.id < later.id:
                    self._block(change, blockers)
            if self.inserters[row] == self.run_id:
                self._block(row, blockers)
        staying = self._staying_structure()
        for change in self.own_rows:
            for later_change, blockers in staying:
                if later_change.at > change.at and self._outdates(later_change, change):
                    self._block(change, blockers)
        for later_change, blockers in staying:
            if later_change.change == "remove_table" and later_change.table_id in self.inserted:
                for row_id in self.inserted[later_change.table_id]:
                    self._block((later_change.table_id, row_id), blockers)
        for change, row, run in self.retaken:
            stays = self._blockers(row) if run == self.run_id else {run: _TAKEN}
            self._block(change, stays)

    def _outdates(self, structure: StructureChange, change: RowChange) -> bool:
        """Tell whether a row's before-image no longer fits after a structure change."""
        if structure.table_id != change.table_id or structure.only_words:
            return False
        if structure.change == "remove_table":
            return True
        if structure.change == "add_column":
            column = self.columns.get(structure.column_id) if structure.column_id else None
            return change.kind == "delete" and column is not None and not column.nullable
        return change.touches(structure.column_id)

    def _block_references(self) -> None:
        """Block rows that a staying row refers to, and images whose own parent is gone."""
        for row, run, column_id, target in self.references:
            self._block(target, self._why_it_stays(row, run, column_id))
        self._block_rows_in_images()
        restored = self._restored_values()
        gone: dict[tuple[UUID, str], _Blockers] = defaultdict(dict)
        if self.missing_parents:
            keys = {key.id for _, key, _ in self.missing_parents}
            staying = [(r, self._blockers(r)) for r in self.own_rows if self._blockers(r)]
            for deleted, blockers in [(r, {r.run_id: ""}) for r in self.other_rows] + staying:
                if deleted.kind == "delete":
                    for key_id in keys & deleted.images[0].keys():
                        gone[key_id, str(deleted.images[0][key_id])] |= blockers
        for change, key, value in self.missing_parents:
            if (key.id, value) not in restored:
                self._block(change, dict.fromkeys(gone[key.id, value], _PARENT_GONE))

    def _restored_values(self) -> set[tuple[UUID, str]]:
        """List what the rows that the rollback brings back hold, by column."""
        return {
            (column_id, str(value))
            for r in self.own_rows
            if r.kind == "delete" and not self._blockers(r)
            for column_id, value in r.images[0].items()
        }

    def _block_rows_in_images(self) -> None:
        """Block rows that undoing a change, of this run or a later one, would refer to again."""
        for change in (*self.own_rows, *self.other_rows):
            if self._goes_with_its_row(change):
                continue
            for column_id, value in change.images[0].items():
                targets = self.own_keys.get((self.refers_to.get(column_id, column_id), str(value)))
                if column_id not in self.refers_to or not targets:
                    continue
                if change.run_id == self.run_id:
                    blockers = self._blockers(change) | self._why_it_was(change, column_id)
                else:
                    blockers = {change.run_id: _REFERS}
                for target in targets:
                    self._block(target, dict.fromkeys(blockers, _REFERS))

    def _why_it_was(self, change: RowChange, column_id: UUID) -> _Blockers:
        """Say which runs gave a row the value that a change of this run then replaced."""
        row = (change.table_id, change.row_id)
        earlier = [
            c
            for c in self.by_row[row]
            if c.id < change.id and c.kind == "update" and c.touches(column_id)
        ]
        if earlier:
            latest = earlier[-1]
            own = latest.run_id == self.run_id
            return self._blockers(latest) if own else {latest.run_id: _REFERS}
        inserter = self.inserters[row]
        return self._blockers(row) if inserter == self.run_id else {inserter: _REFERS}

    def _why_it_stays(self, row: _Row, inserted_by: UUID, column_id: UUID) -> _Blockers:
        """Say which runs keep a row's value in a column; none if the rollback changes it."""
        if inserted_by == self.run_id:
            return self._blockers(row)
        updates = [
            c for c in self.by_row.get(row, []) if c.kind == "update" and c.touches(column_id)
        ]
        if not updates:
            return {inserted_by: _REFERS}
        latest = updates[-1]
        if latest.run_id == self.run_id:
            return self._blockers(latest)
        return {latest.run_id: _REFERS}

    def _block_structure(self) -> None:
        """Block structure changes that something staying was built on."""
        staying = self._staying_structure()
        rows: dict[UUID, list[tuple[RowChange, _Blockers]]] = defaultdict(list)
        for row_change, blockers in self._staying_rows():
            rows[row_change.table_id].append((row_change, blockers))
        for change in self.own:
            for later, blockers in staying:
                if later.id > change.id and self._builds_on(later, change):
                    self._block(change, blockers)
            for row_id, run in self.stores.get(change, []):
                row = (change.table_id, row_id)
                self._block(change, self._why_it_is_stored(row, run, change))
            for later_row, blockers in rows[change.table_id]:
                if self._needs_structure(later_row, change):
                    self._block(change, dict.fromkeys(blockers, _NEEDS_STRUCTURE))
            self._block_taken_name(change, staying)
            self._block_referred_structure(change)

    def _why_it_is_stored(self, row: _Row, run: UUID, change: StructureChange) -> _Blockers:
        if change.change == "add_column" and change.column_id is not None:
            stays = self._why_it_stays(row, run, change.column_id)
        else:
            stays = self._blockers(row) if run == self.run_id else {run: ""}
        return dict.fromkeys(stays, _NEEDS_STRUCTURE)

    def _builds_on(self, later: StructureChange, change: StructureChange) -> bool:
        """Tell whether undoing `change` would break `later`, or its own undoing."""
        if change.renames_table:
            renamed = _RENAME_TABLE_RE.search(change.inverse_ddl)
            if renamed and f'"data"."{renamed[1]}"' in later.inverse_ddl:
                return True
        if change.renames_column and later.undoing_names(change, str(change.new_name)):
            return True
        if later.renames_column and change.undoing_names(later, later.old_name):
            return True
        if later.change in ("change_table", "remove_table", "change_column", "remove_column"):
            # Undoing this one refers to a table by the name it had then.
            for table in _REFERENCES_RE.findall(change.inverse_ddl):
                if later.table_id != change.table_id and f'"{table}"' in later.inverse_ddl:
                    return True
        if later.table_id != change.table_id:
            return False
        if change.change in ("create_table", "remove_table") or change.renames_table:
            return True
        if later.change == "remove_table" or later.renames_table:
            return True
        if change.change == "change_table":
            return later.change == "change_table"
        same_column = later.column_id == change.column_id
        return same_column or (later.touches_key and change.touches_key)

    def _needs_structure(self, later: RowChange, change: StructureChange) -> bool:
        """Tell whether a row change, or its own undoing, needs a structure change to stay."""
        if later.table_id != change.table_id or later.at < change.at or change.only_words:
            return False
        match change.change:
            case "create_table":
                return True
            case "add_column":
                return later.holds(change.column_id)
            case "change_column":
                return later.touches(change.column_id)
            case "remove_column":
                return later.kind == "delete"
        return False

    def _block_taken_name(
        self, change: StructureChange, staying: list[tuple[StructureChange, _Blockers]]
    ) -> None:
        """Block giving a table or column its name back if another has had the name since."""
        if change.change == "remove_table" or change.renames_table:
            name = change.old_name if change.renames_table else self._table_name(change)
        elif change.column_id and (change.change == "remove_column" or change.renames_column):
            name = change.old_name if change.renames_column else self.names[change.column_id]
        else:
            return
        for later, blockers in staying:
            if later.id < change.id or later.new_name != name:
                continue
            if (later.column_id is None) != (change.column_id is None):
                continue
            if change.column_id is None or later.table_id == change.table_id:
                self._block(change, dict.fromkeys(blockers, _TAKEN))

    def _block_referred_structure(self, change: StructureChange) -> None:
        """Block undoing a table or key that a reference made since then points at."""
        for column, key in self._foreign_keys():
            if key.table_id != change.table_id:
                continue
            if change.change == "create_table" and column.table_id == key.table_id:
                continue
            points_at_it = change.change == "create_table" or change.touches_key
            if not points_at_it and (change.column_id != key.id or change.only_words):
                continue
            for maker in (*self.own, *self.others):
                if maker.id < change.id or maker.table_id != column.table_id:
                    continue
                if maker.column_id != column.id and maker.change != "create_table":
                    continue
                own = maker.run_id == self.run_id
                self._block(
                    change,
                    self._blockers(maker) if own else {maker.run_id: _CHANGED_AFTERWARDS},
                )

    # --- The result ------------------------------------------------------------------------

    def plan(self) -> RollbackPlan:
        """Put the plan together from what turned out to be blocked."""
        reverts: dict[tuple[str, str, str], set[Any]] = defaultdict(set)
        blocked: dict[tuple[str, str, str, UUID], set[Any]] = defaultdict(set)
        reasons: dict[tuple[str, str, str, UUID], str] = {}
        titles = self._titles()

        def _add(item: _Item, change: str, table: UUID, column: str, counted: Any) -> None:
            entry = (titles[table], change, column)
            blockers = self._blockers(item)
            if not blockers:
                reverts[entry].add(counted)
            for run, reason in blockers.items():
                blocked[*entry, run].add(counted)
                reasons[*entry, run] = min(reason, reasons.get((*entry, run), reason))

        for s in self.own:
            column = self._column_title(s)
            _add(s, s.change, s.table_id, column, s.id)
        for r in self.own_rows:
            _add(r, f"{r.kind}_rows", r.table_id, "", (r.table_id, r.row_id))
        gone = [item for item in self.blocked if isinstance(item, tuple)]
        live = [(t, row) for t, rows in self.inserted.items() for row in rows]
        for table_id, row_id in {*live, *gone}:
            row = (table_id, row_id)
            _add(row, "insert_rows", table_id, "", row)

        names = self._run_names({run for *_, run in blocked})
        kept: dict[UUID, list[int]] = defaultdict(list)
        for table_id, row_id in {*live, *gone}:
            if self._blockers((table_id, row_id)):
                kept[table_id].append(row_id)
        return RollbackPlan(
            run_id=self.run_id,
            structure=[s for s in self.own if not self._blockers(s)],
            rows=[r for r in self.own_rows if not self._blockers(r)],
            unneeded={
                r.id
                for r in self.own_rows
                if self._goes_with_its_row(r) and self._deleted_in_the_end(r)
            },
            orphaned=self._orphaned(),
            kept_rows=dict(kept),
            reverts=[
                {"change": change, "table": table, "column": column or None, "count": len(items)}
                for (table, change, column), items in sorted(reverts.items())
            ],
            blocked=[
                {
                    "change": change,
                    "table": table,
                    "column": column or None,
                    "count": len(items),
                    "run_id": str(run),
                    "run": names[run],
                    "reason": reasons[table, change, column, run],
                }
                for (table, change, column, run), items in sorted(blocked.items())
            ],
            warnings=self._warnings(titles),
        )

    def _orphaned(self) -> dict[int, set[UUID]]:
        restored = self._restored_values()
        orphaned: dict[int, set[UUID]] = defaultdict(set)
        for change, key, value in self.missing_parents:
            if (
                isinstance(change, RowChange)
                and (key.id, value) not in restored
                and self._goes_with_its_row(change)
            ):
                orphaned[change.id] |= {
                    id
                    for id, held in change.images[0].items()
                    if self.refers_to.get(id) == key.id and str(held) == value
                }
        return dict(orphaned)

    def _warnings(self, titles: Mapping[UUID, str]) -> list[dict[str, Any]]:
        """List the later runs that skipped rows as already stored in this run's tables."""
        operations = self.work.tables.operations
        first = {
            str(table_id): min(rows.values())
            for table_id, rows in self.inserted.items()
            if any(not self._blockers((table_id, row)) for row in rows)
        }
        skipped: dict[tuple[str, UUID], int] = defaultdict(int)
        in_table = operations.c.result["table_id"].astext
        count = operations.c.result["already_stored"].astext.cast(BigInteger)
        for table_id, since in first.items():
            for row in self.work.connection.execute(
                select(operations.c.run_id, func.sum(count).label("already_stored"))
                .where(
                    operations.c.kind.in_(("insert_row", "insert_rows")),
                    in_table == table_id,
                    operations.c.applied_at > since,
                    operations.c.run_id != self.run_id,
                    operations.c.status == "applied",
                )
                .group_by(operations.c.run_id)
                .having(func.sum(count) > 0)
            ):
                skipped[titles[UUID(table_id)], row.run_id] += int(row.already_stored)
        names = self._run_names({run for _, run in skipped})
        return [
            {"run_id": str(run), "run": names[run], "table": table, "already_stored": count}
            for (table, run), count in sorted(skipped.items())
        ]

    def _titles(self) -> dict[UUID, str]:
        tables = self.work.tables.data_tables
        return {
            row.id: row.title
            for row in self.work.connection.execute(select(tables.c.id, tables.c.title))
        }

    def _run_names(self, run_ids: set[UUID]) -> dict[UUID, str]:
        runs, tasks = self.work.tables.runs, self.work.tables.tasks
        return {
            row.id: f"{row.name} #{row.number}"
            for row in self.work.connection.execute(
                select(runs.c.id, tasks.c.name, runs.c.number)
                .join(tasks, tasks.c.id == runs.c.task_id)
                .where(runs.c.id.in_(run_ids))
            )
        }

    def _column_title(self, change: StructureChange) -> str:
        if change.column_id is None:
            return ""
        columns = self.work.tables.data_columns
        return str(
            self.work.connection.scalar(
                select(columns.c.title).where(columns.c.id == change.column_id)
            )
        )

    def _table_name(self, change: StructureChange) -> str:
        tables = self.work.tables.data_tables
        return str(
            self.work.connection.scalar(select(tables.c.name).where(tables.c.id == change.table_id))
        )


def _values(change: RowChange, columns: Iterable[_Column]) -> tuple[str, ...]:
    """Return what a row held in some columns before a change."""
    return tuple(str(change.images[0].get(column.id)) for column in columns)


def _archive(change: StructureChange) -> sql.Identifier:
    """Return the archive table that holds what a change removed."""
    assert change.archive_ref is not None  # noqa: S101 - removals always archive
    return sql.Identifier(ARCHIVE, change.archive_ref.removeprefix(f"{ARCHIVE}."))
