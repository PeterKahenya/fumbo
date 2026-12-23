"""Raw rows of extracted tables (spec 13)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Row, TableClause, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from crud.access import AllowedTables, require_table
from crud.catalogue import describe_columns, read_all_columns, read_columns
from models import DataColumn, Operation
from runtime import Runtime
from schema.data import DataRow, RowPage, StoredRows
from schema.widgets import MAX_POINTS, Query, QueryResult, SqlQuery
from utils.pagination import cut_page
from utils.query_builder import build_query
from utils.reader import data_table, read_data, read_sql
from utils.sql_queries import prepare_sql

MAX_TABLES_PER_RUN = 10  # of what a run stored, the tables it wrote to last


def _rows(rows: Sequence[Row[*tuple[Any, ...]]]) -> list[DataRow]:
    return [DataRow(id=row[0], values=list(row[1:])) for row in rows]


async def read_rows(
    session: AsyncSession,
    runtime: Runtime,
    allowed: AllowedTables,
    table_id: UUID,
    *,
    before: int | None,
    limit: int,
) -> RowPage:
    """Return a page of a table's rows, the last stored first.

    Raises:
        ApiError: 404 if the user may not see it, or there's no such table.
    """
    table = require_table(allowed, table_id)
    columns = await read_columns(session, table_id)
    source = data_table(table, columns)
    query = select(source.c["_row_id"], *_values(source, columns))
    if before is not None:
        query = query.where(source.c["_row_id"] < before)
    found = await read_data(runtime, query.order_by(source.c["_row_id"].desc()).limit(limit + 1))
    page, has_more = cut_page(found, limit)
    return RowPage(
        columns=await describe_columns(session, allowed, columns),
        rows=_rows(page),
        next=page[-1][0] if has_more else None,
    )


def _values(source: TableClause, columns: Sequence[DataColumn]) -> list[ColumnElement[Any]]:
    return [source.c[column.name] for column in columns]


async def answer_query(
    session: AsyncSession,
    runtime: Runtime,
    allowed: AllowedTables,
    query: Query,
    *,
    since: date | None = None,
) -> QueryResult:
    """Return the figures a query asks for.

    Args:
        session: The database session.
        runtime: The service's runtime.
        allowed: The tables the reader may see.
        query: The question.
        since: Only rows from this day on, for a table that has dates.

    Raises:
        ApiError: 404 if the user may not see the table, or there's no such table. 422 if the
            query doesn't fit it, or takes too long.
    """
    table = require_table(allowed, query.table_id)
    built = build_query(table, await read_columns(session, table.id), query, since=since)
    await session.commit()  # the query can take seconds; don't hold a second connection for it
    page, is_cut_short = cut_page(await read_data(runtime, built.statement), built.limit)
    return QueryResult(
        columns=built.columns,
        rows=[[plain_number(value) for value in row] for row in page],
        is_cut_short=is_cut_short,
    )


@dataclass(frozen=True)
class SqlAnswer:
    """The answer to a question asked in SQL."""

    names: list[str]
    """What the SQL calls each column."""
    result: QueryResult


# The kinds that `DataColumn` has, for PostgreSQL's own numbers of its types.
_KINDS: dict[int, tuple[str, str | None]] = {
    16: ("boolean", None),
    20: ("integer", None),
    21: ("integer", None),
    23: ("integer", None),
    114: ("object", None),
    700: ("number", None),
    701: ("number", None),
    1082: ("string", "date"),
    1083: ("string", "time"),
    1114: ("string", "date-time"),
    1184: ("string", "date-time"),
    1700: ("number", None),
    2950: ("string", "uuid"),
    3802: ("object", None),
}


async def answer_sql(
    session: AsyncSession,
    runtime: Runtime,
    allowed: AllowedTables,
    kept: SqlQuery,
    *,
    limit: int = MAX_POINTS,
) -> SqlAnswer:
    """Return what kept SQL gives now, for a reader.

    A time that is always midnight is shown as a date, as weeks and months come that way.

    Args:
        session: The database session.
        runtime: The service's runtime.
        allowed: The tables the reader may see.
        kept: The SQL.
        limit: The most rows to return.

    Raises:
        ApiError: 404 if it reads a table they may not see. 422 if it can't run any more, or
            takes too long.
    """
    tables = [require_table(allowed, table_id) for table_id in kept.table_ids]
    prepared = prepare_sql(kept, await read_all_columns(session, tables))
    await session.commit()  # the query can take seconds; don't hold a second connection for it
    found = await read_sql(runtime, prepared.sql, limit)
    rows = [[plain_number(value) for value in row] for row in found.rows]
    for position, (column, type) in enumerate(zip(prepared.columns, found.types, strict=True)):
        column.type, column.format = _KINDS.get(type, ("string", None))
        moments = [row[position] for row in rows if row[position] is not None]
        if moments and all(isinstance(m, datetime) and m.time() == time() for m in moments):
            column.format = "date"
            for row in rows:
                row[position] = row[position] and row[position].date()
    result = QueryResult(columns=prepared.columns, rows=rows, is_cut_short=found.has_more)
    return SqlAnswer(prepared.names, result)


def plain_number(value: Any) -> Any:
    """Return an exact number as the kind charts can draw, and anything else as it is."""
    return float(value) if isinstance(value, Decimal) else value


async def read_run_rows(
    session: AsyncSession, runtime: Runtime, allowed: AllowedTables, run_id: UUID, limit: int
) -> list[StoredRows]:
    """Return the latest rows a run stored that are still there, by table.

    The table it wrote to last comes first.

    Args:
        session: The database session.
        runtime: The service's runtime.
        allowed: The tables the reader may see.
        run_id: The run.
        limit: The most rows of each table.
    """
    table_id = Operation.result["table_id"].astext
    written = await session.scalars(
        select(table_id)
        .where(
            Operation.run_id == run_id,
            Operation.status == "applied",
            Operation.kind.in_(("insert_row", "insert_rows")),
        )
        .group_by(table_id)
        .order_by(func.max(Operation.seq).desc())
        .limit(MAX_TABLES_PER_RUN)
    )
    stored = []
    for id in map(UUID, written):
        if id not in allowed:
            continue  # removed since
        columns = await read_columns(session, id)
        source = data_table(allowed[id], columns)
        rows = await read_data(
            runtime,
            select(source.c["_row_id"], *_values(source, columns))
            .where(source.c["_run_id"] == run_id)
            .order_by(source.c["_row_id"].desc())
            .limit(limit),
        )
        stored.append(
            StoredRows(
                id=id,
                title=allowed[id].title,
                columns=await describe_columns(session, allowed, columns),
                rows=_rows(rows),
            )
        )
    return stored
