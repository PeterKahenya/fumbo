"""The tasks the service sends reach the queues the agent's workers listen on."""

import json
import time
import uuid
from collections.abc import Iterator

import pytest
import redis
from kombu.exceptions import OperationalError

from celery_client import CelerySender, create_celery
from tests.conftest import TEST_ENVIRONMENT


@pytest.fixture
def queue_prefix() -> Iterator[str]:
    """Queues of this test's own, deleted afterwards."""
    prefix = f"fumbo-test-{uuid.uuid4().hex}:"
    yield prefix
    with redis.Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"]) as client:
        for key in client.scan_iter(f"{prefix}*"):
            client.delete(key)


@pytest.mark.parametrize(
    ("task", "queue"),
    [
        ("runs.dispatch", "default"),
        ("runs.plan_rollback", "default"),
        ("runs.resume", "runs"),
        ("runs.rollback", "runs"),
    ],
)
def test_each_task_goes_to_the_queue_the_agent_expects(
    queue_prefix: str, task: str, queue: str
) -> None:
    app = create_celery(TEST_ENVIRONMENT["REDIS_URL"])
    app.conf.broker_transport_options = {"global_keyprefix": queue_prefix}

    CelerySender(app).send(task, "0198-an-id")

    with redis.Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"]) as client:
        [message] = client.lrange(f"{queue_prefix}{queue}", 0, -1)
    assert json.loads(message)["headers"]["task"] == task
    assert json.loads(message)["headers"]["argsrepr"] == "('0198-an-id',)"


def test_a_broker_that_is_down_is_noticed_within_two_seconds() -> None:
    sender = CelerySender(create_celery("redis://localhost:1/0"))
    started = time.monotonic()

    with pytest.raises(OperationalError):
        sender.send("runs.dispatch", "0198-an-id")

    assert time.monotonic() - started < 2
