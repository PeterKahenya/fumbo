"""What runs changed, counted from their operations and the change journal."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models import DataColumn, Operation, Run, SchemaChange, Task
from schema.catalogue import ColumnOrigin, StructureChange, TableHistory, TableRun
from schema.runs import RunChanges, RunName, RunTask

TABLE_ID = Operation.result["table_id"].astext
"""The table an operation wrote to."""


def count_of(kind: str) -> ColumnElement[int]:
    """Return how many rows a group of operations `inserted`, `updated` and so on."""
    return func.coalesce(func.sum(Operation.result[kind].astext.cast(BigInteger)), 0).label(kind)


async def count_changes(session: AsyncSession, run_ids: Collection[UUID]) -> dict[UUID, RunChanges]:
    """Return what each run changed. One that changed nothing is left out."""
    structure = dict(
        (
            await session.execute(
                select(SchemaChange.run_id, func.count())
                .where(SchemaChange.run_id.in_(run_ids))
                .group_by(SchemaChange.run_id)
            )
        ).all()
    )
    changes = {run_id: RunChanges(structure=count) for run_id, count in structure.items()}
    for run_id, inserted, updated, deleted, already_stored in await session.execute(
        select(
            Operation.run_id,
            count_of("inserted"),
            count_of("updated"),
            count_of("deleted"),
            count_of("already_stored"),
        )
        .where(Operation.run_id.in_(run_ids), Operation.status == "applied")
        .group_by(Operation.run_id)
    ):
        changes[run_id] = RunChanges(
            inserted=inserted,
            updated=updated,
            deleted=deleted,
            already_stored=already_stored,
            structure=structure.get(run_id, 0),
        )
    return changes


async def read_table_history(session: AsyncSession, table_id: UUID) -> TableHistory:
    """Return what each run did to a table, newest first, and which run added each column."""
    structure: dict[UUID, list[StructureChange]] = {}
    moments: dict[UUID, datetime] = {}
    for run_id, kind, title, at in await session.execute(
        select(SchemaChange.run_id, SchemaChange.change, DataColumn.title, SchemaChange.applied_at)
        .outerjoin(DataColumn, DataColumn.id == SchemaChange.column_id)
        .where(SchemaChange.table_id == table_id)
        .order_by(SchemaChange.id)
    ):
        structure.setdefault(run_id, []).append(StructureChange(kind=kind, column_title=title))
        moments[run_id] = at
    counts: dict[UUID, dict[str, int]] = {}
    for run_id, at, inserted, updated, deleted in await session.execute(
        select(
            Operation.run_id,
            func.coalesce(func.max(Operation.applied_at), func.max(Operation.created_at)),
            count_of("inserted"),
            count_of("updated"),
            count_of("deleted"),
        )
        .where(str(table_id) == TABLE_ID, Operation.status == "applied")
        .group_by(Operation.run_id)
    ):
        if run_id in structure or inserted + updated + deleted:
            counts[run_id] = {"inserted": inserted, "updated": updated, "deleted": deleted}
            moments[run_id] = max(at, moments.get(run_id, at))
    columns = list(
        await session.scalars(
            select(DataColumn)
            .where(DataColumn.table_id == table_id, DataColumn.removed_at.is_(None))
            .order_by(DataColumn.ordinal)
        )
    )
    creators = {c.created_by_run_id for c in columns if c.created_by_run_id is not None}
    names = {
        run.id: (RunName(id=run.id, task=RunTask.of(task), number=run.number), run)
        for run, task in await session.execute(
            select(Run, Task)
            .join(Task, Task.id == Run.task_id)
            .where(Run.id.in_(moments.keys() | creators))
        )
    }
    return TableHistory(
        runs=[
            TableRun(
                run=names[run_id][0],
                at=moments[run_id],
                changes=structure.get(run_id, []),
                is_undone=names[run_id][1].status == "rolled_back",
                **counts.get(run_id, {}),
            )
            for run_id in sorted(moments, key=lambda id: moments[id], reverse=True)
        ],
        columns=[
            ColumnOrigin(
                column_id=column.id,
                run=names[column.created_by_run_id][0],
                at=names[column.created_by_run_id][1].queued_at,
            )
            for column in columns
            if column.created_by_run_id is not None
        ],
    )
