"""Sending tasks to the agent by name. The service never imports the agent's code (§3.3)."""

from celery import Celery

DEFAULT_QUEUE = "default"
RUNS_QUEUE = "runs"
RUNS_QUEUE_TASKS = ("runs.resume", "runs.rollback")  # the agent's long-running work
BROKER_TIMEOUT_SECONDS = 2  # a request waits for this; a lost message is sent again by the sweep


class CelerySender:
    """Sends tasks through Celery."""

    def __init__(self, app: Celery) -> None:
        """Send through `app`."""
        self._app = app

    def send(self, name: str, *args: str) -> None:
        """Queue the task called `name`.

        Raises:
            kombu.exceptions.OperationalError: If the broker can't be reached.
        """
        self._app.send_task(name, args=args, retry=False)


def create_celery(redis_url: str) -> Celery:
    """Build the Celery app used only to send tasks, routed as the agent's workers expect."""
    app = Celery("fumbo_service")
    app.conf.update(
        broker_url=redis_url,
        broker_transport_options={
            "socket_timeout": BROKER_TIMEOUT_SECONDS,
            "socket_connect_timeout": BROKER_TIMEOUT_SECONDS,
            # Without these, Kombu tries again for several seconds even when told not to.
            "max_retries": 1,
            "interval_start": 0,
            "interval_step": 0,
            "interval_max": 0,
        },
        task_ignore_result=True,
        task_serializer="json",
        task_default_queue=DEFAULT_QUEUE,
        task_routes={name: {"queue": RUNS_QUEUE} for name in RUNS_QUEUE_TASKS},
    )
    return app
