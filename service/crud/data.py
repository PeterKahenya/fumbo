"""Raw rows of extracted tables (spec 13)."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Row, TableClause, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from crud.access import AllowedTables, require_table
from crud.catalogue import describe_columns, read_columns
from models import DataColumn, Operation
from runtime import Runtime
from schema.data import DataRow, RowPage, StoredRows
from schema.widgets import Query, QueryResult
from utils.pagination import cut_page
from utils.query_builder import build_query
from utils.reader import data_table, read_data

MAX_TABLES_PER_RUN = 10  # of what a run stored, the tables it wrote to last


def _rows(rows: Sequence[Row[*tuple[Any, ...]]]) -> list[DataRow]:
    return [DataRow(id=row[0], values=list(row[1:])) for row in rows]


async def read_rows(
    session: AsyncSession,
    runtime: Runtime,
    allowed: AllowedTables,
    table_id: UUID,
    *,
    after: int,
    limit: int,
) -> RowPage:
    """Return a page of a table's rows, in the order they were stored.

    Raises:
        ApiError: 404 if the user may not see it, or there's no such table.
    """
    table = require_table(allowed, table_id)
    columns = await read_columns(session, table_id)
    source = data_table(table, columns)
    found = await read_data(
        runtime,
        select(source.c["_row_id"], *_values(source, columns))
        .where(source.c["_row_id"] > after)
        .order_by(source.c["_row_id"])
        .limit(limit + 1),
    )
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
    page, is_cut_short = cut_page(await read_data(runtime, built.statement), built.limit)
    return QueryResult(
        columns=built.columns,
        rows=[[plain_number(value) for value in row] for row in page],
        is_cut_short=is_cut_short,
    )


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
