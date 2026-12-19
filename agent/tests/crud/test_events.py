"""The run log: events numbered without gaps and published once they're stored (§5.9)."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
import redis

from crud.events import append_event, run_channel
from runtime import RedisPublisher, Runtime, unit_of_work
from tests.conftest import TEST_ENVIRONMENT, Connection
from tests.doubles import RecordingPublisher
from tests.factories import insert_run, insert_task

REDIS_DEADLINE_SECONDS = 5


def _seqs(postgresql: Connection, run_id: object) -> list[int]:
    rows = postgresql.execute(
        "SELECT seq FROM management.run_events WHERE run_id = %s ORDER BY seq", [run_id]
    ).fetchall()
    return [row[0] for row in rows]


def test_events_of_a_run_are_numbered_from_one_without_gaps(
    postgresql: Connection, runtime: Runtime
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql))

    for status in ("running", "completed"):
        with unit_of_work(runtime) as work:
            append_event(work, run_id, "status", {"status": status})

    assert _seqs(postgresql, run_id) == [1, 2]


def test_events_written_at_the_same_moment_still_have_no_gaps(
    postgresql: Connection, runtime: Runtime
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql))

    def write(index: int) -> None:
        with unit_of_work(runtime) as work:
            append_event(work, run_id, "message", {"index": index})

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(write, range(8)))

    assert _seqs(postgresql, run_id) == list(range(1, 9))


def test_an_event_is_published_on_the_runs_channel_after_it_commits(
    postgresql: Connection, runtime: Runtime, publisher: RecordingPublisher
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql))

    with unit_of_work(runtime) as work:
        event = append_event(work, run_id, "status", {"status": "running"})
        assert publisher.messages == []

    channel, message = publisher.messages[0]
    assert channel == f"fumbo:runs:{run_id}" == run_channel(run_id)
    assert json.loads(message) == {
        "run_id": str(run_id),
        "seq": 1,
        "type": "status",
        "payload": {"status": "running"},
        "created_at": event.created_at.isoformat(),
    }


def test_an_event_whose_transaction_rolls_back_is_neither_stored_nor_published(
    postgresql: Connection, runtime: Runtime, publisher: RecordingPublisher
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql))

    def append_then_fail() -> None:
        with unit_of_work(runtime) as work:
            append_event(work, run_id, "status", {"status": "running"})
            raise ZeroDivisionError

    with pytest.raises(ZeroDivisionError):
        append_then_fail()

    assert publisher.messages == []
    assert _seqs(postgresql, run_id) == []


def test_events_reach_redis_subscribers(postgresql: Connection, runtime: Runtime) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql))
    client = redis.Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"])
    subscription = client.pubsub(ignore_subscribe_messages=True)
    subscription.subscribe(run_channel(run_id))
    live = runtime.__class__(
        settings=runtime.settings,
        database=runtime.database,
        publisher=RedisPublisher(client),
        sender=runtime.sender,
    )

    try:
        with unit_of_work(live) as work:
            append_event(work, run_id, "status", {"status": "running"})
        received = None
        deadline = time.monotonic() + REDIS_DEADLINE_SECONDS
        while received is None and time.monotonic() < deadline:
            received = subscription.get_message(timeout=0.5)
    finally:
        subscription.close()
        client.close()

    assert received is not None
    assert json.loads(received["data"])["seq"] == 1


def test_a_publish_that_fails_does_not_lose_the_stored_event(
    postgresql: Connection, runtime: Runtime
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql))
    unreachable = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    live = runtime.__class__(
        settings=runtime.settings,
        database=runtime.database,
        publisher=RedisPublisher(unreachable),
        sender=runtime.sender,
    )

    with unit_of_work(live) as work:
        append_event(work, run_id, "status", {"status": "running"})

    assert _seqs(postgresql, run_id) == [1]
