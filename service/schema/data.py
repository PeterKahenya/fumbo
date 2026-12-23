"""Extracted rows and where each value came from (spec 10, 13)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from models.runs import SourceKind
from schema.approvals import PreviewSection
from schema.catalogue import ColumnOut, TableRef
from schema.runs import RunName


class DataRow(BaseModel):
    """A stored row."""

    id: int
    values: list[Any]
    """In the order of the columns. Exact numbers with decimals are text, so none is lost."""


class RowPage(BaseModel):
    """Part of a table, in the order it was stored."""

    columns: list[ColumnOut]
    rows: list[DataRow]
    next: int | None
    """Pass it as `after` to read on; empty at the end."""


class StoredRows(TableRef):
    """The latest rows a run stored in one table."""

    columns: list[ColumnOut]
    rows: list[DataRow]


class RunRows(BaseModel):
    """What a run stored, by table."""

    tables: list[StoredRows]


class ProvenanceSource(BaseModel):
    """What a run read."""

    kind: SourceKind
    name: str
    """The file's name, or the page's address."""
    retrieved_at: datetime


class PendingRevision(BaseModel):
    """A new value that waits for an admin."""

    approval_id: UUID
    value: Any


class ProvenanceOut(BaseModel):
    """Where a value came from."""

    run: RunName
    stored_at: datetime
    source: ProvenanceSource | None
    section: PreviewSection | None
    is_revised: bool
    """Whether a later source corrected it."""
    pending_revision: PendingRevision | None
    """Only admins are told."""
