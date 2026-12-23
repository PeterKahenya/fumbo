"""Housekeeping that keeps the database from growing for no reason (architecture §5.3)."""

import logging

from celery import shared_task
from sqlalchemy import text

from graph.checkpoints import open_checkpointer
from runtime import Runtime, unit_of_work, worker_runtime

logger = logging.getLogger(__name__)

CHECKPOINT_RETENTION_DAYS = 30

_OLD_THREADS_SQL = text(
    "SELECT DISTINCT c.thread_id FROM langgraph.checkpoints c "
    "JOIN management.runs r ON r.id::text = c.thread_id "
    "WHERE r.finished_at < now() - make_interval(days => :days)"
)


def prune_checkpoints(runtime: Runtime) -> int:
    """Delete the checkpoints of runs that finished more than 30 days ago.

    They only serve to resume a run. Its events, summary and journal are kept.

    Args:
        runtime: The worker's runtime.

    Returns:
        How many runs' checkpoints were deleted.
    """
    with unit_of_work(runtime) as work:
        old = work.connection.scalars(_OLD_THREADS_SQL, {"days": CHECKPOINT_RETENTION_DAYS}).all()
    if old:
        with open_checkpointer(str(runtime.settings.agent_database_url)) as checkpointer:
            for thread_id in old:
                checkpointer.delete_thread(thread_id)
        logger.info("Deleted the checkpoints of %s runs", len(old))
    return len(old)


@shared_task(name="maintenance.prune")
def prune() -> None:
    """Celery task: delete old checkpoints."""
    prune_checkpoints(worker_runtime())
