"""Personal and shared dashboards (spec 13)."""

from uuid import UUID

from fastapi import APIRouter, Depends

from api.allowed import Allowed
from crud.dashboards import (
    add_widget,
    change_dashboard,
    change_widget,
    create_dashboard,
    describe_dashboard,
    get_dashboard,
    get_widget,
    list_dashboards,
    publish,
    read_widget_data,
    remove_widget,
    unpublish,
)
from crud.settings import get_settings
from dependencies import CurrentUser, RuntimeDep, WorkDep, has_role, require_role
from models.dashboards import TimeRange
from schema.dashboards import (
    DashboardChange,
    DashboardList,
    DashboardOut,
    NewDashboard,
    NewWidget,
    WidgetChange,
    WidgetOut,
)
from schema.widgets import QueryResult

router = APIRouter(prefix="/dashboards", tags=["Dashboards"])
_for_admins = [Depends(require_role("admin"))]


@router.get("")
async def read_dashboards(user: CurrentUser, allowed: Allowed, work: WorkDep) -> DashboardList:
    """List the user's own dashboards, then those shared with everyone."""
    return DashboardList(dashboards=await list_dashboards(work.session, user, allowed))


@router.post("", status_code=201)
async def make_dashboard(
    body: NewDashboard, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> DashboardOut:
    """Make an empty dashboard of the user's own."""
    dashboard = await create_dashboard(work.session, user, body.title)
    return await describe_dashboard(work.session, user, allowed, dashboard)


@router.get("/{dashboard_id}")
async def read_dashboard(
    dashboard_id: UUID, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> DashboardOut:
    """Return a dashboard with the widgets the user may see."""
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id)
    return await describe_dashboard(work.session, user, allowed, dashboard)


@router.patch("/{dashboard_id}")
async def edit_dashboard(
    dashboard_id: UUID, change: DashboardChange, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> DashboardOut:
    """Rename a dashboard, set its time range, or move any number of its widgets at once."""
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id, for_change=True)
    await change_dashboard(work.session, allowed, dashboard, change)
    return await describe_dashboard(work.session, user, allowed, dashboard)


@router.delete("/{dashboard_id}", status_code=204)
async def delete_dashboard(
    dashboard_id: UUID, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> None:
    """Delete a dashboard and what is on it. Home stops leading with it."""
    if has_role(user, "admin"):
        await get_settings(work.session, for_change=True)  # it may name this one: lock it first
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id, for_change=True)
    await work.session.delete(dashboard)


@router.post("/{dashboard_id}/publish", dependencies=_for_admins)
async def share_dashboard(
    dashboard_id: UUID, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> DashboardOut:
    """Share a dashboard with everyone. Each reader sees the widgets built on their tables."""
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id, for_change=True)
    await publish(work.session, dashboard)
    return await describe_dashboard(work.session, user, allowed, dashboard)


@router.post("/{dashboard_id}/unpublish", status_code=204, dependencies=_for_admins)
async def unshare_dashboard(
    dashboard_id: UUID, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> None:
    """Make a dashboard its author's own again, so that nobody else sees it."""
    settings = await get_settings(work.session, for_change=True)
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id, for_change=True)
    await unpublish(work.session, dashboard, settings)


@router.post("/{dashboard_id}/widgets", status_code=201)
async def put_widget(
    dashboard_id: UUID, new: NewWidget, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> WidgetOut:
    """Put a widget on a dashboard."""
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id, for_change=True)
    return WidgetOut.model_validate(await add_widget(work.session, allowed, dashboard, new))


@router.patch("/{dashboard_id}/widgets/{widget_id}")
async def edit_widget(
    dashboard_id: UUID,
    widget_id: UUID,
    change: WidgetChange,
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
) -> WidgetOut:
    """Change what a widget shows, its title or its place."""
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id, for_change=True)
    widget = await get_widget(work.session, allowed, dashboard, widget_id)
    await change_widget(work.session, allowed, dashboard, widget, change)
    return WidgetOut.model_validate(widget)


@router.delete("/{dashboard_id}/widgets/{widget_id}", status_code=204)
async def take_widget_off(
    dashboard_id: UUID, widget_id: UUID, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> None:
    """Take a widget off a dashboard."""
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id, for_change=True)
    widget = await get_widget(work.session, allowed, dashboard, widget_id)
    await remove_widget(work.session, dashboard, widget)


@router.get("/{dashboard_id}/widgets/{widget_id}/data")
async def read_data_of_widget(
    dashboard_id: UUID,
    widget_id: UUID,
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
    time_range: TimeRange | None = None,
) -> QueryResult:
    """Return what a widget draws, for the dashboard's time range or another one."""
    dashboard = await get_dashboard(work.session, user, allowed, dashboard_id)
    widget = await get_widget(work.session, allowed, dashboard, widget_id)
    return await read_widget_data(
        work.session, runtime, allowed, widget, time_range or dashboard.time_range
    )
