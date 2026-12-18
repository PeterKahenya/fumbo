"""The Celery application: the agent worker and beat both start from here (architecture §5.3).

Run the worker with `celery -A main worker -Q runs,default` and beat with
`celery -A main beat`.
"""

from typing import Any

from celery import Celery
from celery.signals import setup_logging, worker_init

from config import Settings, load_settings
from database import open_database
from logs import configure_logging

RUNS_QUEUE = "runs"
DEFAULT_QUEUE = "default"
RUNS_QUEUE_TASKS = ("runs.execute", "runs.resume", "runs.rollback")  # the long-running work

# Longer than the 2-hour limit on a run (§5.11), so a run still in progress is never
# redelivered to a second worker.
VISIBILITY_TIMEOUT_SECONDS = 3 * 60 * 60


def create_app(settings: Settings) -> Celery:
    """Build the Celery application from the settings.

    Messages are acknowledged only once their work is done, and each worker takes
    one message at a time, so a lost worker's message goes to another worker. The
    tasks that run the agent go to the `runs` queue; everything else goes to
    `default`. Results are not kept: tasks report through the database.

    Args:
        settings: The agent's settings.

    Returns:
        The configured application.
    """
    app = Celery("fumbo_agent")
    app.conf.update(
        broker_url=str(settings.redis_url),
        broker_connection_retry_on_startup=True,
        broker_transport_options={"visibility_timeout": VISIBILITY_TIMEOUT_SECONDS},
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_ignore_result=True,
        task_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_default_queue=DEFAULT_QUEUE,
        task_routes={name: {"queue": RUNS_QUEUE} for name in RUNS_QUEUE_TASKS},
        worker_hijack_root_logger=False,
    )
    return app


settings = load_settings()
app = create_app(settings)


@setup_logging.connect
def _use_json_logs(**_: Any) -> None:
    configure_logging()


@worker_init.connect
def _check_database(**_: Any) -> None:
    """Stop the worker at start-up if the database or its management tables are missing."""
    open_database(settings).dispose()
