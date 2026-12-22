"""Row tools on the data store: inserts, reads, updates and deletes (§5.5, §5.7, §5.8).

Inserts skip rows already stored, by primary key, and return stored rows whose
values differ as revision candidates instead of writing them. Updates and deletes
work in two steps: a preview freezes the rows they match (each `_row_id` and a hash
of its values), and applying changes exactly those rows, failing if any has changed
since. Every row tool reads the live schema description, takes the shared data store
lock when it writes, and writes one `values` event that counts values but never
carries them.
"""

import hashlib
import json
import re
import struct
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation
from typing import Any, Literal, NamedTuple
from uuid import UUID

import psycopg
from pydantic import BaseModel, ConfigDict
from sqlalchemy import (
    REAL,
    BigInteger,
    Boolean,
    Column,
    ColumnElement,
    Date,
    DateTime,
    Double,
    Engine,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
    Time,
    Uuid,
    and_,
    delete,
    func,
    insert,
    select,
    true,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DataError, IntegrityError, OperationalError
from sqlalchemy.types import TypeEngine

from crud.events import append_event
from crud.locks import lock_rows
from crud.schema_description import SYSTEM_COLUMNS, load_schema
from runtime import Work
from schema.description import ColumnSchema, TableSchema
from schema.operations import sql_type_family
from utils import SqlCheckError, check_sql

MAX_TARGET_ROWS = 10_000  # an update or delete bigger than this must be narrowed
PREVIEW_SAMPLE_ROWS = 20
MAX_BIND_PARAMETERS = 30_000  # well under PostgreSQL's 65,535 per statement
MAX_ROWS_PER_INSERT = 1_000
QUERY_TIMEOUT_MS = 30_000  # a model's query mustn't hold the reader for long

# The scale in NUMERIC(p,s) or NUMERIC(p); plain NUMERIC stores every digit.
_NUMERIC_SCALE_RE = re.compile(r"^NUMERIC\s*\(\s*\d+\s*(?:,\s*(\d+)\s*)?\)$")
# PostgreSQL rounds NUMERIC halves away from zero; a column holds up to 1,000 digits.
MAX_NUMBER_EXPONENT = 300  # what a double can hold; no real figure comes near
_ROUNDING = Context(prec=2_000, rounding=ROUND_HALF_UP)

type FilterOp = Literal["=", "!=", "<", "<=", ">", ">=", "LIKE", "ILIKE"]


class RowError(ValueError):
    """A row tool can't do what was asked. The message, in plain words, goes to the model."""


@dataclass(frozen=True)
class SourceSection:
    """One section of a run's converted source: its index (from 1), title and pages."""

    index: int
    title: str
    pages: list[int]


class RowFilter(BaseModel):
    """One condition on a column. `LIKE` and `ILIKE` match values containing `value`."""

    model_config = ConfigDict(extra="forbid")

    column: str
    op: FilterOp
    value: Any


@dataclass(frozen=True)
class InsertResult:
    """What an insert did."""

    table_id: UUID
    inserted: int
    already_stored: int
    revisions: list[dict[str, Any]]
    """Stored rows whose values differ: `{key, column, stored, new}` each."""


@dataclass(frozen=True)
class RowsResult:
    """Rows read, as JSON-ready dictionaries, and whether the limit cut them short."""

    rows: list[dict[str, Any]]
    truncated: bool
    columns: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RowsPreview:
    """An update or delete waiting for approval, with the rows it will touch frozen."""

    kind: Literal["update", "delete"]
    table: str
    table_id: UUID
    filters: list[dict[str, Any]]
    values: dict[str, Any]
    revision: bool
    section: int
    count: int
    target_rows: list[dict[str, Any]]
    """Each matching row's `_row_id` and a hash of its values when the preview was made."""
    sample: list[dict[str, Any]]
    """Up to 20 rows: `row_id`, `before` and, for updates, `after`."""


class Provenance(NamedTuple):
    """Where a value came from: the run that wrote it and the section of its source."""

    run_id: UUID
    source_section: int | None


# --- Values: types and JSON ----------------------------------------------------------------

_SA_TYPES: dict[str, type[TypeEngine[Any]]] = {
    "TEXT": Text,
    "VARCHAR": String,
    "DATE": Date,
    "TIME": Time,
    "UUID": Uuid,
    "REAL": REAL,
    "DOUBLE PRECISION": Double,
    "SMALLINT": SmallInteger,
    "INTEGER": Integer,
    "BIGINT": BigInteger,
    "BOOLEAN": Boolean,
}


def _sa_type(sql_type: str) -> TypeEngine[Any]:
    family = sql_type_family(sql_type)
    if family == "NUMERIC":
        return Numeric(asdecimal=True)
    if family == "TIMESTAMPTZ":
        return DateTime(timezone=True)
    if family == "JSONB":
        return JSONB(none_as_null=True)  # a missing value is SQL NULL, not JSON null
    return _SA_TYPES[family]()


def _sa_table(table: TableSchema) -> Table:
    """Describe a data table to SQLAlchemy Core, with its system columns."""
    columns = [
        Column(c.name, _sa_type(c.sql_type), primary_key=c.is_primary_key) for c in table.columns
    ]
    columns += [
        Column("_row_id", BigInteger),
        Column("_run_id", Uuid),
        Column("_source_section", Integer),
        Column("_inserted_at", DateTime(timezone=True)),
    ]
    return Table(table.name, MetaData(), *columns, schema="data")


def jsonable(value: Any) -> Any:
    """Return a stored value as JSON: decimals and times as text, so nothing is rounded."""
    if isinstance(value, Decimal | UUID | timedelta):
        return str(value)
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, list | tuple):
        return [jsonable(item) for item in value]
    return value


def _to_store(column: ColumnSchema, value: Any) -> Any:
    """Coerce a value and round it as its NUMERIC column will.

    Without the rounding, a source with more decimals than the column would look
    like a revision each time it is read again.
    """
    coerced = _coerce(column, value)
    scale = _NUMERIC_SCALE_RE.search(column.sql_type)
    if isinstance(coerced, Decimal) and scale is not None:
        return coerced.quantize(Decimal(1).scaleb(-int(scale[1] or 0)), context=_ROUNDING)
    return coerced


def _same_value(column: ColumnSchema, stored: Any, new: Any) -> bool:
    if stored is not None and sql_type_family(column.sql_type) == "REAL":
        try:
            return struct.pack("f", stored) == struct.pack("f", new)
        except OverflowError:
            return False
    return bool(stored == new)


def _coerce(column: ColumnSchema, value: Any) -> Any:
    """Turn a JSON value into what the column stores, or raise a plain `RowError`."""
    if value is None:
        if not column.nullable:
            raise RowError(f"{column.name} needs a value.")
        return None
    try:
        return _COERCERS[column.json_type](sql_type_family(column.sql_type), value)
    except (TypeError, ValueError, InvalidOperation, AttributeError) as e:
        raise RowError(_wrong_type(column, value)) from e


def _string(family: str, value: Any) -> Any:
    if not isinstance(value, str):
        raise TypeError(value)
    if family == "DATE":
        return date.fromisoformat(value)
    if family == "TIME":
        return time.fromisoformat(value)
    if family == "UUID":
        return UUID(value)
    if family == "TIMESTAMPTZ":
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError("a date-time needs a time zone")
        return stamp
    return value


def _number(family: str, value: Any) -> Any:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise TypeError(value)
    number = Decimal(str(value))
    if not number.is_finite() or (number and abs(number.adjusted()) > MAX_NUMBER_EXPONENT):
        raise ValueError(value)
    if family in ("REAL", "DOUBLE PRECISION"):
        return float(number)
    if family in ("SMALLINT", "INTEGER", "BIGINT"):
        if number != number.to_integral_value():
            raise ValueError(value)
        return int(number)
    return number


def _boolean(family: str, value: Any) -> Any:
    if not isinstance(value, bool):
        raise TypeError(value)
    return value


def _object(family: str, value: Any) -> Any:
    if not isinstance(value, dict):
        raise TypeError(value)
    return value


def _array(family: str, value: Any) -> Any:
    if not isinstance(value, list):
        raise TypeError(value)
    return value


_COERCERS: dict[str, Callable[[str, Any], Any]] = {
    "string": _string,
    "number": _number,
    "integer": _number,
    "boolean": _boolean,
    "object": _object,
    "array": _array,
}


def _wrong_type(column: ColumnSchema, value: Any) -> str:
    wanted = column.format or column.json_type
    example = {"date": " like 2026-12-18", "date-time": " like 2026-12-18T15:30:00+03:00"}
    return (
        f"{column.name} must be a {wanted}{example.get(wanted, '')}, not {json.dumps(value)}. "
        "If the column's type is wrong, change the structure first."
    )


# --- Looking things up ---------------------------------------------------------------------


def _live_table(work: Work, name: str) -> TableSchema:
    table = load_schema(work.connection, work.tables).get(name)
    if table is None:
        raise RowError(f"There's no table {name}. Create it first with create_table.")
    return table


def _table_id(table: TableSchema) -> UUID:
    assert table.id is not None  # noqa: S101 - loaded tables have ids
    return table.id


def _section(section: int, sections: Sequence[SourceSection]) -> SourceSection:
    found = next((s for s in sections if s.index == section), None)
    if found is None:
        raise RowError(
            f"The source has no section {section}; its sections are 1 to {len(sections)}."
        )
    return found


def _data_column(table: TableSchema, name: str) -> ColumnSchema:
    if name in SYSTEM_COLUMNS:
        raise RowError(f"{name} is a system column; the tools set it.")
    column = table.column(name)
    if column is None:
        raise RowError(
            f"The table {table.name} has no column {name}. "
            "Change the structure first, for example with add_column."
        )
    return column


def _row_hash(row: dict[str, Any]) -> str:
    canonical = json.dumps({k: jsonable(v) for k, v in row.items()}, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


# --- Inserts -------------------------------------------------------------------------------


def insert_rows(
    work: Work,
    run_id: UUID,
    table: str,
    rows: list[dict[str, Any]],
    *,
    section: int,
    sections: Sequence[SourceSection],
) -> InsertResult:
    """Insert rows, skipping those already stored and returning revision candidates.

    Every row is checked before any is written, so a bad row loads nothing. Rows
    are written in batches, each `INSERT ... ON CONFLICT (key) DO NOTHING`.

    Args:
        work: The unit of work to write in.
        run_id: The run inserting the rows; stamped on each row as `_run_id`.
        table: The table to insert into.
        rows: The rows, as `{column: value}` in JSON.
        section: The section of the run's source the values came from.
        sections: The run's source sections.

    Returns:
        How many rows were new, how many were already stored, and the revision
        candidates: stored rows whose values differ from the new ones.

    Raises:
        RowError: If the table, a column or the section doesn't exist, a value
            has the wrong type, a required value is missing, or a reference points
            at no stored row.
    """
    lock_rows(work)
    schema_table = _live_table(work, table)
    source = _section(section, sections)
    prepared = [_prepare_row(schema_table, row, index) for index, row in enumerate(rows, 1)]
    target = _sa_table(schema_table)
    key = schema_table.primary_key
    # In key order, so two runs storing the same rows wait for each other in turn.
    ordered = sorted(prepared, key=lambda row: tuple(row[k] for k in key))
    inserted: set[tuple[Any, ...]] = set()
    per_batch = max(1, min(MAX_ROWS_PER_INSERT, MAX_BIND_PARAMETERS // (len(target.c) or 1)))
    stamp = {"_run_id": run_id, "_source_section": section, "_inserted_at": work.changed_at}
    try:
        for start in range(0, len(ordered), per_batch):
            batch = [row | stamp for row in ordered[start : start + per_batch]]
            statement = (
                pg_insert(target)
                .values(batch)
                .on_conflict_do_nothing(index_elements=key)
                .returning(*(target.c[k] for k in key))
            )
            inserted.update(tuple(r) for r in work.connection.execute(statement))
    except (DataError, IntegrityError) as e:
        raise RowError(_refusal(e)) from e
    conflicted = []
    for row in prepared:
        identity = tuple(row[k] for k in key)
        if identity in inserted:
            inserted.remove(identity)  # a later row with the same key didn't go in
        else:
            conflicted.append(row)
    revisions = _revision_candidates(work, schema_table, target, conflicted)
    result = InsertResult(
        table_id=_table_id(schema_table),
        inserted=len(prepared) - len(conflicted),
        already_stored=len(conflicted),
        revisions=revisions,
    )
    append_event(
        work,
        run_id,
        "values",
        {
            "table": table,
            "section": source.index,
            "section_title": source.title,
            "pages": list(source.pages),
            "new": result.inserted,
            "already_stored": result.already_stored,
            "revision_candidates": len(revisions),
        },
    )
    return result


def _prepare_row(table: TableSchema, row: dict[str, Any], index: int) -> dict[str, Any]:
    try:
        given = {name: _to_store(_data_column(table, name), v) for name, v in row.items()}
        for column in table.columns:
            if not column.nullable and given.get(column.name) is None:
                raise RowError(f"{column.name} needs a value.")
    except RowError as e:
        raise RowError(f"Row {index}: {e} Nothing was stored.") from e
    return {column.name: given.get(column.name) for column in table.columns}


def _refusal(error: DataError | IntegrityError) -> str:
    original = error.orig
    detail = None
    if isinstance(original, psycopg.Error):
        detail = original.diag.message_detail or original.diag.message_primary
    message = f"PostgreSQL refused the rows: {detail or original} Nothing was changed."
    if isinstance(original, psycopg.errors.ForeignKeyViolation) and "not present" in str(detail):
        return f"A row refers to a row that isn't stored; insert that one first. {message}"
    return message


def _revision_candidates(
    work: Work, table: TableSchema, target: Table, conflicted: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Compare conflicting rows with what's stored; a value the new row lacks never counts."""
    if not conflicted:
        return []
    key = table.primary_key
    stored: dict[tuple[Any, ...], Any] = {}
    for start in range(0, len(conflicted), MAX_ROWS_PER_INSERT):
        keys = [
            tuple(row[k] for k in key) for row in conflicted[start : start + MAX_ROWS_PER_INSERT]
        ]
        for row in work.connection.execute(
            select(target).where(tuple_(*(target.c[k] for k in key)).in_(keys))
        ).mappings():
            stored[tuple(row[k] for k in key)] = row
    revisions = []
    for new in conflicted:
        identity = tuple(new[k] for k in key)
        old = stored.get(identity)
        if old is None:
            continue
        for column, value in new.items():
            if column in key or value is None:
                continue
            if _same_value(_data_column(table, column), old[column], value):
                continue
            revisions.append(
                {
                    "key": {k: jsonable(v) for k, v in zip(key, identity, strict=True)},
                    "column": column,
                    "stored": jsonable(old[column]),
                    "new": jsonable(value),
                }
            )
    return revisions


# --- Reads ---------------------------------------------------------------------------------


def _where(table: TableSchema, target: Table, filters: list[RowFilter]) -> ColumnElement[bool]:
    conditions: list[ColumnElement[bool]] = []
    for condition in filters:
        column = _data_column(table, condition.column)
        target_column = target.c[column.name]
        if condition.op in ("LIKE", "ILIKE"):
            text_value = str(condition.value)
            escaped = text_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            cast_column = target_column.cast(Text)
            conditions.append(
                cast_column.like(pattern, escape="\\")
                if condition.op == "LIKE"
                else cast_column.ilike(pattern, escape="\\")
            )
            continue
        value = _coerce(column, condition.value) if condition.value is not None else None
        if value is None:
            if condition.op not in ("=", "!="):
                raise RowError(f"{column.name}: only = and != can look for a missing value.")
            conditions.append(
                target_column.is_(None) if condition.op == "=" else target_column.is_not(None)
            )
            continue
        conditions.append(
            {
                "=": target_column == value,
                "!=": target_column != value,
                "<": target_column < value,
                "<=": target_column <= value,
                ">": target_column > value,
                ">=": target_column >= value,
            }[condition.op]
        )
    return and_(true(), *conditions)


def search_rows(work: Work, table: str, filters: list[RowFilter], *, limit: int) -> RowsResult:
    """Return rows of one table matching every filter, in key order, up to `limit`.

    Raises:
        RowError: If the table or a filter's column doesn't exist, or a value has the
            wrong type for its column, or the search takes too long.
    """
    lock_rows(work)
    schema_table = _live_table(work, table)
    target = _sa_table(schema_table)
    columns = [target.c[c.name] for c in schema_table.columns]
    query = (
        select(*columns)
        .where(_where(schema_table, target, filters))
        .order_by(*(target.c[k] for k in schema_table.primary_key))
        .limit(limit + 1)
    )
    work.connection.execute(
        select(func.set_config("statement_timeout", f"{QUERY_TIMEOUT_MS}ms", True))
    )
    try:
        rows = work.connection.execute(query).mappings().all()
    except OperationalError as e:
        if isinstance(e.orig, psycopg.errors.QueryCanceled):
            raise RowError("The search took too long. Narrow the filters.") from e
        raise
    found = [{k: jsonable(v) for k, v in row.items()} for row in rows]
    return RowsResult(
        rows=found[:limit],
        truncated=len(found) > limit,
        columns=[c.name for c in schema_table.columns],
    )


def query_data(work: Work, reader: Engine, query: str, *, limit: int) -> RowsResult:
    """Run a model's SQL, after the SQL check, through the read-only reader role.

    Args:
        work: The unit of work, used to read the live tables the query may use.
        reader: The `fumbo_reader` engine.
        query: The SQL the model wrote.
        limit: The most rows to return.

    Returns:
        The column names and up to `limit` rows, and whether there were more.

    Raises:
        RowError: If the SQL fails the check, or PostgreSQL refuses or times out on it.
    """
    allowed = set(load_schema(work.connection, work.tables))
    try:
        checked = check_sql(query, allowed)
    except SqlCheckError as e:
        raise RowError(f"The query can't run: {e}") from e
    with reader.connect() as connection:
        driver: Any = connection.connection.driver_connection
        try:
            driver.execute("SET TRANSACTION READ ONLY")
            driver.execute(
                "SELECT set_config('statement_timeout', %s, true)", [f"{QUERY_TIMEOUT_MS}ms"]
            )
            # A cursor on the server, so only the rows that are returned leave it.
            with driver.cursor(name="query") as cursor:
                cursor.execute(checked.sql)
                names = [d.name for d in cursor.description or []]
                fetched = cursor.fetchmany(limit + 1)
        except psycopg.Error as e:
            detail = e.diag.message_primary or str(e)
            raise RowError(f"PostgreSQL refused the query: {detail}") from e
        finally:
            driver.rollback()
    rows = [{n: jsonable(v) for n, v in zip(names, row, strict=True)} for row in fetched]
    return RowsResult(rows=rows[:limit], truncated=len(rows) > limit, columns=names)


# --- Updates and deletes -------------------------------------------------------------------


def _matching_rows(
    work: Work, table: TableSchema, filters: list[RowFilter], action: str
) -> list[dict[str, Any]]:
    if not filters:
        raise RowError(f"A {action} needs at least one filter, so it can't touch every row.")
    target = _sa_table(table)
    condition = _where(table, target, filters)
    count = work.connection.scalar(select(func.count()).select_from(target).where(condition))
    if count and count > MAX_TARGET_ROWS:
        raise RowError(
            f"The {action} matches {count} rows; narrow the filters to at most {MAX_TARGET_ROWS}."
        )
    return [
        dict(row)
        for row in work.connection.execute(
            select(target).where(condition).order_by(target.c["_row_id"])
        ).mappings()
    ]


def preview_update(
    work: Work,
    run_id: UUID,
    table: str,
    filters: list[RowFilter],
    values: dict[str, Any],
    *,
    revision: bool,
    section: int,
    sections: Sequence[SourceSection],
) -> RowsPreview:
    """Freeze the rows an update matches, and show what it would change.

    Raises:
        RowError: If there's no filter, a column is unknown, a key or system
            column, a value has the wrong type, or more than 10,000 rows match.
    """
    lock_rows(work)
    schema_table = _live_table(work, table)
    source = _section(section, sections)
    if not values:
        raise RowError("An update needs at least one column to change.")
    coerced: dict[str, Any] = {}
    for name, value in values.items():
        column = _data_column(schema_table, name)
        if column.is_primary_key:
            raise RowError(
                f"{name} is part of the primary key and can't be updated; "
                "delete the row and insert it again instead."
            )
        coerced[name] = _to_store(column, value)
    rows = _matching_rows(work, schema_table, filters, "update")
    preview = RowsPreview(
        kind="update",
        table=table,
        table_id=_table_id(schema_table),
        filters=[f.model_dump() for f in filters],
        values={k: jsonable(v) for k, v in coerced.items()},
        revision=revision,
        section=section,
        count=len(rows),
        target_rows=[{"row_id": r["_row_id"], "hash": _row_hash(r)} for r in rows],
        sample=[
            {
                "row_id": r["_row_id"],
                "key": {k: jsonable(r[k]) for k in schema_table.primary_key},
                "before": {k: jsonable(r[k]) for k in coerced},
                "after": {k: jsonable(v) for k, v in coerced.items()},
            }
            for r in rows[:PREVIEW_SAMPLE_ROWS]
        ],
    )
    append_event(
        work,
        run_id,
        "values",
        {
            "table": table,
            "section": source.index,
            "section_title": source.title,
            "pages": list(source.pages),
            "waiting_for_approval": len(rows),
        },
    )
    return preview


def preview_delete(
    work: Work,
    run_id: UUID,
    table: str,
    filters: list[RowFilter],
    *,
    section: int,
    sections: Sequence[SourceSection],
) -> RowsPreview:
    """Freeze the rows a delete matches, with a sample of them.

    Raises:
        RowError: If there's no filter, a column is unknown, or more than 10,000 rows match.
    """
    lock_rows(work)
    schema_table = _live_table(work, table)
    source = _section(section, sections)
    rows = _matching_rows(work, schema_table, filters, "delete")
    preview = RowsPreview(
        kind="delete",
        table=table,
        table_id=_table_id(schema_table),
        filters=[f.model_dump() for f in filters],
        values={},
        revision=False,
        section=section,
        count=len(rows),
        target_rows=[{"row_id": r["_row_id"], "hash": _row_hash(r)} for r in rows],
        sample=[
            {
                "row_id": r["_row_id"],
                "before": {c.name: jsonable(r[c.name]) for c in schema_table.columns},
            }
            for r in rows[:PREVIEW_SAMPLE_ROWS]
        ],
    )
    append_event(
        work,
        run_id,
        "values",
        {
            "table": table,
            "section": source.index,
            "section_title": source.title,
            "pages": list(source.pages),
            "waiting_for_approval": len(rows),
        },
    )
    return preview


def _frozen_rows(
    work: Work, table: TableSchema, target: Table, preview: RowsPreview
) -> dict[int, dict[str, Any]]:
    """Lock the rows a preview froze, and refuse if any is gone or has changed."""
    ids = [t["row_id"] for t in preview.target_rows]
    rows = {
        row["_row_id"]: dict(row)
        for row in work.connection.execute(
            select(target)
            .where(target.c["_row_id"].in_(ids))
            .order_by(target.c["_row_id"])
            .with_for_update()
        ).mappings()
    }
    for frozen in preview.target_rows:
        row = rows.get(frozen["row_id"])
        if row is None or _row_hash(row) != frozen["hash"]:
            raise RowError(
                "The rows changed since approval, so nothing was changed. "
                "Look at them again and propose the change again if it's still needed."
            )
    return rows


def apply_update(
    work: Work, run_id: UUID, preview: RowsPreview, *, operation_id: UUID | None = None
) -> int:
    """Apply an approved update to exactly the rows its preview froze, journaling each.

    Returns:
        How many rows changed.

    Raises:
        RowError: If a frozen row is gone or has changed since the preview, or
            PostgreSQL refuses the change.
    """
    lock_rows(work)
    schema_table = _live_table(work, preview.table)
    target = _sa_table(schema_table)
    rows = _frozen_rows(work, schema_table, target, preview)
    values = {
        name: _coerce(_data_column(schema_table, name), value)
        for name, value in preview.values.items()
    }
    if rows:
        try:
            work.connection.execute(
                update(target).where(target.c["_row_id"].in_(list(rows))).values(**values)
            )
        except (DataError, IntegrityError) as e:
            raise RowError(_refusal(e)) from e
        _journal(
            work,
            run_id,
            schema_table,
            preview,
            operation_id,
            [
                ({k: jsonable(row[k]) for k in values}, preview.values, row_id)
                for row_id, row in rows.items()
            ],
        )
    key = "revised" if preview.revision else "updated"
    append_event(
        work,
        run_id,
        "values",
        {"table": preview.table, "section": preview.section, key: len(rows)},
    )
    return len(rows)


def apply_delete(
    work: Work, run_id: UUID, preview: RowsPreview, *, operation_id: UUID | None = None
) -> int:
    """Delete exactly the rows an approved preview froze, journaling each whole row.

    Returns:
        How many rows were deleted.

    Raises:
        RowError: If a frozen row is gone or has changed since the preview, or
            PostgreSQL refuses the change.
    """
    lock_rows(work)
    schema_table = _live_table(work, preview.table)
    target = _sa_table(schema_table)
    rows = _frozen_rows(work, schema_table, target, preview)
    if rows:
        try:
            work.connection.execute(delete(target).where(target.c["_row_id"].in_(list(rows))))
        except IntegrityError as e:
            raise RowError(_refusal(e)) from e
        _journal(
            work,
            run_id,
            schema_table,
            preview,
            operation_id,
            [
                ({k: jsonable(v) for k, v in row.items()}, None, row_id)
                for row_id, row in rows.items()
            ],
        )
    append_event(
        work,
        run_id,
        "values",
        {"table": preview.table, "section": preview.section, "deleted": len(rows)},
    )
    return len(rows)


def _journal(
    work: Work,
    run_id: UUID,
    table: TableSchema,
    preview: RowsPreview,
    operation_id: UUID | None,
    changes: list[tuple[dict[str, Any], dict[str, Any] | None, int]],
) -> None:
    work.connection.execute(
        insert(work.tables.row_changes),
        [
            {
                "run_id": run_id,
                "operation_id": operation_id,
                "table_id": table.id,
                "row_id": row_id,
                "kind": preview.kind,
                "is_revision": preview.revision,
                "source_section": preview.section,
                "before": before,
                "after": after,
                "changed_at": work.changed_at,
            }
            for before, after, row_id in changes
        ],
    )


# --- Provenance ----------------------------------------------------------------------------


def value_provenance(work: Work, table: str, row_id: int, column: str) -> Provenance:
    """Return the run and source section a stored value came from (architecture §4.5).

    The latest update of that row and column that no rollback reverted names the
    run; otherwise the run that inserted the row does.

    Raises:
        RowError: If the table or row doesn't exist.
    """
    schema_table = _live_table(work, table)
    changes = work.tables.row_changes
    latest = work.connection.execute(
        select(changes.c.run_id, changes.c.source_section)
        .where(
            changes.c.table_id == schema_table.id,
            changes.c.row_id == row_id,
            changes.c.kind == "update",
            changes.c.after.has_key(column),
            changes.c.reverted_by.is_(None),
        )
        .order_by(changes.c.id.desc())
        .limit(1)
    ).first()
    if latest is not None:
        return Provenance(latest.run_id, latest.source_section)
    target = _sa_table(schema_table)
    row = work.connection.execute(
        select(target.c["_run_id"], target.c["_source_section"]).where(
            target.c["_row_id"] == row_id
        )
    ).first()
    if row is None:
        raise RowError(f"The table {table} has no row {row_id}.")
    return Provenance(row[0], row[1])
