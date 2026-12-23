"""Server-sent events (architecture §5.9)."""

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi.responses import StreamingResponse

HEARTBEAT = ": beat\n\n"
"""A comment, which browsers ignore. It keeps proxies from closing a quiet connection."""


def sse(data: str, *, id: int | None = None, event: str | None = None) -> str:
    """Write one event.

    Args:
        data: The event's content, on one line, as JSON is.
        id: What the browser sends back as `Last-Event-ID` when it reconnects.
        event: The event's name, for those that aren't plain messages.
    """
    lines = [f"data: {data}"]
    if event is not None:
        lines.insert(0, f"event: {event}")
    if id is not None:
        lines.insert(0, f"id: {id}")
    return "\n".join(lines) + "\n\n"


def sse_end(content: dict[str, Any]) -> str:
    """Write the event that says a stream is over, so the browser doesn't open it again."""
    return sse(json.dumps(content), event="end")


def sse_response(events: AsyncIterator[str]) -> StreamingResponse:
    """Stream events, telling proxies not to keep, squash or hold them back."""
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
