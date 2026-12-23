"""What Home shows and what search finds (spec 13)."""

import re
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import BigInteger, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from crud.access import AllowedTables
from crud.catalogue import read_history, search_tables, summarise_tables
from crud.dashboards import describe_dashboard, get_dashboard, list_dashboards
from crud.runs import ACTIVE_STATUSES, summarise_run, was_rolled_back_in_part
from crud.settings import get_settings
from crud.tasks import list_tasks
from dependencies import has_role
from models import Approval, File, Operation, Rollback, Run, RunEvent, Task, User
from runtime import Runtime
from schema.home import (
    ActiveRun,
    Activity,
    ActivityKind,
    AdminHome,
    Found,
    FoundTable,
    Home,
    LastChange,
    Progress,
    RecentTable,
    UnhandledFiles,
    WaitingApprovals,
)
from schema.runs import RunName, RunSummary, RunTask

RECENT_TABLES = 6
RECENT_ACTIVITY = 10
MAX_FOUND = 8  # of each kind; search is for getting somewhere, not for lists
MAX_RUN_NUMBER = 2**31 - 1

_RUN_RE = re.compile(r"(?:(?P<name>.*?)[\s#]+|#)?(?P<number>\d{1,10})")


# --- Home ----------------------------------------------------------------------------------


async def read_home(
    session: AsyncSession, runtime: Runtime, user: User, allowed: AllowedTables
) -> Home:
    """Return what Home shows a user. Explorers are told nothing about runs."""
    settings = await get_settings(session)
    dashboard = None
    if settings.home_dashboard_id is not None:
        chosen = await get_dashboard(session, user, allowed, settings.home_dashboard_id)
        dashboard = await describe_dashboard(session, user, allowed, chosen)
    home = Home(
        dashboard=dashboard,
        recent_tables=await _recent_tables(session, runtime, user, allowed),
        dashboards=await list_dashboards(session, user, allowed),
    )
    if has_role(user, "admin"):
        home.admin = await _read_admins_part(session)
    return home


async def _recent_tables(
    session: AsyncSession, runtime: Runtime, user: User, allowed: AllowedTables
) -> list[RecentTable]:
    history = await read_history(session, allowed.keys())
    recent = sorted(history, key=lambda id: history[id][1], reverse=True)[:RECENT_TABLES]
    summaries = await summarise_tables(session, runtime, user, [allowed[id] for id in recent])
    changes = await _last_changes(session, recent)
    return [
        RecentTable(**dict(summary), last_change=changes.get(summary.id)) for summary in summaries
    ]


async def _last_changes(session: AsyncSession, table_ids: list[UUID]) -> dict[UUID, LastChange]:
    """Count what the latest run that wrote to each table did there."""
    table_id = Operation.result["table_id"].astext
    counts = [
        func.coalesce(func.sum(Operation.result[kind].astext.cast(BigInteger)), 0).label(kind)
        for kind in ("inserted", "updated", "deleted")
    ]
    by_run = (
        select(table_id.label("table_id"), *counts, func.max(Operation.applied_at).label("at"))
        .join(Run, Run.id == Operation.run_id)
        .where(
            table_id.in_([str(id) for id in table_ids]),
            Operation.status == "applied",
            Run.status != "rolled_back",
        )
        .group_by(table_id, Operation.run_id)
        .subquery()
    )
    rows = await session.execute(
        select(by_run)
        .where(by_run.c.inserted + by_run.c.updated + by_run.c.deleted > 0)
        .ext(distinct_on(by_run.c.table_id))
        .order_by(by_run.c.table_id, by_run.c.at.desc())
    )
    return {
        UUID(row.table_id): LastChange(
            inserted=row.inserted, updated=row.updated, deleted=row.deleted
        )
        for row in rows
    }


async def _read_admins_part(session: AsyncSession) -> AdminHome:
    waiting, soonest = (
        await session.execute(
            select(func.count(), func.min(Approval.expires_at)).where(Approval.status == "pending")
        )
    ).one()
    unhandled = File.status == "unhandled"
    latest = select(File.original_name).where(unhandled).order_by(File.id.desc()).limit(1)
    return AdminHome(
        active_runs=await _active_runs(session),
        approvals=WaitingApprovals(count=waiting, soonest_expires_at=soonest),
        unhandled_files=UnhandledFiles(
            count=await session.scalar(select(func.count()).select_from(File).where(unhandled))
            or 0,
            latest_name=await session.scalar(latest),
        ),
        activity=await _recent_activity(session),
    )


async def _active_runs(session: AsyncSession) -> list[ActiveRun]:
    plan = (
        select(RunEvent.payload)
        .where(RunEvent.run_id == Run.id, RunEvent.type == "plan")
        .order_by(RunEvent.seq.desc())
        .limit(1)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(Run, Task, was_rolled_back_in_part(), plan)
        .join(Task, Task.id == Run.task_id)
        .where(Run.status.in_(ACTIVE_STATUSES - {"queued"}))
        .order_by(Run.id.desc())
    )
    active = []
    for run, task, is_partly_rolled_back, planned in rows:
        steps = planned["steps"] if planned else []
        progress = None
        if steps:
            progress = Progress(
                done=sum(step["status"] == "completed" for step in steps),
                total=len(steps),
                current=next((s["content"] for s in steps if s["status"] == "in_progress"), None),
            )
        active.append(
            ActiveRun(run=summarise_run(run, task, is_partly_rolled_back), progress=progress)
        )
    return active


async def _recent_activity(session: AsyncSession) -> list[Activity]:
    """Return what happened to runs lately, newest first."""
    activity = [
        *await _latest(session, "started", Run.started_at),
        *await _latest(session, "finished", Run.finished_at),
        *await _latest(session, "waiting", Approval.requested_at, Approval),
        *await _latest(session, "rolled_back", Rollback.finished_at, Rollback),
    ]
    return sorted(activity, key=lambda one: one.at, reverse=True)[:RECENT_ACTIVITY]


async def _latest(
    session: AsyncSession,
    kind: Literal["started", "finished", "waiting", "rolled_back"],
    at: InstrumentedAttribute[Any],
    about: type[Approval | Rollback] | None = None,
) -> list[Activity]:
    query = select(Run, Task, at).join(Task, Task.id == Run.task_id).where(at.is_not(None))
    if about is not None:
        query = query.join(about, about.run_id == Run.id)
    if about is Rollback:
        query = query.where(Rollback.status == "completed")
    rows = await session.execute(query.order_by(at.desc()).limit(RECENT_ACTIVITY))
    return [
        Activity(
            kind=_how_it_ended(run) if kind == "finished" else kind,
            run=RunName(id=run.id, task=RunTask.of(task), number=run.number),
            at=moment,
            detail=run.error if kind == "finished" else None,
        )
        for run, task, moment in rows
    ]


def _how_it_ended(run: Run) -> ActivityKind:
    if run.status == "cancelled":
        return "cancelled"
    # One that was rolled back since had completed or failed before.
    return "failed" if run.error is not None else "completed"


# --- Search --------------------------------------------------------------------------------


async def search(session: AsyncSession, user: User, allowed: AllowedTables, q: str) -> Found:
    """Return what matches a few words, by kind. Explorers find only tables and dashboards."""
    words = q.strip()
    is_admin = has_role(user, "admin")
    if not words:
        return Found(tables=[], dashboards=[], **({"tasks": [], "runs": []} if is_admin else {}))
    tables = await search_tables(session, allowed, words)
    dashboards = await list_dashboards(session, user, allowed, containing=words)
    found = Found(
        tables=[
            FoundTable(id=table.id, title=table.title, description=table.description)
            for table in tables[:MAX_FOUND]
        ],
        dashboards=dashboards[:MAX_FOUND],
    )
    if is_admin:
        found.tasks = (await list_tasks(session, containing=words))[:MAX_FOUND]
        found.runs = await _find_runs(session, words)
    return found


async def _find_runs(session: AsyncSession, words: str) -> list[RunSummary]:
    """Find runs by what people call them: "bulletin 148", "bulletin #148" or "148"."""
    name, number = words, None
    called = _RUN_RE.fullmatch(words)
    if called is not None and int(called["number"]) <= MAX_RUN_NUMBER:
        name, number = called["name"] or "", int(called["number"])
    query = (
        select(Run, Task, was_rolled_back_in_part())
        .join(Task, Task.id == Run.task_id)
        .where(Task.name.icontains(name, autoescape=True))
    )
    if number is not None:
        query = query.where(Run.number == number)
    rows = await session.execute(query.order_by(Run.id.desc()).limit(MAX_FOUND))
    return [summarise_run(*row) for row in rows]
