"""What the agent's tools and middleware know about the run they work for."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema
from sqlalchemy import select

import shutdown
from crud.rows import SourceSection
from runtime import Runtime, Work
from sources.wrap import SourceWrapper


class RunCancelledError(Exception):
    """An admin asked for the run to be cancelled."""


class RunTakenOverError(Exception):
    """The run is no longer this worker's: it ended, or another worker carries on with it."""


class WorkerStoppingError(Exception):
    """The worker is shutting down, so another one should carry on with the run."""


class RunFailedError(Exception):
    """The run can't go on. The message, in plain words, becomes the run's reason."""


@dataclass(frozen=True)
class RunContext:
    """One run: its runtime, its id and its source."""

    runtime: Runtime
    run_id: UUID
    attempt: int
    """How many times the run was recovered when this worker took it."""
    source: SourceWrapper
    sections: list[SourceSection]

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        """Have a tool's arguments validated without looking inside the context."""
        return core_schema.is_instance_schema(cls)


def check_may_continue(work: Work, run_id: UUID, attempt: int, *, lock: bool = False) -> None:
    """Stop a run between two steps if it shouldn't go on.

    Args:
        work: The unit of work.
        run_id: The run.
        attempt: How many times the run was recovered when this worker took it.
        lock: Hold the run's row until commit, so that a cancel request made now waits.

    Raises:
        RunTakenOverError: If the run ended or another worker carries on with it.
        RunCancelledError: If an admin asked to cancel it.
        WorkerStoppingError: If this worker is shutting down.
    """
    runs = work.tables.runs
    query = select(runs.c.status, runs.c.recoveries, runs.c.cancel_requested_at).where(
        runs.c.id == run_id
    )
    run = work.connection.execute(query.with_for_update(key_share=True) if lock else query).one()
    if run.status != "running" or run.recoveries != attempt:
        raise RunTakenOverError
    if run.cancel_requested_at is not None:
        raise RunCancelledError
    if shutdown.is_stopping():
        raise WorkerStoppingError
