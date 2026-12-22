"""The Celery application's settings (architecture §5.3, §5.11)."""

import logging

import pytest
from celery import Celery
from celery.signals import setup_logging, worker_init, worker_shutting_down

import main
import shutdown
from config import Settings, load_settings
from logs import JsonFormatter
from main import create_app
from tests.conftest import Connection


@pytest.fixture
def app() -> Celery:
    return create_app(load_settings())


def test_messages_are_acknowledged_after_the_work_is_done(app: Celery) -> None:
    assert app.conf.task_acks_late is True
    assert app.conf.worker_prefetch_multiplier == 1


def test_a_long_run_is_never_redelivered_to_a_second_worker(app: Celery) -> None:
    assert app.conf.broker_transport_options["visibility_timeout"] == 3 * 60 * 60


def test_the_broker_is_redis_from_the_settings(app: Celery) -> None:
    assert app.conf.broker_url == "redis://localhost:6379/15"


def test_messages_are_json(app: Celery) -> None:
    assert app.conf.task_serializer == "json"
    assert app.conf.accept_content == ["json"]


@pytest.mark.parametrize("task", ["runs.execute", "runs.resume", "runs.recover", "runs.rollback"])
def test_tasks_that_run_the_agent_go_to_the_runs_queue(app: Celery, task: str) -> None:
    assert app.amqp.router.route({}, task)["queue"].name == "runs"


@pytest.mark.parametrize(
    "task", ["runs.dispatch", "runs.sweep", "watch.scan", "schedule.tick", "notify.email"]
)
def test_every_other_task_goes_to_the_default_queue(app: Celery, task: str) -> None:
    assert app.amqp.router.route({}, task)["queue"].name == "default"


# --- Start-up ----------------------------------------------------------------------------


def test_the_worker_starts_when_the_database_and_model_are_ready(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "settings", settings)

    worker_init.send(sender=None)


def test_the_worker_stops_at_start_up_when_management_tables_are_missing(
    postgresql: Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    postgresql.execute("DROP TABLE management.run_events")
    postgresql.commit()
    monkeypatch.setattr(main, "settings", settings)

    with pytest.raises(SystemExit):
        worker_init.send(sender=None)
    assert "management tables are missing: run_events" in caplog.text


def test_the_worker_stops_at_start_up_when_the_database_cannot_be_reached(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    unreachable = "postgresql+psycopg://fumbo_agent@127.0.0.1:1/fumbo"
    monkeypatch.setattr(
        main, "settings", settings.model_copy(update={"agent_database_url": unreachable})
    )

    with pytest.raises(SystemExit):
        worker_init.send(sender=None)


def test_the_worker_stops_at_start_up_when_the_model_setting_is_wrong(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        main, "settings", settings.model_copy(update={"extraction_model": "nope:x"})
    )

    with pytest.raises(SystemExit):
        worker_init.send(sender=None)


@pytest.mark.usefixtures("restore_root_logging")
def test_celery_logs_json_at_the_level_it_was_started_with() -> None:
    setup_logging.send(sender=None, loglevel=logging.WARNING)

    root = logging.getLogger()
    assert root.level == logging.WARNING
    assert isinstance(root.handlers[0].formatter, JsonFormatter)


def test_the_worker_registers_the_task_names_the_service_sends() -> None:
    app = create_app(load_settings())

    app.loader.import_default_modules()

    assert {"runs.dispatch", "runs.execute"} <= set(app.tasks)


def test_beat_starts_the_schedule_every_minute_and_the_watch_every_15_seconds() -> None:
    schedule = create_app(load_settings()).conf.beat_schedule

    assert schedule["schedule.tick"] == {"task": "schedule.tick", "schedule": 60}
    assert schedule["watch.scan"] == {"task": "watch.scan", "schedule": 15}


def test_the_worker_registers_the_trigger_and_email_tasks() -> None:
    app = create_app(load_settings())

    app.loader.import_default_modules()

    assert {"schedule.tick", "watch.scan", "notify.email"} <= set(app.tasks)


def test_shutting_down_tells_runs_in_progress_to_stop() -> None:
    try:
        worker_shutting_down.send(sender=None, sig="SIGTERM", how="Warm", exitcode=0)

        assert shutdown.is_stopping()
    finally:
        shutdown.clear()


@pytest.mark.parametrize("task", ["runs.sweep", "approvals.expire", "maintenance.prune"])
def test_beat_starts_the_recurring_upkeep(app: Celery, task: str) -> None:
    assert app.conf.beat_schedule[task]["task"] == task


def test_every_scheduled_or_routed_task_exists(app: Celery) -> None:
    app.loader.import_default_modules()

    assert {entry["task"] for entry in app.conf.beat_schedule.values()} <= set(app.tasks)
