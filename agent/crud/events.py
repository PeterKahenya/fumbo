"""The run log: events numbered 1, 2, 3 within a run and published after commit (§5.9)."""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import func, insert, select

from runtime import Work

type EventType = Literal[
    "status",
    "message",
    "tool_call",
    "tool_result",
    "plan",
    "values",
    "approval",
    "error",
    "summary",
    "rollback",
]


@dataclass(frozen=True)
class RunEvent:
    """One stored entry of a run's log."""

    run_id: UUID
    seq: int
    type: EventType
    payload: dict[str, JsonValue]
    created_at: datetime


def run_channel(run_id: UUID) -> str:
    """Return the Redis channel live viewers of a run subscribe to."""
    return f"fumbo:runs:{run_id}"


def append_event(
    work: Work, run_id: UUID, type: EventType, payload: dict[str, JsonValue]
) -> RunEvent:
    """Store the next event of a run and publish it once the transaction commits.

    The run's row is locked until commit, so events written at the same moment
    still get consecutive numbers with no gaps.

    Args:
        work: The unit of work to store the event in.
        run_id: The run the event belongs to.
        type: The kind of event.
        payload: The event's JSON content. It's stored and published as is.

    Returns:
        The stored event.
    """
    runs, events = work.tables.runs, work.tables.run_events
    work.connection.execute(
        select(runs.c.id).where(runs.c.id == run_id).with_for_update(key_share=True)
    )
    seq = work.connection.scalar(
        select(func.coalesce(func.max(events.c.seq), 0) + 1).where(events.c.run_id == run_id)
    )
    created_at = work.connection.scalar(
        insert(events)
        .values(run_id=run_id, seq=seq, type=type, payload=payload)
        .returning(events.c.created_at)
    )
    event = RunEvent(run_id=run_id, seq=seq, type=type, payload=payload, created_at=created_at)
    work.publish(run_channel(run_id), _encode(event))
    return event


def _encode(event: RunEvent) -> str:
    return json.dumps(
        {
            "run_id": str(event.run_id),
            "seq": event.seq,
            "type": event.type,
            "payload": event.payload,
            "created_at": event.created_at.isoformat(),
        }
    )
