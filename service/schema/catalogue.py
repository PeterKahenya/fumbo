"""Extracted tables, as people find and read about them (spec 13)."""

import re
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel

from models import DataColumn
from models.settings import TableVisibility
from schema.base import Body
from schema.runs import RunName

_DECIMALS_RE = re.compile(r"NUMERIC\(\d+,\s*(\d+)\)")


class TableRef(BaseModel):
    """A table, by the name people know."""

    id: UUID
    title: str


class TaskRef(BaseModel):
    """A task that fills a table."""

    id: UUID
    name: str


class TableSummary(TableRef):
    """A table, as the catalogue shows it."""

    description: str
    visibility: TableVisibility | None
    """Who can see it; only admins are told."""
    filled_by: list[TaskRef]
    column_count: int
    row_count: int
    row_count_is_estimate: bool
    last_changed_at: datetime


class TableList(BaseModel):
    """The tables someone may see."""

    tables: list[TableSummary]


class ColumnOut(BaseModel):
    """What a column holds and how it's written. Its stored name is never shown."""

    id: UUID
    title: str
    description: str
    type: str
    format: str | None
    """Of text: `date`, `date-time`, `time` or `uuid`."""
    decimals: int | None
    """How many decimals its numbers have, if that is fixed."""
    is_key: bool
    is_required: bool
    refers_to: TableRef | None
    """The table its values refer to, if the reader may see it."""

    @classmethod
    def of(cls, column: DataColumn, refers_to: TableRef | None = None) -> Self:
        """Describe a stored column."""
        decimals = _DECIMALS_RE.fullmatch(column.sql_type)
        return cls(
            id=column.id,
            title=column.title,
            description=column.description,
            type=column.json_type,
            format=column.format,
            decimals=int(decimals[1]) if decimals else None,
            is_key=column.is_primary_key,
            is_required=not column.nullable,
            refers_to=refers_to,
        )


class RelatedTable(TableRef):
    """A table that shares a column with another."""

    description: str
    direction: Literal["refers_to", "referred_by"]
    """Which of the two holds the other's key."""
    column_title: str
    """The column that holds it."""


class TableOut(TableSummary):
    """A table with its columns and what it's related to."""

    columns: list[ColumnOut]
    related: list[RelatedTable]


class StructureChange(BaseModel):
    """A change a run made to a table's structure."""

    kind: str
    """Such as `create_table` or `add_column`."""
    column_title: str | None


class TableRun(BaseModel):
    """What one run did to a table."""

    run: RunName
    at: datetime
    changes: list[StructureChange]
    inserted: int = 0
    updated: int = 0
    deleted: int = 0
    is_undone: bool
    """Whether the run was rolled back since."""


class ColumnOrigin(BaseModel):
    """The run that added a column."""

    column_id: UUID
    run: RunName
    at: datetime


class TableHistory(BaseModel):
    """What runs did to a table, newest first."""

    runs: list[TableRun]
    columns: list[ColumnOrigin]


class TableChange(Body):
    """What an admin can change about a table."""

    visibility: TableVisibility
