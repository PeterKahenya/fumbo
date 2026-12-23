"""Reading and changing users (spec 2)."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from errors import ApiError, not_found, not_signed_in
from models import User
from models.users import UserRole
from security import hash_password_async


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    """Return the user with an email, given in lower case."""
    return await session.scalar(select(User).where(User.email == email))


async def record_sign_in(session: AsyncSession, user_id: UUID) -> None:
    """Note that a user signed in now."""
    await session.execute(update(User).where(User.id == user_id).values(last_login_at=func.now()))


async def lock_session(session: AsyncSession, user: User) -> None:
    """Lock a user before changing their password, and check nobody changed them meanwhile.

    Raises:
        ApiError: 401 if their session ended while waiting, for example by a reset.
    """
    version = user.session_version
    await session.refresh(user, with_for_update=True)
    if user.session_version != version or not user.is_active:
        raise not_signed_in()


async def create_user(
    session: AsyncSession,
    *,
    name: str,
    email: str,
    password_hash: str,
    role: UserRole,
    must_change_password: bool = False,
) -> User:
    """Add a user.

    Raises:
        ApiError: 409 if the email is taken.
    """
    user = User(
        name=name,
        email=email,
        password_hash=password_hash,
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


async def get_user(session: AsyncSession, user_id: UUID) -> User:
    """Return a user.

    Raises:
        ApiError: 404 if there's no such user.
    """
    user = await session.get(User, user_id)
    if user is None:
        raise not_found("That user")
    return user


async def get_changeable_user(session: AsyncSession, user_id: UUID) -> User:
    """Return a user whose role, access or password can be changed: anyone but the superuser.

    Raises:
        ApiError: 404 if there's no such user, or 409 if it's the superuser.
    """
    user = await get_user(session, user_id)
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
    user.password_hash = await hash_password_async(password)
    user.must_change_password = is_temporary
    end_sessions(user)
    await session.flush()


def end_sessions(user: User) -> None:
    """Sign a user out everywhere, from their next request."""
    user.session_version = User.session_version + 1
