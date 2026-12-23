"""The superuser's list of users."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from models.users import UserRole
from schema.auth import Email
from schema.base import Body, Change, Line

type GivenRole = Literal["admin", "explorer"]
"""The roles that can be given. There is only ever one superuser."""


class NewUser(Body):
    """Someone to add."""

    name: Line
    email: Email
    role: GivenRole


class UserChange(Change):
    """What to change about a user."""

    name: Line | None = None
    role: GivenRole | None = None
    is_active: bool | None = None


class UserOut(BaseModel):
    """A user, as the superuser sees them."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str = Field(validation_alias="display_name")
    """Their email, until they have a name."""
    email: str
    role: UserRole
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None
    created_at: datetime


class UserList(BaseModel):
    """Every user, by email."""

    users: list[UserOut]


class TemporaryPassword(BaseModel):
    """A user and the password to pass on to them. It's never shown again."""

    user: UserOut
    temporary_password: str
