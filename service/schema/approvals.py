"""Approvals, as admins read and decide them (spec 9)."""

from datetime import datetime
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, model_validator

from models.approvals import ApprovalStatus, OperationKind, OperationStatus
from schema.base import Body, Prose
from schema.runs import RunName


class ChangeSummary(BaseModel):
    """One change of an approval, as the list shows it."""

    id: UUID
    kind: OperationKind
    status: OperationStatus
    table_title: str
    column_title: str | None
    count: int | None
    """How many rows would be changed or deleted."""
    is_revision: bool
    decided_by: str | None
    decided_at: datetime | None
    feedback: str | None


class ApprovalSummary(BaseModel):
    """An approval, as the list shows it."""

    id: UUID
    run: RunName
    status: ApprovalStatus
    requested_at: datetime
    expires_at: datetime
    resolved_at: datetime | None
    seconds_left: int | None
    """Until it counts as rejected; empty once it's closed."""
    changes: list[ChangeSummary]


class PreviewSection(BaseModel):
    """The part of the source a change came from."""

    index: int
    title: str
    pages: list[int]


class PreviewColumn(BaseModel):
    """A column as it is, or as it would be."""

    title: str
    description: str
    type: str
    format: str | None
    sql_type: str | None
    """Given only when it isn't the usual one for the type."""
    is_key: bool
    is_required: bool
    refers_to: str | None
    """The readable name of the table its values refer to."""


class PreviewValue(BaseModel):
    """A value and the readable name of its column."""

    title: str
    value: Any


class PreviewFilter(PreviewValue):
    """A condition that chose the rows to change."""

    op: str


class PreviewRow(BaseModel):
    """One of the rows that would change."""

    row_id: int
    key: list[PreviewValue]
    before: list[PreviewValue]
    after: list[PreviewValue]
    """Empty for a row that would be deleted."""


class Preview(BaseModel):
    """What an operation would do. A field that says nothing about its kind is empty."""

    table_title: str
    reason: str
    section: PreviewSection
    description: str | None = None
    columns: list[PreviewColumn] | None = None
    """A new table's columns."""
    column_title: str | None = None
    before: PreviewColumn | None = None
    after: PreviewColumn | None = None
    row_count: int | None = None
    """How many rows the table has."""
    unconvertible: int | None = None
    """How many values don't fit the column's new type."""
    altered: int | None = None
    """How many values the new type would change, such as by rounding."""
    archived_values: int | None = None
    """How many values a removed column holds."""
    is_revision: bool | None = None
    filters: list[PreviewFilter] | None = None
    values: list[PreviewValue] | None = None
    count: int | None = None
    """How many rows would be changed or deleted."""
    sample: list[PreviewRow] | None = None
    """Some of those rows."""


class Excerpt(BaseModel):
    """What a part of a source says. It's untrusted text, to be shown as it is."""

    text: str
    is_cut_short: bool


class OperationOut(BaseModel):
    """One change that waits for a decision, or had one."""

    id: UUID
    kind: OperationKind
    status: OperationStatus
    preview: Preview
    excerpt: Excerpt | None
    """The part of the source the change came from, if it was kept."""
    decided_by: str | None
    decided_at: datetime | None
    feedback: str | None
    error: str | None


class ApprovalOut(ApprovalSummary):
    """An approval with the changes it's about."""

    operations: list[OperationOut]


class ApprovalList(BaseModel):
    """Approvals: those that wait, soonest to run out first, then closed ones, newest first."""

    approvals: list[ApprovalSummary]
    next: UUID | None
    """Pass it as `before` to get more closed ones; empty at the end."""


class Decision(Body):
    """What an admin decided about one operation."""

    operation_id: UUID
    decision: Literal["approve", "reject", "feedback"]
    message: Prose = ""
    """What the agent should do instead. Only for feedback."""

    @model_validator(mode="after")
    def _message_goes_with_feedback(self) -> Self:
        if self.decision == "feedback" and not self.message:
            raise ValueError("Say what the agent should do instead.")
        if self.decision != "feedback" and self.message:
            raise ValueError("Only feedback has a message.")
        return self
