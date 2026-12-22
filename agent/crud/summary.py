"""The summary kept with every finished run (architecture §5.9).

It is built from what the database recorded, the run's operations and the structure
journal, never from what the model said it did.
"""

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from sqlalchemy import select

from runtime import Work

# What happened to a table or column, by the journal's name for the change.
_TABLE_CHANGES = {
    "create_table": "created",
    "change_table": "changed",
    "remove_table": "removed",
}
_COLUMN_CHANGES = {
    "add_column": "created",
    "change_column": "changed",
    "remove_column": "removed",
}
_DECLINED = ("rejected", "timed_out", "cancelled", "failed")


def build_summary(work: Work, run_id: UUID, *, source_unchanged: bool = False) -> dict[str, Any]:
    """Summarise what a run changed.

    Args:
        work: The unit of work to read in.
        run_id: The run.
        source_unchanged: Whether the run stopped because its source hadn't changed.

    Returns:
        `source_unchanged`; `tables`, each with its title, what happened to it and
        its columns, and its rows inserted, updated, deleted and already stored;
        `revisions`, in rows applied, rejected and timed out; and `declined`, the
        operations that were proposed but not carried out.
    """
    tables: dict[str, dict[str, Any]] = {}
    revisions = {"applied": 0, "rejected": 0, "timed_out": 0}
    declined: list[dict[str, Any]] = []
    _add_structure_changes(work, run_id, tables)

    operations = work.tables.operations
    for row in work.connection.execute(
        select(operations).where(operations.c.run_id == run_id).order_by(operations.c.seq)
    ).mappings():
        preview, result = row["preview"] or {}, row["result"] or {}
        if preview.get("revision") and row["status"] in revisions:
            revisions[row["status"]] += preview["count"]
        if row["status"] in _DECLINED:
            declined.append(
                {
                    "operation_id": str(row["id"]),
                    "kind": row["kind"],
                    "status": row["status"],
                    "table": preview.get("table_title"),
                    "feedback": row["feedback"],
                }
            )
        if row["status"] == "applied" and row["kind"].endswith(("_row", "_rows")):
            entry = _entry(tables, result["table_id"])
            for count in ("inserted", "updated", "deleted", "already_stored"):
                entry[count] += result.get(count, 0)
    _add_titles(work, tables)
    return {
        "source_unchanged": source_unchanged,
        "tables": sorted(tables.values(), key=lambda table: str(table["title"])),
        "revisions": revisions,
        "declined": declined,
    }


def _entry(tables: dict[str, dict[str, Any]], table_id: str) -> dict[str, Any]:
    return tables.setdefault(
        table_id,
        {
            "table_id": table_id,
            "title": None,
            "change": None,
            "columns": [],
            "inserted": 0,
            "updated": 0,
            "deleted": 0,
            "already_stored": 0,
        },
    )


def _add_structure_changes(work: Work, run_id: UUID, tables: dict[str, dict[str, Any]]) -> None:
    changes, columns = work.tables.schema_changes, work.tables.data_columns
    rows = work.connection.execute(
        select(changes.c.table_id, changes.c.change, changes.c.column_id, columns.c.title)
        .join(columns, columns.c.id == changes.c.column_id, isouter=True)
        .where(changes.c.run_id == run_id, changes.c.reverted_by.is_(None))
        .order_by(changes.c.id)
    )
    outcomes: dict[tuple[str, UUID], dict[str, Any]] = {}
    for row in rows:
        table_id = str(row.table_id)
        entry = _entry(tables, table_id)
        if row.column_id is None:
            entry["change"] = _overall(entry["change"], _TABLE_CHANGES[row.change])
            continue
        outcome = outcomes.get((table_id, row.column_id))
        if outcome is None:
            outcome = outcomes[table_id, row.column_id] = {"title": row.title, "change": None}
            entry["columns"].append(outcome)
        outcome["change"] = _overall(outcome["change"], _COLUMN_CHANGES[row.change])


def _overall(before: str | None, now: str) -> str:
    """Combine two changes to one thing: created then changed is still created."""
    return "created" if before == "created" and now == "changed" else now


def _add_titles(work: Work, tables: dict[str, dict[str, Any]]) -> None:
    data_tables = work.tables.data_tables
    ids: Iterable[UUID] = map(UUID, tables)
    for row in work.connection.execute(
        select(data_tables.c.id, data_tables.c.title).where(data_tables.c.id.in_(list(ids)))
    ):
        tables[str(row.id)]["title"] = row.title
