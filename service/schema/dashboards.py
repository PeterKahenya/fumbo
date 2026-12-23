"""Dashboards and their widgets, as people see and arrange them (spec 13)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from models.dashboards import DashboardScope, TimeRange, WidgetKind, WidgetOrigin
from schema.base import Body, Change, Line
from schema.widgets import Place, WidgetDraft, WidgetSpec

MAX_MOVED = 200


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
    """The name of whoever made it."""
    table_id: UUID | None
    """The table it's the user's own view of."""
    is_default: bool
    """Whether pinned answers go here."""
    updated_at: datetime
    widget_count: int
    """How many widgets the reader may see."""
    pinned_count: int
    """How many of those were pinned from an answer."""


class DashboardOut(DashboardSummary):
    """A dashboard with the widgets the reader may see."""

    time_range: TimeRange
    can_edit: bool
    widgets: list[WidgetOut]
    hidden_widget_count: int
    """How many more there are, built on tables the reader can't see."""


class DashboardList(BaseModel):
    """The user's own dashboards, then those shared with everyone."""

    dashboards: list[DashboardSummary]


class NewDashboard(Body):
    """A dashboard to make."""

    title: Line


class PlacedWidget(Place):
    """Where a widget is now."""

    id: UUID


class DashboardChange(Change):
    """What to change about a dashboard. Widgets left out of `layout` stay where they are."""

    title: Line | None = None
    time_range: TimeRange | None = None
    is_default: bool | None = None
    """Whether pinned answers go here, instead of to the dashboard they went to."""
    layout: list[PlacedWidget] | None = Field(default=None, max_length=MAX_MOVED)


class NewWidget(WidgetDraft):
    """A widget to add. Without a place it goes below the others."""

    layout: Place | None = None


class WidgetChange(Change):
    """What to change about a widget."""

    title: Line | None = None
    spec: WidgetSpec | None = None
    layout: Place | None = None
