"""Dashboards and what is on them (spec 13)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, UpdatedAt, pg_enum

type DashboardScope = Literal["personal", "shared"]
type TimeRange = Literal["all", "1m", "3m", "6m", "1y", "2y"]
type WidgetKind = Literal["chart", "table", "raw_rows", "stat", "generated_ui", "text"]
type WidgetOrigin = Literal["ai_layout", "user", "pinned_answer"]


class Dashboard(Base):
    """A user's own dashboard, or one an admin shares with everyone."""

    __tablename__ = "dashboards"
    __table_args__ = (
        CheckConstraint("(scope = 'shared') = (published_at IS NOT NULL)", name="shared_check"),
        # What is shared is nobody's view of a table, and nobody's pins go there.
        CheckConstraint(
            "scope = 'personal' OR (data_table_id IS NULL AND NOT is_default)",
            name="personal_check",
        ),
        Index(
            "dashboards_one_default", "owner_id", unique=True, postgresql_where=text("is_default")
        ),
        Index(
            "dashboards_one_view",
            "owner_id",
            "data_table_id",
            unique=True,
            postgresql_where=text("scope = 'personal'"),
        ),
    )

    id: Mapped[NewId]
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("management.users.id"))
    scope: Mapped[DashboardScope] = mapped_column(
        pg_enum(DashboardScope, "dashboard_scope"), server_default="personal"
    )
    data_table_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.data_tables.id"))
    """Set on a user's own view of one table."""
    is_default: Mapped[bool] = mapped_column(server_default=text("false"))
    """Where the owner's pinned answers go."""
    title: Mapped[str]
    time_range: Mapped[TimeRange] = mapped_column(
        pg_enum(TimeRange, "time_range"), server_default="all"
    )
    published_at: Mapped[datetime | None]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
    """When the dashboard or anything on it last changed."""


class Widget(Base):
    """A chart, table, figure or note on a dashboard."""

    __tablename__ = "widgets"
    __table_args__ = (Index("widgets_dashboard", "dashboard_id"),)

    id: Mapped[NewId]
    dashboard_id: Mapped[UUID] = mapped_column(
        ForeignKey("management.dashboards.id", ondelete="CASCADE")
    )
    kind: Mapped[WidgetKind] = mapped_column(pg_enum(WidgetKind, "widget_kind"))
    title: Mapped[str]
    spec: Mapped[dict[str, Any]]
    """What it shows, with tables and columns by ID (`schema/widgets.py`)."""
    layout: Mapped[dict[str, Any]]
    """Where it is: x, y, w and h on a grid of 12 columns."""
    origin: Mapped[WidgetOrigin] = mapped_column(
        pg_enum(WidgetOrigin, "widget_origin"), server_default="user"
    )
    pinned_from_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("management.messages.id", ondelete="SET NULL")
    )
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class WidgetTable(Base):
    """A table a widget reads. Whoever can't see all of them doesn't see the widget."""

    __tablename__ = "widget_tables"
    __table_args__ = (Index("widget_tables_table", "table_id"),)

    widget_id: Mapped[UUID] = mapped_column(
        ForeignKey("management.widgets.id", ondelete="CASCADE"), primary_key=True
    )
    table_id: Mapped[UUID] = mapped_column(
        ForeignKey("management.data_tables.id"), primary_key=True
    )
