"""Recovering from lost workers and lost messages (architecture §5.3, §5.11).

Every task sent from here is guarded by status, so sending one again never does its
work twice.
"""

import logging
from datetime import timedelta
from uuid import UUID

from celery import shared_task
from sqlalchemy import func, or_, select, update

from crud.runs import ACTIVE_STATUSES, has_active_run, has_running_rollback
from runtime import Runtime, Work, unit_of_work, worker_runtime
from tasks.rollback import fail_rollback
from tasks.runs import finish_run

logger = logging.getLogger(__name__)

LOST_AFTER = timedelta(minutes=5)  # ten missed heartbeats
STUCK_AFTER = timedelta(minutes=5)  # how long a message gets to be delivered
EMAIL_GIVE_UP_AFTER = timedelta(days=1)  # an old notification is no news by email
MAX_RECOVERIES = 1


def sweep(runtime: Runtime) -> None:
    """Recover runs whose worker was lost, and send again whatever got lost on its way."""
    _recover_lost_runs(runtime)
    _fail_lost_rollbacks(runtime)
    with unit_of_work(runtime) as work:
        _resend_run_tasks(work)
        _resend_rollback_tasks(work)
        _resend_emails(work)


@shared_task(name="runs.sweep")
def sweep_task() -> None:
    """Celery task: recover from lost workers and lost messages."""
    sweep(worker_runtime())


def _recover_lost_runs(runtime: Runtime) -> None:
    """End or carry on with the runs whose heartbeat stopped.

    A cancelled run ends as cancelled. Any other carries on from its last step the
    first time, and fails the second time, since the run itself may be the cause.
    """
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        lost = work.connection.execute(
            select(runs.c.id, runs.c.recoveries, runs.c.cancel_requested_at).where(
                runs.c.status == "running", runs.c.heartbeat_at < func.now() - LOST_AFTER
            )
        ).all()
    for run in lost:
        if run.cancel_requested_at is not None:
            finish_run(runtime, run.id, "cancelled", attempt=run.recoveries)
        elif run.recoveries >= MAX_RECOVERIES:
            finish_run(
                runtime,
                run.id,
                "failed",
                attempt=run.recoveries,
                reason="The worker doing this run stopped twice before finishing it.",
            )
        else:
            with unit_of_work(runtime) as work:
                _hand_over(work, run.id)


def _fail_lost_rollbacks(runtime: Runtime) -> None:
    """Fail the rollbacks whose heartbeat stopped. Their transaction went with the worker."""
    with unit_of_work(runtime) as work:
        rollbacks = work.tables.rollbacks
        lost = work.connection.scalars(
            select(rollbacks.c.id).where(
                rollbacks.c.status == "running",
                rollbacks.c.heartbeat_at < func.now() - LOST_AFTER,
            )
        ).all()
    for rollback_id in lost:
        fail_rollback(
            runtime,
            rollback_id,
            "The worker doing this rollback stopped, so nothing was changed. Try again.",
        )


def _hand_over(work: Work, run_id: UUID) -> None:
    """Give a lost run to another worker. Counting the recovery shuts the old one out."""
    runs = work.tables.runs
    handed_over = work.connection.scalar(
        update(runs)
        .where(
            runs.c.id == run_id,
            runs.c.status == "running",
            runs.c.heartbeat_at < func.now() - LOST_AFTER,
        )
        .values(recoveries=runs.c.recoveries + 1, heartbeat_at=None)
        .returning(runs.c.id)
    )
    if handed_over is not None:
        logger.warning("The worker of run %s was lost; another carries on with it", run_id)


def _resend_run_tasks(work: Work) -> None:
    runs, approvals = work.tables.runs, work.tables.approvals
    other = runs.alias()
    active = select(other.c.id).where(
        other.c.task_id == runs.c.task_id,
        or_(
            other.c.status.in_(ACTIVE_STATUSES),
            (other.c.status == "queued") & other.c.dispatched_at.is_not(None),
        ),
    )
    long_ago = func.now() - STUCK_AFTER
    never_dispatched = (
        select(runs.c.task_id)
        .distinct()
        .where(
            runs.c.status == "queued",
            runs.c.dispatched_at.is_(None),
            runs.c.queued_at < long_ago,
            ~active.exists(),
        )
    )
    # Moving `dispatched_at` on gives each message time to arrive before the next.
    never_started = (
        update(runs)
        .where(runs.c.status == "queued", runs.c.dispatched_at < long_ago)
        .values(dispatched_at=func.now())
        .returning(runs.c.id)
    )
    # No heartbeat at all means that a worker handed the run over.
    never_recovered = select(runs.c.id).where(
        runs.c.status == "running", runs.c.heartbeat_at.is_(None)
    )
    undecided_or_recent = select(approvals.c.id).where(
        approvals.c.run_id == runs.c.id,
        or_(approvals.c.status == "pending", approvals.c.resolved_at >= long_ago),
    )
    never_resumed = select(runs.c.id).where(
        runs.c.status == "awaiting_approval", ~undecided_or_recent.exists()
    )
    for name, query in (
        ("runs.dispatch", never_dispatched),
        ("runs.execute", never_started),
        ("runs.recover", never_recovered),
        ("runs.resume", never_resumed),
    ):
        for id in work.connection.scalars(query):
            work.send(name, str(id))


def _resend_rollback_tasks(work: Work) -> None:
    rollbacks, runs = work.tables.rollbacks, work.tables.runs
    long_ago = func.now() - STUCK_AFTER
    for rollback_id in work.connection.scalars(
        select(rollbacks.c.id).where(
            rollbacks.c.status == "planning", rollbacks.c.requested_at < long_ago
        )
    ):
        work.send("runs.plan_rollback", str(rollback_id))
    confirmed = work.connection.execute(
        select(rollbacks.c.id, runs.c.task_id)
        .join(runs, runs.c.id == rollbacks.c.run_id)
        .where(rollbacks.c.status == "awaiting_confirmation", rollbacks.c.confirmed_at < long_ago)
    ).all()
    for rollback in confirmed:
        # One that waits its turn isn't stuck: `runs.dispatch` sends it.
        if not (
            has_active_run(work, rollback.task_id) or has_running_rollback(work, rollback.task_id)
        ):
            work.send("runs.rollback", str(rollback.id))


def _resend_emails(work: Work) -> None:
    notifications = work.tables.notifications
    unsent = work.connection.scalars(
        select(notifications.c.id).where(
            notifications.c.email_wanted,
            notifications.c.emailed_at.is_(None),
            notifications.c.created_at < func.now() - STUCK_AFTER,
            notifications.c.created_at > func.now() - EMAIL_GIVE_UP_AFTER,
        )
    ).all()
    if unsent:
        work.send("notify.email", *sorted(str(i) for i in unsent))
