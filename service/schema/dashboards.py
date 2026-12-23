"""Dashboards and their widgets, as people see and arrange them (spec 13)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models.dashboards import DashboardScope, WidgetKind, WidgetOrigin
from models.dashboards import TimeRange as TimeRange
from schema.widgets import Place, WidgetSpec


class WidgetOut(BaseModel):
    """A widget on a dashboard."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: WidgetKind
    title: str
    spec: WidgetSpec
    layout: Place
    origin: WidgetOrigin


class DashboardSummary(BaseModel):
    """A dashboard, as lists show it."""

    id: UUID
    title: str
    scope: DashboardScope
    author: str
    """The email of whoever made it."""
    table_id: UUID | None
    """The table it's the user's own view of."""
    is_default: bool
    """Whether pinned answers go here."""
    updated_at: datetime


class DashboardOut(DashboardSummary):
    """A dashboard with the widgets the reader may see."""

    time_range: TimeRange
    can_edit: bool
    widgets: list[WidgetOut]
