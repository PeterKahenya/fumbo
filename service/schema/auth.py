"""Emails, passwords and sessions."""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

from models.users import UserRole
from schema.base import Body, Line
from security import MAX_PASSWORD_BYTES, MIN_PASSWORD_CHARS


def _check_new_password(password: SecretStr) -> SecretStr:
    value = password.get_secret_value()
    if len(value) < MIN_PASSWORD_CHARS:
        raise ValueError(f"Use at least {MIN_PASSWORD_CHARS} characters.")
    if len(value.encode()) > MAX_PASSWORD_BYTES:
        raise ValueError("That is too long. Use a shorter password.")
    if "\0" in value:
        raise ValueError("Use only characters you can type.")
    return password


type Email = Annotated[EmailStr, AfterValidator(str.lower)]
"""An email address, in lower case, so that signing in ignores case."""

type NewPassword = Annotated[SecretStr, AfterValidator(_check_new_password)]
"""A password someone is choosing. It never appears in logs or errors."""


class Login(Body):
    """An email and password, to sign in."""

    email: Email
    password: SecretStr


class SignUp(Body):
    """A name, an email and a new password, to make an account."""

    name: Line
    email: Email
    password: NewPassword


class PasswordChange(Body):
    """A user replacing their own password."""

    current_password: SecretStr
    new_password: NewPassword


class SignedInUser(BaseModel):
    """Who is signed in, for the web to build itself around."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str = Field(validation_alias="display_name")
    """Their email, until they have a name."""
    email: str
    role: UserRole
    must_change_password: bool


class AuthConfig(BaseModel):
    """What the sign-in page may know before anyone has signed in."""

    self_signup_enabled: bool
