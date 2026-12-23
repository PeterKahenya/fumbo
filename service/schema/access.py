"""Explorers' access to tables, as admins set it (spec 12)."""

from uuid import UUID

from pydantic import BaseModel, Field

from schema.base import Body

MAX_GRANTS = 1000


class ExplorerAccess(BaseModel):
    """An explorer and the tables they were given, besides those open to every explorer."""

    id: UUID
    name: str
    email: str
    table_ids: list[UUID]


class AccessList(BaseModel):
    """Every active explorer."""

    explorers: list[ExplorerAccess]


class AccessChange(Body):
    """The tables an explorer is given, in place of those they had."""

    table_ids: list[UUID] = Field(max_length=MAX_GRANTS)
