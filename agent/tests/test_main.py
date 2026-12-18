"""The Celery application's settings (architecture §5.3, §5.11)."""

import pytest
from celery import Celery

from config import load_settings
from main import create_app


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


@pytest.mark.parametrize("task", ["runs.execute", "runs.resume", "runs.rollback"])
def test_tasks_that_run_the_agent_go_to_the_runs_queue(app: Celery, task: str) -> None:
    assert app.amqp.router.route({}, task)["queue"].name == "runs"


@pytest.mark.parametrize(
    "task", ["runs.dispatch", "runs.sweep", "watch.scan", "schedule.tick", "notify.email"]
)
def test_every_other_task_goes_to_the_default_queue(app: Celery, task: str) -> None:
    assert app.amqp.router.route({}, task)["queue"].name == "default"
