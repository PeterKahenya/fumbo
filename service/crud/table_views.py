"""Each user's own view of a table, which starts from what Fumbo suggests (spec 13, §6.4)."""

import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from assistant.describe import TableFacts
from assistant.layout import (
    LAYOUT_TIMEOUT_SECONDS,
    raw_rows,
    rule_based_layout,
    series_of,
    suggest_layout,
)
from crud.access import AllowedTables, every_table, require_table
from crud.catalogue import count_rows, read_all_columns, read_columns, read_related
from crud.dashboards import add_widgets
from errors import ApiError
from models import Dashboard, DataTable, Rollback, SchemaChange, User
from runtime import Runtime
from schema.widgets import Query, Selected, WidgetDraft, arrange, tables_of
from utils.query_builder import build_query, check_spec
from utils.reader import data_table, read_data

logger = logging.getLogger(__name__)

SAMPLE_ROWS = 5
MAX_RELATED = 6  # more would crowd the table itself out of the prompt
_LOCK_SECONDS = LAYOUT_TIMEOUT_SECONDS + 15


class SuggestedLayout(BaseModel):
    """The widgets kept in `data_tables.suggested_layout`, for whoever opens the table next."""

    widgets: list[WidgetDraft]


async def open_view(
    session: AsyncSession, runtime: Runtime, user: User, allowed: AllowedTables, table_id: UUID
) -> Dashboard:
    """Return a user's own view of a table, made from Fumbo's suggestion the first time.

    The transaction is committed before the model is asked, so that no database connection
    waits for it.

    Raises:
        ApiError: 404 if the user may not see the table, or there's no such table.
    """
    table = require_table(allowed, table_id)
    saved = await _find_view(session, user, table_id)
    if saved is not None:
        return saved
    drafts = await _read_suggestion(session, table_id)
    if drafts is None:
        drafts = await _suggest(session, runtime, table)
    drafts = await _usable(session, allowed, drafts)
    dashboard_id = await session.scalar(
        insert(Dashboard)
        .values(owner_id=user.id, data_table_id=table_id, title=table.title)
        .on_conflict_do_nothing()  # opened twice at once: the first one is kept
        .returning(Dashboard.id)
    )
    if dashboard_id is not None:
        places = arrange(draft.spec for draft in drafts)
        widgets = list(zip(drafts, places, strict=True))
        await add_widgets(session, dashboard_id, widgets, "ai_layout")
    view = await _find_view(session, user, table_id)
    if view is None:
        raise ApiError(409, "changed", "That has just been changed. Try again.")
    return view


async def _find_view(session: AsyncSession, user: User, table_id: UUID) -> Dashboard | None:
    return await session.scalar(
        select(Dashboard).where(
            Dashboard.owner_id == user.id,
            Dashboard.data_table_id == table_id,
            Dashboard.scope == "personal",
        )
    )


async def _read_suggestion(session: AsyncSession, table_id: UUID) -> list[WidgetDraft] | None:
    """Return the kept suggestion, unless the table's structure has changed since."""
    layout, suggested_at = (
        await session.execute(
            select(DataTable.suggested_layout, DataTable.suggested_layout_at).where(
                DataTable.id == table_id
            )
        )
    ).one()
    # Undoing a change changes the structure too.
    changed_at = await session.scalar(
        select(func.max(func.greatest(SchemaChange.applied_at, Rollback.finished_at)))
        .outerjoin(Rollback, Rollback.id == SchemaChange.reverted_by)
        .where(SchemaChange.table_id == table_id)
    )
    if layout is None or (changed_at is not None and changed_at >= suggested_at):
        return None
    try:
        return SuggestedLayout.model_validate(layout).widgets
    except ValidationError:
        logger.exception("The layout kept for table %s can't be read", table_id)
        return None


async def _suggest(session: AsyncSession, runtime: Runtime, table: DataTable) -> list[WidgetDraft]:
    """Ask the model for a layout and keep it for others, or fall back on rules."""
    await session.commit()
    name = f"{runtime.redis_prefix}:layout:{table.id}"
    try:
        async with runtime.redis.lock(name, timeout=_LOCK_SECONDS, blocking_timeout=_LOCK_SECONDS):
            kept = await _read_suggestion(session, table.id)  # by whoever had the lock before
            if kept is not None:
                return kept
            subject, related, samples = await _gather(session, runtime, table)
            asked_at = datetime.now(UTC)
            await session.commit()
            drafts = await suggest_layout(runtime.assistant, subject, related, samples)
            if drafts:
                drafts.append(raw_rows(subject))
                await _keep(session, table.id, drafts, asked_at)
                return drafts
    except RedisError:
        logger.exception("Couldn't take turns to suggest a layout for table %s", table.id)
    subject = await _read_facts(session, runtime, table)
    values = await _common_values(runtime, subject)
    return [*rule_based_layout(subject, values), raw_rows(subject)]


async def _keep(
    session: AsyncSession, table_id: UUID, drafts: list[WidgetDraft], asked_at: datetime
) -> None:
    await session.execute(
        update(DataTable)
        .where(DataTable.id == table_id)
        .values(
            suggested_layout=SuggestedLayout(widgets=drafts).model_dump(mode="json"),
            suggested_layout_at=asked_at,  # a change made while the model thought is newer
            updated_at=DataTable.updated_at,  # says when the table itself changed
        )
    )
    await session.commit()


async def _gather(
    session: AsyncSession, runtime: Runtime, table: DataTable
) -> tuple[TableFacts, dict[UUID, TableFacts], Sequence[Mapping[str, Any]]]:
    tables = await every_table(session)
    subject = await _read_facts(session, runtime, table)
    ids = dict.fromkeys(other.id for other in await read_related(session, tables, table.id))
    related = {
        id: await _read_facts(session, runtime, tables[id]) for id in list(ids)[:MAX_RELATED]
    }
    source = data_table(table, subject.columns)
    columns = [source.c[column.name] for column in subject.columns]
    rows = await read_data(
        runtime, select(*columns).order_by(source.c["_row_id"].desc()).limit(SAMPLE_ROWS)
    )
    names = [column.name for column in subject.columns]
    return subject, related, [dict(zip(names, row, strict=True)) for row in rows]


async def _read_facts(session: AsyncSession, runtime: Runtime, table: DataTable) -> TableFacts:
    [(count, _)] = (await count_rows(runtime, [table])).values()
    return TableFacts(table, await read_columns(session, table.id), count)


async def _common_values(runtime: Runtime, subject: TableFacts) -> list[Any]:
    series = series_of(subject.columns)
    if series is None:
        return []
    query = Query.model_validate(
        {
            "table_id": subject.table.id,
            "select": [Selected(column_id=series.id), Selected(agg="count")],
            "order_by": [{"position": 1, "descending": True}],
            "limit": 10,
        }
    )
    built = build_query(subject.table, subject.columns, query)
    return [row[0] for row in await read_data(runtime, built.statement)]


async def _usable(
    session: AsyncSession, allowed: AllowedTables, drafts: list[WidgetDraft]
) -> list[WidgetDraft]:
    """Keep the widgets that tell the user only of tables they may see, and that still fit."""
    tables = await every_table(session)
    hidden = [table.title.lower() for id, table in tables.items() if id not in allowed]
    read = set[UUID]().union(*(tables_of(draft.spec) for draft in drafts)) & allowed.keys()
    described = await read_all_columns(session, [allowed[id] for id in read])
    usable = []
    for draft in drafts:
        try:
            check_spec(draft.spec, described)
        except ApiError:
            continue
        # A model that was told of a related table can name it in the title of another's chart.
        own = " ".join(allowed[id].title.lower() for id in tables_of(draft.spec))
        if not any(name in draft.title.lower() and name not in own for name in hidden):
            usable.append(draft)
    return usable
