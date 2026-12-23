"""Reading extracted data, as the role that can only read (architecture §4.1, §6.4)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import errors
from sqlalchemy import Executable, Row, TableClause, column, func, select, table
from sqlalchemy.exc import DBAPIError

from errors import ApiError
from models import DataColumn, DataTable
from runtime import Runtime
from sql_guard import is_too_big, limit_size
from utils.clock import LOCAL_TIMEZONE

STATEMENT_TIMEOUT_MS = 10_000
SYSTEM_COLUMNS = ("_row_id", "_run_id", "_source_section", "_inserted_at")


def data_table(table_: DataTable, columns: Sequence[DataColumn]) -> TableClause:
    """Return an extracted table to select from, with its system columns."""
    names = (*SYSTEM_COLUMNS, *(c.name for c in columns))
    return table(table_.name, *map(column, names), schema="data")


async def read_data(
    runtime: Runtime, statement: Executable, parameters: dict[str, Any] | None = None
) -> Sequence[Row[*tuple[Any, ...]]]:
    """Run one query as the reader and return its rows.

    Args:
        runtime: The service's runtime.
        statement: The query. Every table is named `data.<table>`.
        parameters: Its bound values, if it's text.

    Raises:
        ApiError: 409 if the agent changed a table since it was looked up. 422 if the query
            takes too long, or compares or calculates with values that don't fit.
    """
    async with runtime.reader.connect() as connection:
        await connection.execute(
            select(func.set_config("statement_timeout", str(STATEMENT_TIMEOUT_MS), True))
        )
        try:
            return (await connection.execute(statement, parameters)).all()
        except DBAPIError as e:
            refusal = _refusal(e.orig)
            if refusal is None:
                raise
            raise refusal from e


def _refusal(error: BaseException | None) -> ApiError | None:
    """Say in plain words what is wrong with a query, unless it's Fumbo's own mistake."""
    if isinstance(error, errors.UndefinedTable | errors.UndefinedColumn):
        return ApiError(409, "table_changed", "That table has just been changed. Try again.")
    if isinstance(error, errors.QueryCanceled):
        return ApiError(422, "too_slow", "That took too long. Ask for less at a time.")
    if isinstance(error, errors.DataError):
        return ApiError(422, "wrong_values", "Some of these values don't fit their columns.")
    return None


@dataclass(frozen=True)
class SqlRows:
    """What a query written as SQL gave."""

    types: list[int]
    """PostgreSQL's number for the type of each column."""
    rows: list[tuple[Any, ...]]
    has_more: bool


async def read_sql(runtime: Runtime, sql: str, limit: int) -> SqlRows:
    """Run SQL that passed the SQL check, as the reader, and return its first rows.

    Args:
        runtime: The service's runtime.
        sql: The SQL.
        limit: The most rows to return. No more than one beyond it leaves the database.

    Raises:
        ApiError: 409 if the agent changed a table since the SQL was checked, or 422 if
            PostgreSQL refuses it, it takes too long or its result is too big.
    """
    async with runtime.reader.connect() as connection:
        # Its days and weeks start when they do where Fumbo is used.
        await connection.execute(
            select(
                func.set_config("transaction_read_only", "on", True),
                func.set_config("statement_timeout", str(STATEMENT_TIMEOUT_MS), True),
                func.set_config("TimeZone", LOCAL_TIMEZONE, True),
            )
        )
        driver: Any = (await connection.get_raw_connection()).driver_connection
        try:
            # Straight to the driver, for which a colon or a percent sign means nothing here.
            async with driver.cursor(name="query") as cursor:
                await cursor.execute(limit_size(sql))
                types = [column.type_code for column in cursor.description[:-1]]
                rows = [row[:-1] for row in await cursor.fetchmany(limit + 1)]
        except psycopg.Error as e:
            reason = e.diag.message_primary or "It can't be read."
            if is_too_big(reason):
                raise ApiError(
                    422, "too_big", "That's too much to show. Ask for less at a time."
                ) from e
            raise _refusal(e) or ApiError(
                422, "bad_query", f"The query can't run. PostgreSQL says: {reason}"
            ) from e
    return SqlRows(types, rows[:limit], len(rows) > limit)
