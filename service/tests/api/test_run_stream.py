"""Following a run live (spec 11, architecture §5.9)."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from redis.asyncio import Redis

from runtime import Runtime
from tests.conftest import TEST_ENVIRONMENT, Connection
from tests.factories import insert_event, insert_run, insert_task, value_of
from utils import live, run_stream
from utils.live import run_channel

DONE = {"status": "completed"}


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"], decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture(autouse=True)
def quick_heartbeat(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand in for 15 seconds, which the tests don't wait for."""
    monkeypatch.setattr(run_stream, "HEARTBEAT_SECONDS", 0.2)


def finish(postgresql: Connection, run_id: UUID) -> None:
    postgresql.execute("UPDATE management.runs SET status = 'completed' WHERE id = %s", [run_id])
    postgresql.commit()


async def publish(redis: Redis, run_id: UUID, seq: int, payload: Any, type: str = "status") -> None:
    message = {
        "run_id": str(run_id),
        "seq": seq,
        "type": type,
        "payload": payload,
        "created_at": datetime.now(UTC).isoformat(),
    }
    await redis.publish(run_channel(run_id), json.dumps(message))


async def until_followed(redis: Redis, run_id: UUID) -> None:
    async with asyncio.timeout(5):
        while dict(await redis.pubsub_numsub(run_channel(run_id))) != {run_channel(run_id): 1}:
            await asyncio.sleep(0.01)


def messages(response: httpx.Response) -> list[dict[str, Any]]:
    """The events of a finished stream, each with its data parsed."""
    parsed = []
    for block in response.text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if line[:1] != ":")
        if fields:
            parsed.append(fields | {"data": json.loads(fields["data"])})
    return parsed


def seqs(response: httpx.Response) -> list[int]:
    return [int(message["id"]) for message in messages(response) if "id" in message]


async def test_a_finished_run_is_replayed_from_where_the_viewer_was(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="completed")
    for seq in (1, 2):
        insert_event(postgresql, run_id, seq, {"text": f"Step {seq}\n\nmore"})
    insert_event(postgresql, run_id, 3, DONE, "status")

    response = await admin.get(f"/api/runs/{run_id}/stream", headers={"Last-Event-ID": "1"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache, no-transform"
    assert seqs(response) == [2, 3]
    first = messages(response)[0]["data"]
    assert (first["seq"], first["type"], first["run_id"]) == (2, "message", str(run_id))
    assert first["payload"] == {"text": "Step 2\n\nmore"}
    assert messages(response)[-1] == {"event": "end", "data": DONE}


async def test_a_run_that_finishes_while_its_log_is_read_still_ends_the_stream(
    admin: httpx.AsyncClient, postgresql: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_stream, "HEARTBEAT_SECONDS", 60)
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")
    insert_event(postgresql, run_id, 1, DONE, "status")
    read_status = run_stream._status_for

    async def _finishes_just_after(*args: Any) -> Any:
        status = await read_status(*args)
        finish(postgresql, run_id)
        return status

    monkeypatch.setattr(run_stream, "_status_for", _finishes_just_after)

    response = await asyncio.wait_for(admin.get(f"/api/runs/{run_id}/stream"), 5)

    assert messages(response)[-1] == {"event": "end", "data": DONE}


async def test_a_viewer_too_far_behind_is_disconnected(
    admin: httpx.AsyncClient,
    postgresql: Connection,
    redis: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(live, "MAX_WAITING_MESSAGES", 0)
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    await publish(redis, run_id, 1, {"text": "1"}, "message")

    assert messages(await asyncio.wait_for(watching, 5)) == []


async def test_a_long_log_is_sent_whole(
    admin: httpx.AsyncClient, postgresql: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_stream, "BACKLOG_PAGE", 2)
    run_id = insert_run(postgresql, insert_task(postgresql), status="completed")
    for seq in range(1, 6):
        insert_event(postgresql, run_id, seq, {"text": str(seq)})

    assert seqs(await admin.get(f"/api/runs/{run_id}/stream")) == [1, 2, 3, 4, 5]


async def test_live_events_follow_the_stored_ones_without_repeats(
    admin: httpx.AsyncClient,
    postgresql: Connection,
    redis: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(run_stream, "HEARTBEAT_SECONDS", 60)
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")
    insert_event(postgresql, run_id, 1, {"status": "running"}, "status")

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    await publish(redis, run_id, 1, {"status": "running"})
    insert_event(postgresql, run_id, 2, {"text": "Reading"})
    await publish(redis, run_id, 2, {"text": "Reading"}, "message")
    await publish(redis, run_id, 2, {"text": "Reading"}, "message")
    finish(postgresql, run_id)
    insert_event(postgresql, run_id, 3, DONE, "status")
    await publish(redis, run_id, 3, DONE)

    response = await asyncio.wait_for(watching, 5)
    assert seqs(response) == [1, 2, 3]
    assert messages(response)[-1] == {"event": "end", "data": DONE}


async def test_an_event_that_was_published_late_or_never_is_read_from_the_log(
    admin: httpx.AsyncClient, postgresql: Connection, redis: Redis
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    for seq in (1, 2):
        insert_event(postgresql, run_id, seq, {"text": str(seq)})
    await publish(redis, run_id, 2, {"text": "2"}, "message")
    await publish(redis, run_id, 1, {"text": "1"}, "message")
    insert_event(postgresql, run_id, 3, DONE, "status")
    finish(postgresql, run_id)

    assert seqs(await asyncio.wait_for(watching, 5)) == [1, 2, 3]


async def test_tokens_pass_through(
    admin: httpx.AsyncClient, postgresql: Connection, redis: Redis
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")
    token = {"run_id": str(run_id), "type": "token", "text": "Rea"}

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    await redis.publish(run_channel(run_id), json.dumps(token))
    await asyncio.sleep(0.1)
    finish(postgresql, run_id)

    assert messages(await asyncio.wait_for(watching, 5))[0] == {"data": token}


async def test_a_quiet_stream_beats_and_ends_when_the_run_has_finished(
    admin: httpx.AsyncClient, postgresql: Connection, redis: Redis
) -> None:
    """A run cancelled before it started writes no event that says so."""
    run_id = insert_run(postgresql, insert_task(postgresql))

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    await asyncio.sleep(0.5)
    assert not watching.done()
    await admin.post(f"/api/runs/{run_id}/cancel")

    response = await asyncio.wait_for(watching, 5)
    assert response.text.count(": beat\n\n") >= 2
    assert messages(response) == [{"event": "end", "data": {"status": "cancelled"}}]


@pytest.mark.parametrize(
    "change", ["role = 'explorer'", "is_active = false", "session_version = 2"]
)
async def test_a_viewer_who_loses_access_is_let_go(
    admin: httpx.AsyncClient, postgresql: Connection, redis: Redis, change: str
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    postgresql.execute(f"UPDATE management.users SET {change}")
    postgresql.commit()

    assert messages(await asyncio.wait_for(watching, 5)) == []


async def test_no_database_connection_is_held_while_streaming(
    admin: httpx.AsyncClient,
    app: FastAPI,
    postgresql: Connection,
    redis: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(run_stream, "HEARTBEAT_SECONDS", 60)
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")
    runtime: Runtime = app.state.runtime

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    async with asyncio.timeout(5):
        while "Current Checked out connections: 0" not in runtime.engine.pool.status():
            await asyncio.sleep(0.01)
    assert not watching.done()
    finish(postgresql, run_id)
    insert_event(postgresql, run_id, 1, DONE, "status")
    await publish(redis, run_id, 1, DONE)

    assert seqs(await asyncio.wait_for(watching, 5)) == [1]


async def test_a_stream_ends_when_redis_cannot_be_reached(
    admin: httpx.AsyncClient, app: FastAPI, postgresql: Connection
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")
    runtime: Runtime = app.state.runtime
    runtime.redis.connection_pool.connection_kwargs["port"] = 1

    response = await admin.get(f"/api/runs/{run_id}/stream")

    assert (response.status_code, messages(response)) == (200, [])


async def test_a_viewer_who_leaves_is_forgotten(
    admin: httpx.AsyncClient, postgresql: Connection, redis: Redis
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")

    watching = asyncio.create_task(admin.get(f"/api/runs/{run_id}/stream"))
    await until_followed(redis, run_id)
    watching.cancel()

    async with asyncio.timeout(5):
        while dict(await redis.pubsub_numsub(run_channel(run_id))) != {run_channel(run_id): 0}:
            await asyncio.sleep(0.01)
    assert value_of(postgresql, "SELECT status::text FROM management.runs") == "running"


async def test_an_unknown_run_cannot_be_followed(admin: httpx.AsyncClient) -> None:
    assert (await admin.get(f"/api/runs/{uuid4()}/stream")).status_code == 404
