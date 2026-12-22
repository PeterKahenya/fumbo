"""Closing approvals nobody decided in time (architecture §5.7)."""

import logging

from celery import shared_task
from sqlalchemy import func, select, update

from crud.notifications import notify_admins, run_name
from runtime import Runtime, unit_of_work, worker_runtime

logger = logging.getLogger(__name__)


def expire_approvals(runtime: Runtime) -> int:
    """Close every pending approval past its time, and resume its run.

    Operations nobody decided become timed out; decisions already made stand. The
    approval is closed with the same conditional update the service uses for the last
    decision, so whichever comes first sends the one `runs.resume`.

    Args:
        runtime: The worker's runtime.

    Returns:
        How many approvals were closed.
    """
    with unit_of_work(runtime) as work:
        approvals = work.tables.approvals
        overdue = work.connection.scalars(
            select(approvals.c.id).where(
                approvals.c.status == "pending", approvals.c.expires_at <= func.now()
            )
        ).all()
    closed = 0
    for approval_id in overdue:
        with unit_of_work(runtime) as work:
            approvals, operations = work.tables.approvals, work.tables.operations
            run_id = work.connection.scalar(
                update(approvals)
                .where(approvals.c.id == approval_id, approvals.c.status == "pending")
                .values(status="timed_out", resolved_at=func.now())
                .returning(approvals.c.run_id)
            )
            if run_id is None:
                continue
            work.connection.execute(
                update(operations)
                .where(operations.c.approval_id == approval_id, operations.c.status == "proposed")
                .values(status="timed_out")
            )
            notify_admins(
                work,
                "approval_timed_out",
                title=f"An approval for {run_name(work, run_id)} timed out",
                body="Nobody decided in time, so the undecided changes were not made.",
                run_id=run_id,
                approval_id=approval_id,
            )
            work.send("runs.resume", str(run_id))
        logger.info("Approval %s timed out", approval_id)
        closed += 1
    return closed


@shared_task(name="approvals.expire")
def expire() -> None:
    """Celery task: close approvals past their time."""
    expire_approvals(worker_runtime())
