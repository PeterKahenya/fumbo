"""What the service's requests share, and the unit of work each one runs in."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from kombu.exceptions import OperationalError
from langchain_core.language_models import BaseChatModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from config import Settings
from utils.live import LiveRuns

logger = logging.getLogger(__name__)


@runtime_checkable  # LangChain checks what tools are given, and this is part of it
class Sender(Protocol):
    """Sends a task to the agent's workers."""

    def send(self, name: str, *args: str) -> None:
        """Queue the task called `name`."""


@dataclass(frozen=True)
class Runtime:
    """The connections and settings of one running service."""

    settings: Settings
    engine: AsyncEngine
    """Connects as `fumbo_service`, for the management tables."""
    reader: AsyncEngine
    """Connects as `fumbo_reader`, which can only read extracted data."""
    sessions: async_sessionmaker[AsyncSession]
    redis: Redis
    live: LiveRuns
    """What is happening in runs right now."""
    sender: Sender
    assistant: BaseChatModel
    """The language model that answers questions and suggests layouts."""
    redis_prefix: str = "fumbo"
    """In front of every Redis key the service writes."""

    async def close(self) -> None:
        """Close every connection."""
        await self.live.close()
        await self.engine.dispose()
        await self.reader.dispose()
        await self.redis.aclose()


@dataclass
class Work:
    """One transaction on the management tables, and the tasks to send once it commits."""

    session: AsyncSession
    _tasks: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)

    def send(self, name: str, *args: str) -> None:
        """Queue a task for the agent when the transaction commits, and only then."""
        self._tasks.append((name, args))


@asynccontextmanager
async def unit_of_work(runtime: Runtime) -> AsyncIterator[Work]:
    """Run a block in one transaction, then send the tasks it asked for.

    A block that is about to wait for something slow can commit first, to let go of its
    database connection. What it does afterwards is a transaction of its own.

    A broker that can't be reached is logged, not raised: the work is already saved, and
    the agent's sweep sends lost messages again (architecture §5.3).

    Args:
        runtime: The service's runtime.
    """
    async with runtime.sessions() as session:  # closing it undoes what wasn't committed
        work = Work(session)
        yield work
        await session.commit()
    for name, args in work._tasks:
        try:
            await asyncio.to_thread(runtime.sender.send, name, *args)
        except (OperationalError, OSError):
            logger.exception("Couldn't send %s; the agent's sweep will send it again", name)
