"""Tracing a stored value to its run, its source and where in it (architecture §4.5)."""

import re
from datetime import datetime
from pathlib import PurePosixPath
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crud.access import AllowedTables, require_table
from crud.catalogue import read_columns
from dependencies import has_role
from errors import not_found
from models import (
    Approval,
    DataColumn,
    Operation,
    Rollback,
    RowChange,
    Run,
    SchemaChange,
    Source,
    Task,
    User,
)
from runtime import Runtime
from schema.approvals import PreviewSection
from schema.data import PendingRevision, ProvenanceOut, ProvenanceSource
from schema.runs import RunName, RunTask
from utils.reader import data_table, read_data

_RENAME_RE = re.compile(r'RENAME COLUMN "(\w+)" TO "(\w+)"')


async def read_provenance(
    session: AsyncSession,
    runtime: Runtime,
    user: User,
    allowed: AllowedTables,
    table_id: UUID,
    row_id: int,
    column_id: UUID,
) -> ProvenanceOut:
    """Say which run a value came from, what the run read, and where in that.

    The latest update of the value that no rollback reverted explains it. If there is none, the
    run that inserted the row does.

    Raises:
        ApiError: 404 if the user may not see the table, or there's no such row or column.
    """
    table = require_table(allowed, table_id)
    columns = await read_columns(session, table_id)
    column = next((c for c in columns if c.id == column_id), None)
    if column is None:
        raise not_found("That column")
    source = data_table(table, columns)
    rows = await read_data(
        runtime,
        select(source.c["_run_id"], source.c["_source_section"], source.c["_inserted_at"]).where(
            source.c["_row_id"] == row_id
        ),
    )
    if not rows:
        raise not_found("That row")
    run_id, section, stored_at = rows[0]
    change = await _latest_update(session, table_id, row_id, column)
    if change is not None:
        run_id, section, stored_at = change.run_id, change.source_section, change.changed_at
    run, task, read = (
        await session.execute(
            select(Run, Task, Source)
            .join(Task, Task.id == Run.task_id)
            .outerjoin(Source, Source.id == Run.source_id)
            .where(Run.id == run_id)
        )
    ).one()
    return ProvenanceOut(
        run=RunName(id=run.id, task=RunTask.of(task), number=run.number),
        stored_at=stored_at,
        source=_describe(read) if read else None,
        section=_section(read, section) if read else None,
        is_revised=change is not None and change.is_revision,
        pending_revision=await _pending_revision(session, table_id, row_id, column)
        if has_role(user, "admin")
        else None,
    )


def _describe(source: Source) -> ProvenanceSource:
    name = source.origin_uri
    return ProvenanceSource(
        kind=source.kind,
        name=PurePosixPath(name).name if source.kind == "file" else name,
        retrieved_at=source.retrieved_at,
    )


def _section(source: Source, index: int | None) -> PreviewSection | None:
    found = next((s for s in source.sections if s["index"] == index), None)
    return PreviewSection.model_validate(found) if found else None


async def _latest_update(
    session: AsyncSession, table_id: UUID, row_id: int, column: DataColumn
) -> RowChange | None:
    updates = await session.scalars(
        select(RowChange)
        .where(
            RowChange.table_id == table_id,
            RowChange.row_id == row_id,
            RowChange.kind == "update",
            RowChange.reverted_by.is_(None),
        )
        .order_by(RowChange.id.desc())
    )
    renames = None
    for update in updates:
        if renames is None:
            renames = await _read_renames(session, column.id)
        # The journal holds the names that columns had at the time.
        if _name_at(update.changed_at, column.name, renames) in (update.after or {}):
            return update
    return None


async def _read_renames(session: AsyncSession, column_id: UUID) -> list[tuple[datetime, str]]:
    """Return when a column's name changed and what it was until then, the latest first.

    A rollback that undid a rename changed the name too.
    """
    changes = await session.execute(
        select(SchemaChange, Rollback.finished_at)
        .outerjoin(Rollback, Rollback.id == SchemaChange.reverted_by)
        .where(SchemaChange.column_id == column_id, SchemaChange.change == "change_column")
    )
    renames = []
    for change, reverted_at in changes:
        found = _RENAME_RE.search(change.inverse_ddl)
        if found:
            given, before = found.groups()
            renames.append((change.applied_at, before))
            if reverted_at is not None:
                renames.append((reverted_at, given))
    return sorted(renames, reverse=True)


def _name_at(moment: datetime, name: str, renames: list[tuple[datetime, str]]) -> str:
    for changed_at, before in renames:
        if changed_at <= moment:
            break
        name = before
    return name


async def _pending_revision(
    session: AsyncSession, table_id: UUID, row_id: int, column: DataColumn
) -> PendingRevision | None:
    found = (
        await session.execute(
            select(Approval.id, Operation.preview["values"][column.name])
            .join(Approval, Approval.id == Operation.approval_id)
            .where(
                Approval.status == "pending",
                Operation.kind == "update_rows",
                Operation.status.in_(("proposed", "approved")),
                Operation.preview["table_id"].astext == str(table_id),
                Operation.preview["values"].has_key(column.name),
                Operation.target_rows.contains([{"row_id": row_id}]),
            )
            .order_by(Operation.id.desc())
            .limit(1)
        )
    ).first()
    return PendingRevision(approval_id=found[0], value=found[1]) if found else None
