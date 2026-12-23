"""Reading extracted data, as the role that can only read (architecture §4.1, §6.4)."""

from collections.abc import Sequence
from typing import Any

from psycopg import errors
from sqlalchemy import Executable, Row, TableClause, column, func, select, table
from sqlalchemy.exc import DBAPIError

from errors import ApiError
from models import DataColumn, DataTable
from runtime import Runtime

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
            if isinstance(e.orig, errors.UndefinedTable | errors.UndefinedColumn):
                raise ApiError(
                    409, "table_changed", "That table has just been changed. Try again."
                ) from e
            if isinstance(e.orig, errors.QueryCanceled):
                raise ApiError(
                    422, "too_slow", "That took too long. Ask for less at a time."
                ) from e
            if isinstance(e.orig, errors.DataError):
                raise ApiError(
                    422, "wrong_values", "Some of these values don't fit their columns."
                ) from e
            raise
