"""Following a run: its log so far, then what happens as it happens (architecture §5.9)."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from redis.exceptions import RedisError

from crud.runs import ACTIVE_STATUSES, get_status, list_events
from dependencies import has_role
from models import User
from models.runs import RunStatus
from runtime import Runtime, unit_of_work
from schema.runs import RunEventOut
from utils.live import Messages
from utils.sse import HEARTBEAT, sse, sse_end

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 15
BACKLOG_PAGE = 200  # how much of the log is in memory at a time


async def follow_run(runtime: Runtime, viewer: User, run_id: UUID, last: int) -> AsyncIterator[str]:
    """Yield a run's events after `last`, as server-sent events, until it has finished.

    The log is read at the start, at every heartbeat, and when a live event shows that one
    was missed. In between, no database connection is held.

    Args:
        runtime: The service's runtime.
        viewer: The admin who is watching. They are let go once they may no longer.
        run_id: The run, which exists.
        last: The number of the last event they already have.
    """
    try:
        # Following starts before the log is read, so nothing falls between the two.
        async with runtime.live.follow(run_id) as messages:
            while True:
                status = await _status_for(runtime, viewer, run_id)
                if status is None:
                    return
                finished = False
                async for event in _logged(runtime, run_id, last):
                    last = event.seq
                    finished = _finishes(event.type, event.payload)
                    stored = {"run_id": str(run_id)} | event.model_dump(mode="json")
                    yield sse(json.dumps(stored), id=last)
                if finished and status in ACTIVE_STATUSES:
                    continue  # it finished after its status was read
                if status not in ACTIVE_STATUSES:
                    yield sse_end({"status": status})
                    return
                beat_at = asyncio.get_running_loop().time() + HEARTBEAT_SECONDS
                async for message in _until(beat_at, messages):
                    if message is None:
                        return
                    published = json.loads(message)
                    seq = published.get("seq")
                    if seq is None:
                        yield sse(message)
                    elif seq == last + 1:
                        last = seq
                        yield sse(message, id=seq)
                        if _finishes(published["type"], published["payload"]):
                            break
                    elif seq > last:
                        break
                else:
                    yield HEARTBEAT
    except (RedisError, OSError) as e:
        logger.warning("A viewer of run %s was let go: %s", run_id, e)


async def _status_for(runtime: Runtime, viewer: User, run_id: UUID) -> RunStatus | None:
    """Return the run's status, or None if the viewer may no longer see it."""
    async with unit_of_work(runtime) as work:
        user = await work.session.get_one(User, viewer.id)
        if (
            not user.is_active
            or user.session_version != viewer.session_version
            or not has_role(user, "admin")
        ):
            return None
        return await get_status(work.session, run_id)


async def _logged(runtime: Runtime, run_id: UUID, last: int) -> AsyncIterator[RunEventOut]:
    """Yield the stored events after `last`, a page at a time."""
    has_more = True
    while has_more:
        async with unit_of_work(runtime) as work:
            events, has_more = await list_events(
                work.session, run_id, after=last, limit=BACKLOG_PAGE
            )
        for event in events:
            last = event.seq
            yield RunEventOut.model_validate(event)


def _finishes(type: str, payload: dict[str, Any]) -> bool:
    """Tell whether an event says that its run has finished."""
    return type == "status" and payload["status"] not in ACTIVE_STATUSES


async def _until(moment: float, messages: Messages) -> AsyncIterator[str | None]:
    """Yield messages as they come, until a moment on the event loop's clock."""
    while True:
        try:
            async with asyncio.timeout_at(moment):
                message = await messages.get()
        except TimeoutError:
            return
        yield message
