"""What routes ask for: the runtime, a transaction, and who is calling."""

from collections.abc import AsyncIterator, Callable
from typing import Annotated, cast

from fastapi import Depends, Request

from errors import ApiError, not_signed_in
from models import User
from models.users import UserRole
from runtime import Runtime, Work, unit_of_work
from security import SESSION_COOKIE, read_token

_READING_METHODS = {"GET", "HEAD", "OPTIONS"}
_RANKS: dict[UserRole, int] = {"explorer": 0, "admin": 1, "superuser": 2}


def get_runtime(request: Request) -> Runtime:
    """Return the running service's connections and settings."""
    return cast("Runtime", request.app.state.runtime)


type RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


async def get_work(runtime: RuntimeDep) -> AsyncIterator[Work]:
    """Open the request's transaction. It commits before the response is sent."""
    async with unit_of_work(runtime) as work:
        yield work


# "function": otherwise FastAPI would commit after answering, when it's too late to say
# that the commit failed.
type WorkDep = Annotated[Work, Depends(get_work, scope="function")]


def require_same_origin(request: Request, runtime: RuntimeDep) -> None:
    """Refuse a change that another site asked the browser to make (architecture §6.1).

    Raises:
        ApiError: 403 unless the request only reads, or carries the site's own `Origin`.
    """
    if request.method in _READING_METHODS:
        return
    if request.headers.get("origin") != runtime.settings.origin:
        raise ApiError(403, "wrong_origin", "Open Fumbo at its own address and try again.")


async def get_session_user(request: Request, runtime: RuntimeDep, work: WorkDep) -> User:
    """Return who is signed in, even if they still have a temporary password.

    The user is loaded every time, so a change of role or a deactivation counts from their
    next request.

    Raises:
        ApiError: 401 if nobody is signed in, or the session has ended.
    """
    session = read_token(
        request.cookies.get(SESSION_COOKIE, ""), runtime.settings.jwt_secret.get_secret_value()
    )
    if session is None:
        raise not_signed_in()
    user = await work.session.get(User, session.user_id)
    if user is None or not user.is_active or user.session_version != session.version:
        raise not_signed_in()
    return user


type SessionUser = Annotated[User, Depends(get_session_user)]
"""Only for the routes a user needs before choosing their own password."""


def get_current_user(user: SessionUser) -> User:
    """Return who is signed in.

    Raises:
        ApiError: 401 if nobody is, or 403 if they have to change a temporary password.
    """
    if user.must_change_password:
        raise ApiError(403, "password_change_required", "Choose your own password first.")
    return user


type CurrentUser = Annotated[User, Depends(get_current_user)]


def has_role(user: User, role: UserRole) -> bool:
    """Tell whether a user has a role, or one above it."""
    return _RANKS[user.role] >= _RANKS[role]


def require_role(role: UserRole) -> Callable[[User], None]:
    """Make a dependency that lets in only users with a role, or one above it.

    Args:
        role: The least a caller may be. The superuser is above admins, and admins are
            above explorers.
    """

    def _require(user: CurrentUser) -> None:
        if not has_role(user, role):
            raise ApiError(403, "not_allowed", "Your role doesn't allow this.")

    return _require


require_superuser = require_role("superuser")
