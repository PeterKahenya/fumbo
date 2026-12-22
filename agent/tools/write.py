"""Storing rows."""

from typing import Annotated, Any
from uuid import UUID

from langchain.tools import tool
from pydantic import Field

from crud import rows as row_store
from crud.operations import OperationKind
from crud.previews import frozen_preview
from crud.rows import RowFilter
from runtime import Work
from tools.calls import Call, ReasonArg, SourceSectionArg, write_rows_once

MAX_ROWS_PER_CALL = 1_000
MAX_REVISIONS_LISTED = 100  # each is an entry of its own, and the answer goes to the model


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
    lists `revisions`: stored values that differ from yours, which were not changed. It
    lists the first 100 of the `revisions_found`.
    If any row is wrong, none is stored and the error says why.
    """
    return _insert(runtime, "insert_rows", table, rows, source_section)


@tool
def update_rows(
    table: str,
    filters: Annotated[
        list[RowFilter], Field(description="Conditions that must all hold; at least one.")
    ],
    values: Annotated[dict[str, Any], Field(description="The new values, as {column: value}.")],
    is_revision: Annotated[
        bool,
        Field(
            description=(
                "True when the source publishes a new figure for something already stored."
            )
        ),
    ],
    reason: ReasonArg,
    source_section: SourceSectionArg,
    runtime: Call,
) -> str:
    """Change values in stored rows. An admin must approve it first.

    Every matching row gets the same `values`. Key columns can't be changed. The rows
    are fixed when you propose the change: rows added later are never touched.
    """

    def _write(work: Work, operation_id: UUID) -> dict[str, Any]:
        preview = frozen_preview(work, operation_id)
        count = row_store.apply_update(
            work, runtime.context.run_id, preview, operation_id=operation_id
        )
        return {"table_id": str(preview.table_id), "table": table, "updated": count}

    return write_rows_once(runtime, "update_rows", _write)


@tool
def delete_rows(
    table: str,
    filters: Annotated[
        list[RowFilter], Field(description="Conditions that must all hold; at least one.")
    ],
    reason: ReasonArg,
    source_section: SourceSectionArg,
    runtime: Call,
) -> str:
    """Delete stored rows. An admin must approve it first.

    The rows are fixed when you propose the change: rows added later are never touched.
    """

    def _write(work: Work, operation_id: UUID) -> dict[str, Any]:
        preview = frozen_preview(work, operation_id)
        count = row_store.apply_delete(
            work, runtime.context.run_id, preview, operation_id=operation_id
        )
        return {"table_id": str(preview.table_id), "table": table, "deleted": count}

    return write_rows_once(runtime, "delete_rows", _write)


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
            "revisions": done.revisions[:MAX_REVISIONS_LISTED],
            "revisions_found": len(done.revisions),
        }

    return write_rows_once(call, kind, _write)
