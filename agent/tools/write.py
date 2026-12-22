"""Storing rows."""

from typing import Annotated, Any
from uuid import UUID

from langchain.tools import tool
from pydantic import Field

from crud import rows as row_store
from crud.operations import OperationKind
from runtime import Work
from tools.calls import Call, write_rows_once

MAX_ROWS_PER_CALL = 1_000

SourceSectionArg = Annotated[
    int, Field(description="The number of the source section these values came from.")
]


@tool
def insert_row(
    table: str, row: dict[str, Any], source_section: SourceSectionArg, runtime: Call
) -> str:
    """Store one row, as {column: value}.

    It answers like `insert_rows`, which is the better choice for more than one row.
    """
    return _insert(runtime, "insert_row", table, [row], source_section)


@tool
def insert_rows(
    table: str,
    rows: Annotated[list[dict[str, Any]], Field(min_length=1, max_length=MAX_ROWS_PER_CALL)],
    source_section: SourceSectionArg,
    runtime: Call,
) -> str:
    """Store rows of one table, each as {column: value}.

    Rows whose key is already stored are skipped, so there is no need to look for
    duplicates first. The answer counts the rows `inserted` and `already_stored`, and
    lists `revisions`: stored values that differ from yours, which were not changed.
    If any row is wrong, none is stored and the error says why.
    """
    return _insert(runtime, "insert_rows", table, rows, source_section)


def _insert(
    call: Call, kind: OperationKind, table: str, rows: list[dict[str, Any]], section: int
) -> str:
    context = call.context

    def _write(work: Work, _: UUID) -> dict[str, Any]:
        done = row_store.insert_rows(
            work, context.run_id, table, rows, section=section, sections=context.sections
        )
        return {
            "table_id": str(done.table_id),
            "table": table,
            "inserted": done.inserted,
            "already_stored": done.already_stored,
            "revisions": done.revisions,
        }

    return write_rows_once(call, kind, _write)
