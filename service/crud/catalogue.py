"""Finding extracted tables, and what each of them holds (spec 13)."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, func, literal, or_, select, text, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from crud.access import AllowedTables, require_table
from dependencies import has_role
from models import DataColumn, DataTable, Operation, Run, Task, User
from runtime import Runtime
from schema.catalogue import (
    ColumnOut,
    RelatedTable,
    TableOut,
    TableRef,
    TableSummary,
    TaskRef,
)
from utils.reader import read_data

COUNT_EXACTLY_UP_TO = 50_000  # rows; counting more on every visit would be slow

_ESTIMATES = text(
    "SELECT c.relname, c.reltuples FROM pg_catalog.pg_class AS c"
    " JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace"
    " WHERE n.nspname = 'data' AND c.relname = ANY(:names)"
)


# --- The catalogue -------------------------------------------------------------------------


async def search_tables(session: AsyncSession, allowed: AllowedTables, q: str) -> list[DataTable]:
    """Return the allowed tables that match, the best match first; all of them for no words."""
    words = q.strip()
    if not words:
        return list(allowed.values())
    query = func.websearch_to_tsquery("english", words)
    ids = await session.scalars(
        select(DataTable.id)
        .where(
            DataTable.id.in_(allowed),
            or_(
                DataTable.search_vector.bool_op("@@")(query),
                # For a word that isn't finished yet.
                DataTable.title.icontains(words, autoescape=True),
            ),
        )
        .order_by(func.ts_rank(DataTable.search_vector, query).desc(), DataTable.title)
    )
    return [allowed[table_id] for table_id in ids]


async def summarise_tables(
    session: AsyncSession, runtime: Runtime, user: User, tables: Sequence[DataTable]
) -> list[TableSummary]:
    """Describe tables with how much they hold, when that last changed, and what fills them."""
    ids = [table.id for table in tables]
    history = await read_history(session, ids)
    columns = dict(
        (
            await session.execute(
                select(DataColumn.table_id, func.count())
                .where(DataColumn.table_id.in_(ids), DataColumn.removed_at.is_(None))
                .group_by(DataColumn.table_id)
            )
        ).all()
    )
    counts = await count_rows(runtime, tables)
    summaries = []
    for table in tables:
        filled_by, changed_at = history.get(table.id, ({}, table.updated_at))
        count, is_estimate = counts[table.id]
        summaries.append(
            TableSummary(
                id=table.id,
                title=table.title,
                description=table.description,
                visibility=table.visibility if has_role(user, "admin") else None,
                filled_by=sorted(filled_by.values(), key=lambda task: task.name),
                column_count=columns.get(table.id, 0),
                row_count=count,
                row_count_is_estimate=is_estimate,
                last_changed_at=max(changed_at, table.updated_at),
            )
        )
    return summaries


async def read_history(
    session: AsyncSession, table_ids: Collection[UUID]
) -> dict[UUID, tuple[dict[UUID, TaskRef], datetime]]:
    """Return the tasks whose runs wrote rows to each table, and when one last did.

    Runs that only found what was already stored don't count, nor do those that were undone.
    """
    table_id = Operation.result["table_id"].astext
    written = sum(
        (
            func.coalesce(Operation.result[kind].astext.cast(BigInteger), 0)
            for kind in ("inserted", "updated", "deleted")
        ),
        start=literal(0),
    )
    rows = await session.execute(
        select(table_id, Task.id, Task.name, func.max(Operation.applied_at))
        .join(Run, Run.id == Operation.run_id)
        .join(Task, Task.id == Run.task_id)
        .where(
            table_id.in_([str(id) for id in table_ids]),
            Operation.status == "applied",
            Run.status != "rolled_back",
            written > 0,
        )
        .group_by(table_id, Task.id, Task.name)
    )
    history: dict[UUID, tuple[dict[UUID, TaskRef], datetime]] = {}
    for table, task_id, name, at in rows:
        tasks, latest = history.get(UUID(table), ({}, at))
        tasks[task_id] = TaskRef(id=task_id, name=name)
        history[UUID(table)] = (tasks, max(latest, at))
    return history


async def count_rows(
    runtime: Runtime, tables: Iterable[DataTable]
) -> Mapping[UUID, tuple[int, bool]]:
    """Return how many rows each table has, and whether that is only an estimate.

    PostgreSQL's own estimate stands in for a count that would take long.
    """
    by_name = {table.name: table.id for table in tables}
    if not by_name:
        return {}
    counts: dict[UUID, tuple[int, bool]] = {}
    small = []
    found = await read_data(runtime, _ESTIMATES, {"names": list(by_name)})
    estimates = {name: int(rows) for name, rows in found}  # -1 if PostgreSQL hasn't looked yet
    for name, table_id in by_name.items():
        estimate = estimates.get(name, 0)
        if estimate > COUNT_EXACTLY_UP_TO:
            counts[table_id] = (estimate, True)
        elif name in estimates:
            small.append(name)
        else:
            counts[table_id] = (0, False)  # the agent is changing it at this moment
    if small:
        counting = union_all(
            *(
                select(literal(name), func.count()).select_from(text(f'"data"."{name}"'))
                for name in small
            )
        )
        counts |= {by_name[name]: (n, False) for name, n in await read_data(runtime, counting)}
    return counts


# --- One table -----------------------------------------------------------------------------


async def read_columns(session: AsyncSession, table_id: UUID) -> list[DataColumn]:
    """Return a table's columns in order."""
    return list(
        await session.scalars(
            select(DataColumn)
            .where(DataColumn.table_id == table_id, DataColumn.removed_at.is_(None))
            .order_by(DataColumn.ordinal)
        )
    )


async def read_all_columns(
    session: AsyncSession, tables: Iterable[DataTable]
) -> dict[UUID, tuple[DataTable, list[DataColumn]]]:
    """Return tables by ID, each with its columns in order."""
    described: dict[UUID, tuple[DataTable, list[DataColumn]]] = {t.id: (t, []) for t in tables}
    for column in await session.scalars(
        select(DataColumn)
        .where(DataColumn.table_id.in_(described), DataColumn.removed_at.is_(None))
        .order_by(DataColumn.ordinal)
    ):
        described[column.table_id][1].append(column)
    return described


async def describe_columns(
    session: AsyncSession, allowed: AllowedTables, columns: Sequence[DataColumn]
) -> list[ColumnOut]:
    """Describe columns, naming only the tables they refer to that the reader may see."""
    keys = {c.references_column_id for c in columns if c.references_column_id is not None}
    owners = dict(
        (
            await session.execute(
                select(DataColumn.id, DataColumn.table_id).where(DataColumn.id.in_(keys))
            )
        ).all()
    )
    described = []
    for column in columns:
        refers_to = None
        if column.references_column_id is not None:
            target = allowed.get(owners[column.references_column_id])
            refers_to = TableRef(id=target.id, title=target.title) if target else None
        described.append(ColumnOut.of(column, refers_to))
    return described


async def read_table(
    session: AsyncSession, runtime: Runtime, user: User, allowed: AllowedTables, table_id: UUID
) -> TableOut:
    """Return a table with its columns and related tables.

    Raises:
        ApiError: 404 if the user may not see it, or there's no such table.
    """
    table = require_table(allowed, table_id)
    [summary] = await summarise_tables(session, runtime, user, [table])
    columns = await describe_columns(session, allowed, await read_columns(session, table_id))
    return TableOut(
        **dict(summary), columns=columns, related=await read_related(session, allowed, table_id)
    )


async def read_related(
    session: AsyncSession, allowed: AllowedTables, table_id: UUID
) -> list[RelatedTable]:
    """Return the allowed tables that a table refers to, then those that refer to it."""
    column, key = DataColumn, DataColumn.__table__.alias("key")
    links = await session.execute(
        select(column.table_id, key.c.table_id, column.title)
        .join(key, key.c.id == column.references_column_id)
        .where(
            column.removed_at.is_(None),
            or_(column.table_id == table_id, key.c.table_id == table_id),
        )
    )
    related = []
    for holder, target, title in links:
        other = allowed.get(target if holder == table_id else holder)
        if other is not None and other.id != table_id:
            related.append(
                RelatedTable(
                    id=other.id,
                    title=other.title,
                    description=other.description,
                    direction="refers_to" if holder == table_id else "referred_by",
                    column_title=title,
                )
            )
    return sorted(related, key=lambda r: (r.direction == "referred_by", r.title, r.column_title))
