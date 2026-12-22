"""Looking at what is already stored."""

from typing import Annotated

from langchain.tools import tool
from pydantic import Field

from crud import rows
from crud.rows import RowFilter
from crud.schema_description import describe_table as describe
from crud.schema_description import load_schema
from runtime import unit_of_work
from tools.calls import Call, answer, answer_rows

MAX_READ_ROWS = 500


@tool
def describe_table(
    table: Annotated[str, Field(description="The table's name.")], runtime: Call
) -> str:
    """Get one table's full, current description as JSON Schema.

    Use it when the description you were given lists only table names, or after a
    change by someone else.
    """
    with unit_of_work(runtime.context.runtime) as work:
        return answer(describe(load_schema(work.connection, work.tables), table))


@tool
def search_rows(
    table: Annotated[str, Field(description="The table to look in.")],
    runtime: Call,
    filters: Annotated[
        list[RowFilter],
        Field(description="Conditions that must all hold. Leave empty to see any rows."),
    ] = [],  # noqa: B006 - pydantic copies it, and None would tell the model null is allowed
    limit: Annotated[int, Field(ge=1, le=MAX_READ_ROWS)] = 50,
) -> str:
    """Find rows of one table.

    Each filter has a `column`, an `op` (=, !=, <, <=, >, >=, LIKE or ILIKE) and a
    `value`. LIKE and ILIKE find values that contain the text; no wildcards are needed.
    A null value with = finds missing values. Rows come in key order.
    """
    with unit_of_work(runtime.context.runtime) as work:
        found = rows.search_rows(work, table, filters, limit=limit)
    return answer_rows(found.rows, truncated=found.truncated)


@tool
def query_data(
    query: Annotated[str, Field(description="One PostgreSQL SELECT over the data tables.")],
    runtime: Call,
) -> str:
    """Run a read-only SQL query over the stored tables.

    Use it for joins, counts and aggregates that `search_rows` can't do. Only one
    SELECT is allowed, over the tables in the schema description, with ordinary
    aggregate, window, date, number and text functions.
    """
    engine = runtime.context.runtime.database.reader
    with unit_of_work(runtime.context.runtime) as work:
        found = rows.query_data(work, engine, query, limit=MAX_READ_ROWS)
    return answer_rows(found.rows, truncated=found.truncated)
