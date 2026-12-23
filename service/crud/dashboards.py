"""Dashboards: whose they are, and what each reader sees of them (spec 13, architecture §6.2)."""

from calendar import monthrange
from collections.abc import Sequence
from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import Select, and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from crud.access import AllowedTables, require_table
from crud.catalogue import read_all_columns
from crud.data import answer_query, answer_sql
from dependencies import has_role
from errors import ApiError, invalid, not_found
from models import Dashboard, SystemSettings, User, Widget, WidgetTable
from models.dashboards import TimeRange, WidgetOrigin
from runtime import Runtime
from schema.dashboards import (
    DashboardChange,
    DashboardOut,
    DashboardSummary,
    NewWidget,
    WidgetChange,
    WidgetOut,
)
from schema.widgets import (
    WIDGET_SPECS,
    Place,
    QueryResult,
    SqlQuery,
    WidgetDraft,
    WidgetSpec,
    arrange,
    query_of,
    tables_of,
)
from utils.clock import today
from utils.query_builder import check_spec

MAX_DASHBOARDS = 100
MAX_WIDGETS = 60  # on one dashboard; each runs a query when it's opened

_RANGE_MONTHS: dict[TimeRange, int] = {"1m": 1, "3m": 3, "6m": 6, "1y": 12, "2y": 24}


# --- Finding them --------------------------------------------------------------------------


async def list_dashboards(
    session: AsyncSession, user: User, allowed: AllowedTables, *, containing: str = ""
) -> list[DashboardSummary]:
    """Return the user's own dashboards, then the shared ones, by title.

    The user's view of a table they can't see any more is left out, as its title is the
    table's.

    Args:
        session: The database session.
        user: The reader.
        allowed: The tables they may see.
        containing: Only dashboards with this in their title.
    """
    rows = await session.execute(
        select(Dashboard, User)
        .join(User, User.id == Dashboard.owner_id)
        .where(
            or_(
                Dashboard.scope == "shared",
                and_(
                    Dashboard.owner_id == user.id,
                    or_(Dashboard.data_table_id.is_(None), Dashboard.data_table_id.in_(allowed)),
                ),
            ),
            Dashboard.title.icontains(containing, autoescape=True),
        )
        .order_by(Dashboard.scope, Dashboard.title, Dashboard.id)
    )
    found = rows.all()
    counts = await _count_widgets(session, allowed, [dashboard.id for dashboard, _ in found])
    return [
        _summarise(dashboard, owner, *counts.get(dashboard.id, (0, 0)))
        for dashboard, owner in found
    ]


async def _count_widgets(
    session: AsyncSession, allowed: AllowedTables, dashboard_ids: Sequence[UUID]
) -> dict[UUID, tuple[int, int]]:
    """Return how many widgets of each dashboard the reader sees, and how many were pinned."""
    pinned = func.count().filter(Widget.origin == "pinned_answer")
    rows = await session.execute(
        select(Widget.dashboard_id, func.count(), pinned)
        .where(Widget.dashboard_id.in_(dashboard_ids), Widget.id.not_in(_hidden_from(allowed)))
        .group_by(Widget.dashboard_id)
    )
    return {dashboard_id: (count, of_answers) for dashboard_id, count, of_answers in rows}


def _hidden_from(allowed: AllowedTables) -> Select[UUID]:
    """Select the widgets that read a table the reader can't see."""
    return select(WidgetTable.widget_id).where(WidgetTable.table_id.not_in(allowed))


async def get_dashboard(
    session: AsyncSession,
    user: User,
    allowed: AllowedTables,
    dashboard_id: UUID,
    *,
    for_change: bool = False,
) -> Dashboard:
    """Return a dashboard the user may see.

    Args:
        session: The database session.
        user: Who asks.
        allowed: The tables they may see.
        dashboard_id: The dashboard.
        for_change: Whether to lock it until the transaction ends.

    Raises:
        ApiError: 404 if it's someone else's own, even for an admin, or there's no such
            dashboard. 403 if it's to be changed, and the user may only see it.
    """
    dashboard = await session.get(Dashboard, dashboard_id, with_for_update=for_change or None)
    if dashboard is None or (
        dashboard.scope == "personal"
        and (
            dashboard.owner_id != user.id
            or (dashboard.data_table_id is not None and dashboard.data_table_id not in allowed)
        )
    ):
        raise not_found("That dashboard")
    if for_change and not can_edit(user, dashboard):
        raise ApiError(403, "not_allowed", "Only admins can change a shared dashboard.")
    return dashboard


async def require_shared(session: AsyncSession, dashboard_id: UUID) -> None:
    """Check that a dashboard is shared, and keep it so until the transaction ends.

    Raises:
        ApiError: 422 for `home_dashboard_id` if it isn't.
    """
    dashboard = await session.get(Dashboard, dashboard_id, with_for_update={"read": True})
    if dashboard is None or dashboard.scope != "shared":
        raise invalid({"home_dashboard_id": "Choose a dashboard that is shared with everyone."})


def can_edit(user: User, dashboard: Dashboard) -> bool:
    """Tell whether a user who can see a dashboard may change it."""
    if dashboard.scope == "shared":
        return has_role(user, "admin")
    return dashboard.owner_id == user.id


async def describe_dashboard(
    session: AsyncSession, user: User, allowed: AllowedTables, dashboard: Dashboard
) -> DashboardOut:
    """Return a dashboard with the widgets the user may see."""
    owner = await session.get_one(User, dashboard.owner_id)
    widgets = await visible_widgets(session, allowed, dashboard.id)
    pinned = sum(widget.origin == "pinned_answer" for widget in widgets)
    total = await session.scalar(
        select(func.count()).select_from(Widget).where(Widget.dashboard_id == dashboard.id)
    )
    return DashboardOut(
        **dict(_summarise(dashboard, owner, len(widgets), pinned)),
        time_range=dashboard.time_range,
        can_edit=can_edit(user, dashboard),
        widgets=[WidgetOut.model_validate(widget) for widget in widgets],
        hidden_widget_count=(total or 0) - len(widgets),
    )


def _summarise(
    dashboard: Dashboard, owner: User, widget_count: int, pinned_count: int
) -> DashboardSummary:
    return DashboardSummary(
        id=dashboard.id,
        title=dashboard.title,
        scope=dashboard.scope,
        author=owner.display_name,
        table_id=dashboard.data_table_id,
        is_default=dashboard.is_default,
        updated_at=dashboard.updated_at,
        widget_count=widget_count,
        pinned_count=pinned_count,
    )


# --- Changing them -------------------------------------------------------------------------


async def create_dashboard(
    session: AsyncSession, user: User, title: str, *, is_default: bool = False
) -> Dashboard:
    """Make an empty dashboard of the user's own.

    Raises:
        ApiError: 409 if they have too many.
    """
    count = await session.scalar(
        select(func.count()).select_from(Dashboard).where(Dashboard.owner_id == user.id)
    )
    if (count or 0) >= MAX_DASHBOARDS:
        raise ApiError(409, "too_many", "You have too many dashboards. Delete one first.")
    dashboard = Dashboard(owner_id=user.id, title=title, is_default=is_default)
    session.add(dashboard)
    await session.flush()
    return dashboard


async def get_default(session: AsyncSession, user: User, allowed: AllowedTables) -> Dashboard:
    """Return the dashboard a user's pinned answers go to, locked. The first pin makes it.

    If it's their view of a table they can't see any more, they get a new one.
    """
    # Two pins at once would each make one. This lets other rows go on referring to the user.
    await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    dashboard = await session.scalar(
        select(Dashboard)
        .where(Dashboard.owner_id == user.id, Dashboard.is_default)
        .with_for_update()
    )
    if dashboard is not None:
        if dashboard.data_table_id is None or dashboard.data_table_id in allowed:
            return dashboard
        dashboard.is_default = False
        await session.flush()
    return await create_dashboard(session, user, "My dashboard", is_default=True)


async def change_dashboard(
    session: AsyncSession, allowed: AllowedTables, dashboard: Dashboard, change: DashboardChange
) -> None:
    """Rename a locked dashboard, move its widgets, or set its time range.

    Raises:
        ApiError: 404 if a widget to move isn't on it, or is hidden from the user. 422 if a
            shared dashboard should take pinned answers.
    """
    if change.title is not None:
        dashboard.title = change.title
    if change.time_range is not None:
        dashboard.time_range = change.time_range
    if change.is_default is not None:
        if change.is_default and dashboard.scope == "shared":
            raise invalid({"is_default": "Pin answers to a dashboard of your own."})
        if change.is_default:
            await session.execute(
                update(Dashboard)
                .where(Dashboard.owner_id == dashboard.owner_id, Dashboard.is_default)
                .values(is_default=False, updated_at=Dashboard.updated_at)
            )
        dashboard.is_default = change.is_default
    if change.layout:
        widgets = {w.id: w for w in await visible_widgets(session, allowed, dashboard.id)}
        for moved in change.layout:
            if moved.id not in widgets:
                raise not_found("That widget")
            widgets[moved.id].layout = moved.model_dump(exclude={"id"})
    await _touch(session, dashboard)


async def publish(session: AsyncSession, dashboard: Dashboard) -> None:
    """Share a locked dashboard with everyone.

    It stops being its author's view of a table, or where their pinned answers go.
    """
    if dashboard.scope == "personal":
        dashboard.scope = "shared"
        dashboard.published_at = datetime.now(UTC)
        dashboard.data_table_id = None
        dashboard.is_default = False
        await session.flush()


async def unpublish(session: AsyncSession, dashboard: Dashboard, settings: SystemSettings) -> None:
    """Make a locked dashboard its author's own again. Home stops leading with it.

    Args:
        session: The database session.
        dashboard: The dashboard.
        settings: The system settings, locked before the dashboard was.
    """
    if settings.home_dashboard_id == dashboard.id:
        settings.home_dashboard_id = None
    dashboard.scope = "personal"
    dashboard.published_at = None
    await session.flush()


async def _touch(session: AsyncSession, dashboard: Dashboard) -> None:
    """Note that something on a dashboard changed."""
    dashboard.updated_at = datetime.now(UTC)
    await session.flush()


# --- Widgets -------------------------------------------------------------------------------


async def check_widget(session: AsyncSession, allowed: AllowedTables, spec: WidgetSpec) -> None:
    """Check that a widget can be drawn from tables the user may see.

    Raises:
        ApiError: 404 if it reads another table, or 422 if it doesn't fit the table.
    """
    tables = [require_table(allowed, table_id) for table_id in tables_of(spec)]
    check_spec(spec, await read_all_columns(session, tables))


async def add_widget(
    session: AsyncSession,
    allowed: AllowedTables,
    dashboard: Dashboard,
    new: NewWidget,
    origin: WidgetOrigin = "user",
) -> Widget:
    """Put a widget on a locked dashboard, below the others unless it has a place.

    Raises:
        ApiError: 404 or 422 if it can't be drawn, or 409 if the dashboard is full.
    """
    await check_widget(session, allowed, new.spec)
    places = [
        Place.model_validate(layout)
        for layout in await session.scalars(
            select(Widget.layout).where(Widget.dashboard_id == dashboard.id)
        )
    ]
    if len(places) >= MAX_WIDGETS:
        raise ApiError(409, "too_many", "This dashboard is full. Remove something first.")
    below = max((place.y + place.h for place in places), default=0)
    [place] = [new.layout] if new.layout else arrange([new.spec], top=below)
    [widget] = await add_widgets(session, dashboard.id, [(new, place)], origin)
    await _touch(session, dashboard)
    return widget


async def get_widget(
    session: AsyncSession, allowed: AllowedTables, dashboard: Dashboard, widget_id: UUID
) -> Widget:
    """Return a widget the user may see.

    Raises:
        ApiError: 404 if it isn't on the dashboard, or reads a table hidden from the user.
    """
    for widget in await visible_widgets(session, allowed, dashboard.id):
        if widget.id == widget_id:
            return widget
    raise not_found("That widget")


async def change_widget(
    session: AsyncSession,
    allowed: AllowedTables,
    dashboard: Dashboard,
    widget: Widget,
    change: WidgetChange,
) -> None:
    """Change a widget of a locked dashboard, and with its spec the tables it's known to read.

    Raises:
        ApiError: 404 or 422 if the new spec can't be drawn.
    """
    if change.title is not None:
        widget.title = change.title
    if change.layout is not None:
        widget.layout = change.layout.model_dump()
    if change.spec is not None:
        await check_widget(session, allowed, change.spec)
        widget.kind = change.spec.kind
        widget.spec = change.spec.model_dump(mode="json")
        await session.execute(delete(WidgetTable).where(WidgetTable.widget_id == widget.id))
        await _record_tables(session, widget.id, change.spec)
    await _touch(session, dashboard)


async def remove_widget(session: AsyncSession, dashboard: Dashboard, widget: Widget) -> None:
    """Take a widget off a locked dashboard."""
    await session.delete(widget)
    await _touch(session, dashboard)


async def _record_tables(session: AsyncSession, widget_id: UUID, spec: WidgetSpec) -> None:
    session.add_all(
        WidgetTable(widget_id=widget_id, table_id=table_id) for table_id in tables_of(spec)
    )
    await session.flush()


async def read_widget_data(
    session: AsyncSession,
    runtime: Runtime,
    allowed: AllowedTables,
    widget: Widget,
    range: TimeRange,
) -> QueryResult:
    """Return what a widget draws.

    Args:
        session: The database session.
        runtime: The service's runtime.
        allowed: The tables the reader may see.
        widget: The widget.
        range: How far back to look, for a table that has dates. SQL says that itself.

    Raises:
        ApiError: 422 if the widget has no query, or its query no longer fits its table.
    """
    query = query_of(WIDGET_SPECS.validate_python(widget.spec))
    if query is None:
        raise ApiError(422, "no_query", "This has no figures of its own.")
    if isinstance(query, SqlQuery):
        return (await answer_sql(session, runtime, allowed, query)).result
    return await answer_query(session, runtime, allowed, query, since=start_of(range))


def start_of(range: TimeRange) -> date | None:
    """Return the first day of a time range that ends today, or None for all time."""
    months = _RANGE_MONTHS.get(range)
    if months is None:
        return None
    now = today()
    year, month = divmod(now.year * 12 + now.month - 1 - months, 12)
    return date(year, month + 1, min(now.day, monthrange(year, month + 1)[1]))


async def visible_widgets(
    session: AsyncSession, allowed: AllowedTables, dashboard_id: UUID
) -> list[Widget]:
    """Return a dashboard's widgets, without those that read a table the reader can't see."""
    return list(
        await session.scalars(
            select(Widget)
            .where(Widget.dashboard_id == dashboard_id, Widget.id.not_in(_hidden_from(allowed)))
            .order_by(Widget.id)
        )
    )


async def add_widgets(
    session: AsyncSession,
    dashboard_id: UUID,
    drafts: Sequence[tuple[WidgetDraft, Place]],
    origin: WidgetOrigin,
) -> list[Widget]:
    """Put checked widgets on a dashboard, and record which tables they read."""
    widgets = [
        Widget(
            dashboard_id=dashboard_id,
            kind=draft.spec.kind,
            title=draft.title,
            spec=draft.spec.model_dump(mode="json"),
            layout=place.model_dump(),
            origin=origin,
        )
        for draft, place in drafts
    ]
    session.add_all(widgets)
    await session.flush()
    for widget, (draft, _) in zip(widgets, drafts, strict=True):
        await _record_tables(session, widget.id, draft.spec)
    return widgets
