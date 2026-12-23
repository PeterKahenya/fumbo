"""Who sees which extracted tables (architecture §6.3)."""

from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy import Select, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from dependencies import has_role
from errors import ApiError, invalid, not_found
from models import DataTable, TableGrant, User
from models.settings import TableVisibility
from schema.access import ExplorerAccess

type AllowedTables = Mapping[UUID, DataTable]
"""The tables someone may see, by id. Everything that returns extracted data starts here."""


async def allowed_tables(session: AsyncSession, user: User) -> AllowedTables:
    """Return the tables a user may see. This is the only place that decides it.

    Admins see every table there is. Explorers see those open to all of them, and those they
    were given. Nobody sees a removed one.
    """
    query = _live_tables()
    if not has_role(user, "admin"):
        granted = select(TableGrant.table_id).where(TableGrant.user_id == user.id)
        query = query.where(or_(DataTable.visibility == "all", DataTable.id.in_(granted)))
    return {table.id: table for table in await session.scalars(query)}


async def every_table(session: AsyncSession) -> AllowedTables:
    """Return every table there is, for what isn't shown to anyone as it is."""
    return {table.id: table for table in await session.scalars(_live_tables())}


def _live_tables() -> Select[DataTable]:
    return (
        select(DataTable)
        .where(DataTable.removed_at.is_(None))
        .options(defer(DataTable.search_vector), defer(DataTable.suggested_layout))
        .order_by(DataTable.title, DataTable.id)
    )


def require_table(allowed: AllowedTables, table_id: UUID) -> DataTable:
    """Return a table the user may see.

    Raises:
        ApiError: 404 if they may not, or if there's no such table. The two look the same.
    """
    table = allowed.get(table_id)
    if table is None:
        raise not_found("That table")
    return table


async def change_visibility(
    session: AsyncSession, table: DataTable, visibility: TableVisibility
) -> None:
    """Open a table to every explorer, or keep it to those who are given access."""
    await session.execute(
        update(DataTable)
        .where(DataTable.id == table.id)
        # `updated_at` says when the table itself changed, so this leaves it alone.
        .values(visibility=visibility, updated_at=DataTable.updated_at)
    )


async def list_explorers(session: AsyncSession) -> list[ExplorerAccess]:
    """Return every active explorer with the tables they were given, by email."""
    explorers = await session.scalars(
        select(User).where(User.role == "explorer", User.is_active).order_by(User.email)
    )
    granted: dict[UUID, list[UUID]] = {}
    for user_id, table_id in await session.execute(_live_grants()):
        granted.setdefault(user_id, []).append(table_id)
    return [_describe(user, granted.get(user.id, [])) for user in explorers]


async def read_access(session: AsyncSession, user_id: UUID) -> ExplorerAccess:
    """Return the tables an explorer was given.

    Raises:
        ApiError: 404 if there's no such user, or 422 if they aren't an explorer.
    """
    user = await _get_explorer(session, user_id)
    grants = await session.execute(_live_grants().where(TableGrant.user_id == user_id))
    return _describe(user, [table_id for _, table_id in grants])


def _describe(user: User, table_ids: list[UUID]) -> ExplorerAccess:
    return ExplorerAccess(id=user.id, name=user.display_name, email=user.email, table_ids=table_ids)


async def replace_access(
    session: AsyncSession, user_id: UUID, table_ids: Collection[UUID], granted_by: UUID
) -> None:
    """Give an explorer exactly these tables, besides those open to every explorer.

    A grant to a table that was removed is left alone: rolling the removal back brings the
    table back, and who could see it.

    Raises:
        ApiError: 404 if there's no such user, or 422 if they aren't an explorer or a table
            doesn't exist.
    """
    await _get_explorer(session, user_id, lock=True)  # two changes at once would mix
    live = set(await session.scalars(select(DataTable.id).where(DataTable.removed_at.is_(None))))
    wanted = set(table_ids)
    if wanted - live:
        raise invalid({"table_ids": "One of these tables doesn't exist any more."})
    had = {
        table_id
        for _, table_id in await session.execute(
            _live_grants().where(TableGrant.user_id == user_id)
        )
    }
    await session.execute(
        delete(TableGrant).where(
            TableGrant.user_id == user_id, TableGrant.table_id.in_(had - wanted)
        )
    )
    session.add_all(
        TableGrant(user_id=user_id, table_id=table_id, granted_by=granted_by)
        for table_id in wanted - had
    )
    await session.flush()


def _live_grants() -> Select[UUID, UUID]:
    return (
        select(TableGrant.user_id, TableGrant.table_id)
        .join(DataTable, DataTable.id == TableGrant.table_id)
        .where(DataTable.removed_at.is_(None))
        .order_by(DataTable.title)
    )


async def _get_explorer(session: AsyncSession, user_id: UUID, *, lock: bool = False) -> User:
    user = await session.get(User, user_id, with_for_update=lock)
    if user is None:
        raise not_found("That user")
    if user.role != "explorer":
        raise ApiError(
            422, "not_an_explorer", "Admins already see every table, so they can't be given any."
        )
    return user
