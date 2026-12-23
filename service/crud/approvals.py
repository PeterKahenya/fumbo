"""Approvals: what waits for an admin (architecture §5.7)."""

import asyncio
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from crud.titles import in_words, read_titles
from errors import ApiError, not_found
from models import Approval, Operation, Run, Source, Task, User
from runtime import Work
from schema.approvals import (
    ApprovalOut,
    ApprovalSummary,
    ChangeSummary,
    Decision,
    Excerpt,
    OperationOut,
    Preview,
    PreviewColumn,
    PreviewFilter,
    PreviewRow,
    PreviewValue,
)
from schema.runs import RunName, RunTask, TableTitles
from utils.files import read_sections
from utils.pagination import cut_page

MAX_EXCERPT_CHARS = 20_000  # a section can be twice that, and an approval can have many

_COPIED = (  # what a preview says that needs no other name
    "reason",
    "section",
    "row_count",
    "unconvertible",
    "altered",
    "archived_values",
    "count",
)


# --- Reading -------------------------------------------------------------------------------


async def list_approvals(
    session: AsyncSession, *, before: UUID | None, limit: int
) -> tuple[list[ApprovalSummary], bool]:
    """Return a page of approvals, and whether there are more.

    Those that wait come first, all of them, soonest to run out first. Closed ones follow,
    newest first.

    Args:
        session: The database session.
        before: Only closed approvals made before this one, for the pages after the first.
        limit: The most closed approvals to return.
    """
    query = (
        select(Approval, Run, Task)
        .join(Run, Run.id == Approval.run_id)
        .join(Task, Task.id == Run.task_id)
    )
    closed = query.where(Approval.status != "pending")
    waiting = []
    if before is None:
        pending = query.where(Approval.status == "pending").order_by(Approval.expires_at)
        waiting = list(await session.execute(pending))
    else:
        closed = closed.where(Approval.id < before)
    rows = await session.execute(closed.order_by(Approval.id.desc()).limit(limit + 1))
    page, has_more = cut_page(rows.all(), limit)
    found = [*waiting, *page]
    changes = await _read_operations(session, [approval.id for approval, *_ in found])
    return [_summary(*row, changes[row[0].id]) for row in found], has_more


async def _read_operations(
    session: AsyncSession, approval_ids: Collection[UUID]
) -> defaultdict[UUID | None, list[tuple[Operation, str | None]]]:
    """Return each approval's operations in order, each with the name of who decided it."""
    found: defaultdict[UUID | None, list[tuple[Operation, str | None]]] = defaultdict(list)
    for operation, name in await session.execute(
        select(Operation, User.display_name)
        .outerjoin(User, User.id == Operation.decided_by)
        .where(Operation.approval_id.in_(approval_ids))
        .order_by(Operation.seq)
        .execution_options(populate_existing=True)
    ):
        found[operation.approval_id].append((operation, name))
    return found


def _summary(
    approval: Approval,
    run: Run,
    task: Task,
    operations: Sequence[tuple[Operation, str | None]],
) -> ApprovalSummary:
    left = None
    if approval.status == "pending":
        left = max(0, int((approval.expires_at - datetime.now(UTC)).total_seconds()))
    return ApprovalSummary(
        id=approval.id,
        run=RunName(id=run.id, task=RunTask.of(task), number=run.number),
        status=approval.status,
        requested_at=approval.requested_at,
        expires_at=approval.expires_at,
        resolved_at=approval.resolved_at,
        seconds_left=left,
        changes=[
            ChangeSummary(
                id=operation.id,
                kind=operation.kind,
                status=operation.status,
                table_title=preview["table_title"],
                column_title=preview.get("column_title"),
                count=preview.get("count"),
                is_revision=preview.get("revision", False),
                decided_by=name,
                decided_at=operation.decided_at,
                feedback=operation.feedback,
            )
            for operation, name in operations
            if (preview := operation.preview)
        ],
    )


async def read_approval(session: AsyncSession, root: Path, approval_id: UUID) -> ApprovalOut:
    """Return an approval with what each of its operations would do, and what it's based on.

    Args:
        session: The database session.
        root: The files root, which holds what runs have read.
        approval_id: The approval.

    Raises:
        ApiError: 404 if there's no such approval.
    """
    row = (
        await session.execute(
            select(Approval, Run, Task, Source)
            .join(Run, Run.id == Approval.run_id)
            .join(Task, Task.id == Run.task_id)
            .outerjoin(Source, Source.id == Run.source_id)
            .where(Approval.id == approval_id)
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    if row is None:
        raise not_found("That approval")
    approval, run, task, source = row
    operations = (await _read_operations(session, [approval_id]))[approval_id]
    texts = await asyncio.to_thread(read_sections, root, source.sha256) if source else {}
    titles = await read_titles(session)
    for operation, _ in operations:  # they may refer to each other's new tables
        if operation.kind == "create_table" and operation.preview:
            new = TableTitles(title=operation.preview["table_title"], columns={})
            titles.setdefault(operation.preview["table"], new)
    return ApprovalOut(
        **dict(_summary(approval, run, task, operations)),
        operations=[
            OperationOut(
                id=operation.id,
                kind=operation.kind,
                status=operation.status,
                preview=(preview := _in_readable_names(operation.preview or {}, titles)),
                excerpt=_excerpt(texts.get(preview.section.index)),
                decided_by=name,
                decided_at=operation.decided_at,
                feedback=operation.feedback,
                error=operation.error,
            )
            for operation, name in operations
        ],
    )


def _excerpt(text: str | None) -> Excerpt | None:
    if text is None:
        return None
    return Excerpt(text=text[:MAX_EXCERPT_CHARS], is_cut_short=len(text) > MAX_EXCERPT_CHARS)


def _in_readable_names(stored: Mapping[str, Any], titles: Mapping[str, TableTitles]) -> Preview:
    """Turn a preview as the agent stored it into one that names nothing by its stored name."""
    table = titles.get(stored["table"])
    columns = table.columns if table else {}
    order = {name: position for position, name in enumerate(columns)}

    def _values(values: Mapping[str, Any]) -> list[PreviewValue]:
        # In the table's order, which JSONB doesn't keep.
        return [
            PreviewValue(title=columns.get(name) or in_words(name), value=values[name])
            for name in sorted(values, key=lambda name: order.get(name, len(order)))
        ]

    shown = {name: stored[name] for name in _COPIED if name in stored}
    shown |= {"table_title": stored["table_title"], "column_title": stored.get("column_title")}
    match stored["change"]:
        case "create_table":
            new = stored["after"]
            shown["description"] = new["description"]
            properties = new["items"]["properties"]
            shown["columns"] = [_column(properties[name], titles) for name in stored["columns"]]
        case "change_column":
            shown |= {side: _column(stored[side], titles) for side in ("before", "after")}
        case "update_rows" | "delete_rows":
            shown["is_revision"] = stored["revision"]
            shown["values"] = _values(stored["values"])
            shown["filters"] = [
                PreviewFilter(
                    title=columns.get(f["column"]) or in_words(f["column"]),
                    op=f["op"],
                    value=f["value"],
                )
                for f in stored["filters"]
            ]
            shown["sample"] = [
                PreviewRow(
                    row_id=row["row_id"],
                    key=_values(row.get("key", {})),
                    before=_values(row["before"]),
                    after=_values(row.get("after", {})),
                )
                for row in stored["sample"]
            ]
    return Preview.model_validate(shown)


def _column(column: Mapping[str, Any], titles: Mapping[str, TableTitles]) -> PreviewColumn:
    refers_to = None
    if "x-references" in column:
        name = column["x-references"]["table"]
        refers_to = titles[name].title if name in titles else in_words(name)
    return PreviewColumn(
        title=column["title"],
        description=column["description"],
        type=column["type"],
        format=column.get("format"),
        sql_type=column.get("x-sql-type"),
        is_key=column.get("x-primary-key", False),
        is_required=not column["x-nullable"],
        refers_to=refers_to,
    )


# --- Deciding ------------------------------------------------------------------------------


async def decide(work: Work, approval_id: UUID, decision: Decision, decided_by: UUID) -> None:
    """Record what an admin decided about one operation.

    The last decision closes the approval and has the agent go on with the run. The approval
    is locked before its operations, as everything else that closes one does.

    Raises:
        ApiError: 404 if there's no such approval, or the operation isn't one of its own. 409 if
            the approval is closed or has run out of time, or the operation is decided.
    """
    approval = await work.session.get(Approval, approval_id, with_for_update=True)
    if approval is None:
        raise not_found("That approval")
    if approval.status != "pending":
        raise ApiError(409, "approval_closed", "That approval is already closed.")
    if approval.expires_at <= datetime.now(UTC):
        raise ApiError(409, "approval_expired", "Time ran out, so this counts as rejected.")
    operation = await work.session.get(Operation, decision.operation_id)
    if operation is None or operation.approval_id != approval_id:
        raise not_found("That change")
    if operation.status != "proposed":
        raise ApiError(409, "already_decided", "Someone has already decided this.")
    operation.status = "approved" if decision.decision == "approve" else "rejected"
    operation.feedback = decision.message or None
    operation.decided_by = decided_by
    operation.decided_at = datetime.now(UTC)
    await work.session.flush()
    undecided = select(Operation.id).where(
        Operation.approval_id == approval_id, Operation.status == "proposed"
    )
    if await work.session.scalar(undecided.limit(1)) is None:
        approval.status = "decided"
        approval.resolved_at = datetime.now(UTC)
        await work.session.flush()
        work.send("runs.resume", str(approval.run_id))


async def cancel_approval(session: AsyncSession, run_id: UUID) -> None:
    """Close a run's open approval, if it has one, dropping what nobody decided yet."""
    approval_id = await session.scalar(
        update(Approval)
        .where(Approval.run_id == run_id, Approval.status == "pending")
        .values(status="cancelled", resolved_at=func.now())
        .returning(Approval.id)
    )
    if approval_id is not None:
        await session.execute(
            update(Operation)
            .where(Operation.approval_id == approval_id, Operation.status == "proposed")
            .values(status="cancelled")
        )
