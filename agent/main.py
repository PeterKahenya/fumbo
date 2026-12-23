"""The Celery application: the agent worker and beat both start from here (architecture §5.3).

Run the worker with `celery -A main worker -Q runs,default` and beat with
`celery -A main beat`.
"""

import logging

import psycopg
from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging, worker_init, worker_shutting_down
from sqlalchemy.exc import SQLAlchemyError

import shutdown
from config import ConfigurationError, Settings, load_settings
from database import MissingManagementTablesError, open_database
from graph.checkpoints import prepare_checkpoints
from graph.model import make_model
from logs import configure_logging

logger = logging.getLogger(__name__)

RUNS_QUEUE = "runs"
DEFAULT_QUEUE = "default"
RUNS_QUEUE_TASKS = (
    "runs.execute",
    "runs.resume",
    "runs.recover",
    "runs.rollback",
)  # the long-running work

# Longer than the 2-hour limit on a run (§5.11), so a run still in progress is never
# redelivered to a second worker.
VISIBILITY_TIMEOUT_SECONDS = 3 * 60 * 60

TASK_MODULES = (
    "tasks.runs",
    "tasks.rollback",
    "tasks.sweep",
    "tasks.schedule",
    "tasks.watch",
    "tasks.approvals",
    "tasks.notify",
    "tasks.maintenance",
)

APPROVALS_TICK_SECONDS = 60
SCHEDULE_TICK_SECONDS = 60  # cron schedules have one-minute resolution
WATCH_TICK_SECONDS = 15  # the scan itself is throttled to `watch_interval_seconds`
SWEEP_TICK_SECONDS = 60
BEAT_SCHEDULE = {
    "runs.sweep": {"task": "runs.sweep", "schedule": SWEEP_TICK_SECONDS},
    "maintenance.prune": {"task": "maintenance.prune", "schedule": crontab(hour="3", minute="0")},
    "schedule.tick": {"task": "schedule.tick", "schedule": SCHEDULE_TICK_SECONDS},
    "approvals.expire": {"task": "approvals.expire", "schedule": APPROVALS_TICK_SECONDS},
    "watch.scan": {"task": "watch.scan", "schedule": WATCH_TICK_SECONDS},
}


def create_app(settings: Settings) -> Celery:
    """Build the Celery application from the settings.

    Messages are acknowledged only once their work is done, and each worker takes
    one message at a time. If a whole worker disappears, Redis hands its message to
    another worker once the visibility timeout passes; a run whose worker died is
    otherwise recovered from its heartbeat by `runs.sweep` (§5.11). The
    tasks that run the agent go to the `runs` queue; everything else goes to
    `default`. Results are not kept: tasks report through the database.

    Args:
        settings: The agent's settings.

    Returns:
        The configured application.
    """
    app = Celery("fumbo_agent", include=list(TASK_MODULES))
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
        beat_schedule=BEAT_SCHEDULE,
    )
    return app


settings = load_settings()
app = create_app(settings)


@setup_logging.connect
def _use_json_logs(loglevel: int = logging.INFO, **_: object) -> None:
    configure_logging(loglevel)


@worker_init.connect
def _check_start_up(**_: object) -> None:
    """Stop the worker if the database, its management tables or the model aren't ready.

    Celery logs and ignores ordinary exceptions raised by signal handlers, so a
    failed check exits with `SystemExit`, which it lets through.
    """
    try:
        open_database(settings).dispose()
        prepare_checkpoints(str(settings.agent_database_url))
        make_model(settings.extraction_model, settings.environment)
    except (
        MissingManagementTablesError,
        SQLAlchemyError,
        psycopg.Error,
        ConfigurationError,
    ) as e:
        logger.critical("The worker can't start: %s", e)
        raise SystemExit(1) from e


@worker_shutting_down.connect
def _stop_runs(**_: object) -> None:
    """Have runs in progress stop after their current step, so a deploy doesn't wait for them."""
    shutdown.request_stop()
