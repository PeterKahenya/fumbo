"""Home, and what search finds (spec 13)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from schema.catalogue import TableRef, TableSummary
from schema.dashboards import DashboardOut, DashboardSummary
from schema.runs import RunName, RunSummary
from schema.tasks import TaskSummary

type ActivityKind = Literal["started", "waiting", "completed", "failed", "cancelled", "rolled_back"]


class LastChange(BaseModel):
    """How many rows of a table the latest run that wrote to it changed."""

    inserted: int
    updated: int
    deleted: int


class RecentTable(TableSummary):
    """A table that changed lately."""

    last_change: LastChange | None


class Progress(BaseModel):
    """How far a run is through its own plan."""

    done: int
    total: int
    current: str | None
    """The step it's on."""


class ActiveRun(BaseModel):
    """A run that isn't finished."""

    run: RunSummary
    progress: Progress | None
    """Empty until the run has a plan."""


class WaitingApprovals(BaseModel):
    """The approvals nobody has decided."""

    count: int
    soonest_expires_at: datetime | None


class UnhandledFiles(BaseModel):
    """The files that arrived and match no task."""

    count: int
    latest_name: str | None


class Activity(BaseModel):
    """Something that happened to a run."""

    kind: ActivityKind
    run: RunName
    at: datetime
    detail: str | None
    """Why a run failed."""


class AdminHome(BaseModel):
    """What Home adds for admins."""

    active_runs: list[ActiveRun]
    approvals: WaitingApprovals
    unhandled_files: UnhandledFiles
    activity: list[Activity]


class Home(BaseModel):
    """What Home shows."""

    dashboard: DashboardOut | None
    """The one the settings choose, if there is one."""
    recent_tables: list[RecentTable]
    dashboards: list[DashboardSummary]
    admin: AdminHome | None = None
    """Left out for explorers."""


class FoundTable(TableRef):
    """A table that matches."""

    description: str


class Found(BaseModel):
    """What search found, by kind."""

    tables: list[FoundTable]
    dashboards: list[DashboardSummary]
    tasks: list[TaskSummary] | None = None
    """Left out for explorers, as are runs."""
    runs: list[RunSummary] | None = None
