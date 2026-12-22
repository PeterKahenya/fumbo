"""What the agent's tools and middleware know about the run they work for."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema

from crud.rows import SourceSection
from runtime import Runtime
from sources.wrap import SourceWrapper


class RunFailedError(Exception):
    """The run can't go on. The message, in plain words, becomes the run's reason."""


@dataclass(frozen=True)
class RunContext:
    """One run: its runtime, its id and its source."""

    runtime: Runtime
    run_id: UUID
    source: SourceWrapper
    sections: list[SourceSection]

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        """Have a tool's arguments validated without looking inside the context."""
        return core_schema.is_instance_schema(cls)
