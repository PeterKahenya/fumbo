"""A smoke test through a real Celery worker and Redis broker (plan §2.3)."""

import time
from collections.abc import Iterator
from dataclasses import replace

import pytest
from celery import Celery
from celery.contrib.testing.worker import start_worker

import main
import tasks.runs  # noqa: F401 - registers the runs tasks with the app
from main import create_app
from runtime import CelerySender, Runtime, install_runtime
from tests.conftest import Connection
from tests.factories import insert_run, insert_task

WORKER_DEADLINE_SECONDS = 20


@pytest.fixture
def worker_app(
    runtime: Runtime, monkeypatch: pytest.MonkeyPatch, restore_root_logging: None
) -> Iterator[Celery]:
    """A Celery app on the test broker, with a live worker consuming both queues.

    A worker sets the level of the root logger, which would silence the tests that follow.
    """
    monkeypatch.setattr(main, "settings", runtime.settings)  # for the start-up check
    app = create_app(runtime.settings)
    app.conf.update(task_always_eager=False)
    app.control.purge()
    install_runtime(replace(runtime, sender=CelerySender(app)))
    with start_worker(
        app, queues=["runs", "default"], perform_ping_check=False, shutdown_timeout=10
    ):
        yield app
    install_runtime(None)


def test_a_dispatched_run_completes_through_a_real_worker(
    postgresql: Connection, worker_app: Celery
) -> None:
    task_id = insert_task(postgresql)
    run_id = insert_run(postgresql, task_id)

    worker_app.send_task("runs.dispatch", args=[str(task_id)])

    deadline = time.monotonic() + WORKER_DEADLINE_SECONDS
    status = None
    while time.monotonic() < deadline:
        row = postgresql.execute(
            "SELECT status FROM management.runs WHERE id = %s", [run_id]
        ).fetchone()
        postgresql.commit()
        status = row[0] if row else None
        if status == "completed":
            break
        time.sleep(0.2)
    assert status == "completed"
