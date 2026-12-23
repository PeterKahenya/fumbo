"""The change journal: every structure change, with what undoes it (architecture §4.2)."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import insert

from runtime import Work


@dataclass(frozen=True)
class SchemaChangeEntry:
    """One applied structure change, as the journal records it."""

    run_id: UUID
    operation_id: UUID | None
    table_id: UUID
    column_id: UUID | None
    change: str
    patch: list[dict[str, Any]]
    inverse_patch: list[dict[str, Any]]
    ddl: str
    inverse_ddl: str
    archive_ref: str | None


def record_schema_change(work: Work, entry: SchemaChangeEntry) -> int:
    """Journal a structure change in the transaction that made it, and return its id."""
    changes = work.tables.schema_changes
    change_id: int = work.connection.scalar(
        insert(changes)
        .values(
            run_id=entry.run_id,
            operation_id=entry.operation_id,
            table_id=entry.table_id,
            column_id=entry.column_id,
            change=entry.change,
            patch=entry.patch,
            inverse_patch=entry.inverse_patch,
            ddl=entry.ddl,
            inverse_ddl=entry.inverse_ddl,
            archive_ref=entry.archive_ref,
            applied_at=work.changed_at,
        )
        .returning(changes.c.id)
    )
    return change_id
