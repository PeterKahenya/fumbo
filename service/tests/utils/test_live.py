"""One Redis subscription, shared by everyone who follows a run (architecture §5.9)."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import ConnectionError as RedisConnectionError

from tests.conftest import TEST_ENVIRONMENT
from utils import live
from utils.live import LiveRuns, run_channel


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"], decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
async def runs(redis: Redis) -> AsyncIterator[LiveRuns]:
    opened = LiveRuns(redis)
    yield opened
    await opened.close()


async def is_subscribed(redis: Redis, run_id: UUID) -> bool:
    return dict(await redis.pubsub_numsub(run_channel(run_id))) == {run_channel(run_id): 1}


async def eventually(condition: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(5):
        while not await condition():
            await asyncio.sleep(0.01)


async def test_everyone_following_a_run_shares_one_subscription(
    redis: Redis, runs: LiveRuns
) -> None:
    run_id = uuid4()
    async with runs.follow(run_id) as one, runs.follow(run_id) as other:
        assert await is_subscribed(redis, run_id)
        await redis.publish(run_channel(run_id), "hello")

        async with asyncio.timeout(5):
            assert (await one.get(), await other.get()) == ("hello", "hello")


async def test_a_message_reaches_only_those_who_follow_its_run(
    redis: Redis, runs: LiveRuns
) -> None:
    run_id, other_id = uuid4(), uuid4()
    async with runs.follow(run_id) as one, runs.follow(other_id) as other:
        await redis.publish(run_channel(run_id), "for one")
        await redis.publish(run_channel(other_id), "for other")

        async with asyncio.timeout(5):
            assert (await one.get(), await other.get()) == ("for one", "for other")


async def test_the_subscription_ends_with_its_last_follower_and_can_start_again(
    redis: Redis, runs: LiveRuns
) -> None:
    run_id = uuid4()
    async with runs.follow(run_id):
        pass

    async def _ended() -> bool:
        return not await is_subscribed(redis, run_id)

    await eventually(_ended)
    async with runs.follow(run_id) as messages:
        await redis.publish(run_channel(run_id), "again")
        async with asyncio.timeout(5):
            assert await messages.get() == "again"


async def test_someone_who_comes_as_the_last_one_leaves_misses_nothing(
    redis: Redis, runs: LiveRuns
) -> None:
    run_id = uuid4()
    for number in range(20):
        async with runs.follow(run_id) as messages:
            await redis.publish(run_channel(run_id), str(number))
            async with asyncio.timeout(5):
                assert await messages.get() == str(number)


async def test_a_follower_who_falls_too_far_behind_is_let_go(
    redis: Redis, runs: LiveRuns, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live, "MAX_WAITING_MESSAGES", 2)
    run_id = uuid4()
    async with runs.follow(run_id) as slow, runs.follow(run_id) as quick:
        async with asyncio.timeout(5):
            for number in range(3):
                await redis.publish(run_channel(run_id), str(number))
                assert await quick.get() == str(number)

        assert (slow.qsize(), await slow.get()) == (1, None)


async def test_followers_are_let_go_when_redis_is_lost(
    redis: Redis, runs: LiveRuns, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = uuid4()

    async def _broken(*_: object, **__: object) -> None:
        raise RedisConnectionError("The connection was closed.")

    async with runs.follow(run_id) as messages:
        monkeypatch.setattr(PubSub, "get_message", _broken)
        await redis.publish(run_channel(run_id), "the last to arrive")
        async with asyncio.timeout(5):
            assert await messages.get() == "the last to arrive"
            assert await messages.get() is None
    monkeypatch.undo()

    async with runs.follow(run_id) as messages:
        await redis.publish(run_channel(run_id), "found")
        async with asyncio.timeout(5):
            assert await messages.get() == "found"
