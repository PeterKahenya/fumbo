"""Rollbacks, as admins plan and confirm them (spec 10)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from models.runs import RollbackStatus
from schema.base import Body
from schema.runs import RunName


class RollbackOut(BaseModel):
    """A rollback and its plan."""

    id: UUID
    run: RunName
    status: RollbackStatus
    plan: dict[str, Any] | None
    """`complete`; `reverts`, what will be undone; `blocked`, what stays and which run it's
    needed by; and `warnings`, later runs worth running again. Tables and columns go by their
    readable names."""
    plan_digest: str | None
    """Send it back to confirm this plan and no other."""
    requested_by: str | None
    requested_at: datetime
    confirmed_by: str | None
    confirmed_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None


class Confirmation(Body):
    """An admin's yes to the plan they saw."""

    plan_digest: str
