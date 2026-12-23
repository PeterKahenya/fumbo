"""Reading and changing users (spec 2)."""

import asyncio
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

import security
from errors import ApiError, not_found
from models import User
from models.users import UserRole


async def authenticate(session: AsyncSession, email: str, password: str) -> User | None:
    """Check an email and password, and note when the user signed in.

    It takes as long for an unknown email as for a wrong password.

    Args:
        session: The database session.
        email: The email, in lower case.
        password: The password as typed.

    Returns:
        The user, or None if the pair is wrong or the user is deactivated.
    """
    user = await session.scalar(select(User).where(User.email == email))
    password_hash = security.UNKNOWN_USER_HASH if user is None else user.password_hash
    matches = await asyncio.to_thread(security.verify_password, password, password_hash)
    if user is None or not matches or not user.is_active:
        return None
    user.last_login_at = func.now()
    await session.flush()
    return user


async def create_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    role: UserRole,
    must_change_password: bool = False,
) -> User:
    """Add a user.

    Raises:
        ApiError: 409 if the email is taken.
    """
    user = User(
        email=email,
        password_hash=await asyncio.to_thread(security.hash_password, password),
        role=role,
        must_change_password=must_change_password,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as e:
        raise ApiError(409, "email_taken", "Someone already uses that email.") from e
    return user


async def list_users(session: AsyncSession) -> Sequence[User]:
    """Return every user, by email."""
    return (await session.scalars(select(User).order_by(User.email))).all()


async def get_changeable_user(session: AsyncSession, user_id: UUID) -> User:
    """Lock and return a user the superuser may change, which is anyone but themselves.

    Raises:
        ApiError: 404 if there's no such user, or 409 if it's the superuser.
    """
    user = await session.get(User, user_id, with_for_update=True)
    if user is None:
        raise not_found("That user")
    if user.role == "superuser":
        raise ApiError(409, "superuser_protected", "The superuser can't be changed here.")
    return user


async def set_password(
    session: AsyncSession, user: User, password: str, *, is_temporary: bool
) -> None:
    """Replace a user's password and sign them out everywhere.

    Args:
        session: The database session.
        user: The user.
        password: The new password.
        is_temporary: Whether they have to choose their own when they next sign in.
    """
    user.password_hash = await asyncio.to_thread(security.hash_password, password)
    user.must_change_password = is_temporary
    end_sessions(user)
    await session.flush()


def end_sessions(user: User) -> None:
    """Sign a user out everywhere, from their next request."""
    user.session_version = User.session_version + 1
