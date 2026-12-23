"""What Fumbo can do to answer a question: look at tables, and nothing else (§6.5)."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any
from uuid import UUID

from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import Field

from assistant.describe import TableFacts
from assistant.describe import describe_table as describe
from assistant.untrusted import as_data
from crud.access import allowed_tables
from crud.catalogue import count_rows, read_all_columns
from crud.data import answer_sql
from errors import ApiError
from models import DataTable, User
from runtime import Runtime, unit_of_work
from utils.sql_queries import keep_sql

MAX_ROWS_FOR_MODEL = 1_000
MAX_RESULT_CHARS = 60_000  # about 15,000 tokens, which every later step reads again
MAX_CELL_CHARS = 500


@dataclass
class AnswerContext:
    """What the tools need to know about the question being answered."""

    runtime: Runtime
    user: User
    trace: Callable[[str], None]
    """Says what Fumbo is looking at."""
    read: set[UUID] = field(default_factory=set)
    """The tables the answer draws on so far."""
    looked_in: set[UUID] = field(default_factory=set)

    def look_in(self, table: DataTable) -> None:
        """Note that a table is read, and say so the first time."""
        self.read.add(table.id)
        if table.id not in self.looked_in:
            self.looked_in.add(table.id)
            self.trace(f"Looked in {table.title}")


# A plain alias: LangChain doesn't see through a `type` statement, and would offer the
# argument to the model instead of filling it in.
Call = ToolRuntime[AnswerContext, Any]


@tool
async def list_tables(runtime: Call) -> str:
    """List the data tables that can be asked about, with what each one holds."""
    context = runtime.context
    async with unit_of_work(context.runtime) as work:
        allowed = await allowed_tables(work.session, context.user)
    if not allowed:
        return "There are no tables this person can see."
    return as_data("\n".join(f"{t.name}: {t.title}. {t.description}" for t in allowed.values()))


@tool
async def describe_table(
    table: Annotated[str, Field(description="The table's name, as `list_tables` gives it.")],
    runtime: Call,
) -> str:
    """Describe a table's columns: their names, types and what they mean. Do this before SQL."""
    context = runtime.context
    async with unit_of_work(context.runtime) as work:
        allowed = await allowed_tables(work.session, context.user)
        found = next((t for t in allowed.values() if t.name == table), None)
        if found is None:
            return f"There isn't a table called {table}."
        described = await read_all_columns(work.session, allowed.values())
        [(count, _)] = (await count_rows(context.runtime, [found])).values()
    context.look_in(found)
    others = {id: TableFacts(*facts, row_count=0) for id, facts in described.items()}
    return as_data(describe(TableFacts(*described[found.id], count), others))


@tool
async def run_query(
    sql: Annotated[str, Field(description="One PostgreSQL SELECT over the tables listed.")],
    runtime: Call,
) -> str:
    """Read data with SQL. Only one SELECT is allowed, and nothing can be changed.

    At most 1,000 rows come back, so add up, average or filter in the SQL itself.
    """
    context = runtime.context
    try:
        async with unit_of_work(context.runtime) as work:
            allowed = await allowed_tables(work.session, context.user)
            kept = keep_sql(sql, await read_all_columns(work.session, allowed.values()))
            answer = await answer_sql(
                work.session, context.runtime, allowed, kept, limit=MAX_ROWS_FOR_MODEL
            )
    except ApiError as e:
        return e.message
    for table_id in kept.table_ids:
        context.look_in(allowed[table_id])
    lines, is_whole = _fitting(answer.result.rows)
    is_whole = is_whole and not answer.result.is_cut_short
    noun = "row" if len(lines) == 1 else "rows"
    context.trace(f"Read {len(lines)} {noun}{'' if is_whole else ', the first of more'}")
    told = as_data("\n".join([json.dumps(answer.names, ensure_ascii=False), *lines]))
    return told if is_whole else f"{told}\nThere is more. Only the first {len(lines)} are here."


def _fitting(rows: list[list[Any]]) -> tuple[list[str], bool]:
    """Write rows as lines of JSON until there's no room, and tell whether all of them fit."""
    lines: list[str] = []
    room = MAX_RESULT_CHARS
    for row in rows:
        cells = [value[:MAX_CELL_CHARS] if isinstance(value, str) else value for value in row]
        line = json.dumps(cells, ensure_ascii=False, default=lambda v: str(v)[:MAX_CELL_CHARS])
        room -= len(line)
        if room < 0:
            return lines, False
        lines.append(line)
    return lines, True


TOOLS = [list_tables, describe_table, run_query]
