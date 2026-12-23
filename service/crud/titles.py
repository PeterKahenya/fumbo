"""The readable names of what the agent stored under its own (spec 8)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import DataColumn, DataTable
from schema.runs import TableTitles


async def read_titles(session: AsyncSession) -> dict[str, TableTitles]:
    """Return every table's readable names by stored name, removed ones too.

    Columns are in the order of their table.
    """
    # A name can be used again after a removal; the newest use of it comes last and wins.
    titles: dict[str, TableTitles] = {}
    names: dict[UUID, str] = {}
    for table_id, name, title in await session.execute(
        select(DataTable.id, DataTable.name, DataTable.title).order_by(
            DataTable.removed_at.asc().nulls_last()
        )
    ):
        titles[name] = TableTitles(title=title, columns={})
        names[table_id] = name
    for table_id, name, title in await session.execute(
        select(DataColumn.table_id, DataColumn.name, DataColumn.title).order_by(
            DataColumn.removed_at.asc().nulls_last(), DataColumn.ordinal
        )
    ):
        titles[names[table_id]].columns[name] = title
    return titles


def in_words(name: str) -> str:
    """Return a stored name as words, for one whose readable name is no longer known."""
    return name.replace("_", " ").capitalize()
