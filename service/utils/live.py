"""Live messages about runs, from one Redis subscription per process (architecture §5.9)."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

MAX_WAITING_MESSAGES = 1000  # a viewer this far behind reconnects and reads the log instead

type Messages = asyncio.Queue[str | None]
"""A follower's messages, in order. None is the last: they have been let go."""


def run_channel(run_id: UUID) -> str:
    """Return the channel the agent publishes a run's events and tokens on."""
    return f"fumbo:runs:{run_id}"


class LiveRuns:
    """Shares one Redis connection among everyone who follows a run in this process."""

    def __init__(self, redis: Redis) -> None:
        """Connect only once someone follows a run."""
        self._redis = redis
        self._pubsub: PubSub | None = None
        self._reader: asyncio.Task[None] | None = None
        self._followers: dict[str, set[Messages]] = {}
        self._confirmed: dict[str, asyncio.Event] = {}
        self._changing = asyncio.Lock()  # one subscribe or unsubscribe at a time
        self._leaving: set[asyncio.Task[None]] = set()

    @asynccontextmanager
    async def follow(self, run_id: UUID) -> AsyncIterator[Messages]:
        """Collect everything published about a run from now on.

        Raises:
            RedisError: If Redis can't be reached.
        """
        channel = run_channel(run_id)
        messages: Messages = asyncio.Queue()
        self._followers.setdefault(channel, set()).add(messages)
        try:
            async with self._changing:
                confirmed = self._confirmed.get(channel) or await self._subscribe(channel)
            await confirmed.wait()
            yield messages
        finally:
            # Nothing is awaited here: a viewer who left has their request cancelled.
            self._leave(channel, messages)

    async def close(self) -> None:
        """Let every follower go and close the connection."""
        if self._reader is not None:
            self._reader.cancel()
            await asyncio.wait([self._reader])

    async def _subscribe(self, channel: str) -> asyncio.Event:
        """Subscribe, and return the event that Redis's confirmation sets."""
        pubsub = self._pubsub = self._pubsub or self._redis.pubsub()
        await pubsub.subscribe(channel)
        confirmed = self._confirmed[channel] = asyncio.Event()
        self._reader = self._reader or asyncio.create_task(self._read(pubsub))
        return confirmed

    def _leave(self, channel: str, messages: Messages) -> None:
        followers = self._followers.get(channel)
        if followers is None:
            return  # they had been let go, and everyone after them has left
        followers.discard(messages)
        if not followers:
            del self._followers[channel]
            task = asyncio.create_task(self._unsubscribe(channel))
            self._leaving.add(task)
            task.add_done_callback(self._leaving.discard)

    async def _unsubscribe(self, channel: str) -> None:
        async with self._changing:
            if channel in self._followers or self._confirmed.pop(channel, None) is None:
                return  # someone new follows the run, or the connection is gone
            if self._pubsub is not None:
                await self._pubsub.unsubscribe(channel)

    async def _read(self, pubsub: PubSub) -> None:
        """Hand each message to those who follow its channel, until the connection is lost."""
        try:
            while True:
                message = await pubsub.get_message(timeout=None)
                if message is None:
                    continue
                channel = message["channel"]
                if message["type"] == "subscribe" and channel in self._confirmed:
                    self._confirmed[channel].set()
                elif message["type"] == "message":
                    self._deliver(channel, message["data"])
        except (RedisError, OSError) as e:
            logger.warning("Lost the connection for live runs: %s", e)
        finally:
            # Everyone reconnects, and reads what they missed from the log.
            self._pubsub = self._reader = None
            for followers in self._followers.values():
                for messages in followers:
                    messages.put_nowait(None)
            for confirmed in self._confirmed.values():
                confirmed.set()
            self._confirmed.clear()
            await pubsub.aclose()

    def _deliver(self, channel: str, data: str) -> None:
        for messages in list(self._followers.get(channel, ())):
            if messages.qsize() < MAX_WAITING_MESSAGES:
                messages.put_nowait(data)
                continue
            self._followers[channel].discard(messages)
            while not messages.empty():
                messages.get_nowait()
            messages.put_nowait(None)
