"""Dashboards: whose they are, and what each reader sees of them (spec 13, architecture §6.2)."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crud.access import AllowedTables
from dependencies import has_role
from models import Dashboard, User, Widget, WidgetTable
from models.dashboards import WidgetOrigin
from schema.dashboards import DashboardOut, DashboardSummary, WidgetOut
from schema.widgets import Place, WidgetDraft, tables_of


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
    return DashboardOut(
        **dict(summarise(dashboard, owner)),
        time_range=dashboard.time_range,
        can_edit=can_edit(user, dashboard),
        widgets=[
            WidgetOut.model_validate(widget)
            for widget in await visible_widgets(session, allowed, dashboard.id)
        ],
    )


def summarise(dashboard: Dashboard, owner: User) -> DashboardSummary:
    """Return a dashboard as lists show it."""
    return DashboardSummary(
        id=dashboard.id,
        title=dashboard.title,
        scope=dashboard.scope,
        author=owner.email,
        table_id=dashboard.data_table_id,
        is_default=dashboard.is_default,
        updated_at=dashboard.updated_at,
    )


async def visible_widgets(
    session: AsyncSession, allowed: AllowedTables, dashboard_id: UUID
) -> list[Widget]:
    """Return a dashboard's widgets, without those that read a table the reader can't see."""
    hidden = select(WidgetTable.widget_id).where(WidgetTable.table_id.not_in(allowed))
    return list(
        await session.scalars(
            select(Widget)
            .where(Widget.dashboard_id == dashboard_id, Widget.id.not_in(hidden))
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
        session.add_all(
            WidgetTable(widget_id=widget.id, table_id=table_id)
            for table_id in tables_of(draft.spec)
        )
    await session.flush()
    return widgets
