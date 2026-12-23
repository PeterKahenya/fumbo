"""Signing in, out and up (architecture §6.1)."""

from fastapi import APIRouter, Request, Response

from crud.settings import get_settings
from crud.users import (
    create_user,
    end_sessions,
    get_user_by_email,
    lock_session,
    record_sign_in,
    set_password,
)
from dependencies import RuntimeDep, SessionUser, WorkDep
from errors import ApiError, invalid
from models import User
from runtime import Runtime, unit_of_work
from schema.auth import AuthConfig, Login, PasswordChange, SignedInUser, SignUp
from security import (
    SESSION_COOKIE,
    SESSION_LIFETIME,
    UNKNOWN_USER_HASH,
    create_token,
    hash_password_async,
    verify_password_async,
)
from utils.attempts import Attempts

router = APIRouter(prefix="/auth", tags=["Auth"])


def _start_session(response: Response, runtime: Runtime, user: User) -> None:
    secret = runtime.settings.jwt_secret.get_secret_value()
    response.set_cookie(
        SESSION_COOKIE,
        create_token(user.id, user.session_version, secret),
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=runtime.settings.environment != "development",
    )


@router.get("/config")
async def read_config(work: WorkDep) -> AuthConfig:
    """Say whether people can make their own account."""
    settings = await get_settings(work.session)
    return AuthConfig(self_signup_enabled=settings.self_signup_enabled)


# Signing in and up open their own short transactions: checking a password is slow on purpose,
# and strangers could otherwise use up the database connections by asking for many at once.


@router.post("/login", response_model=SignedInUser)
async def login(body: Login, request: Request, response: Response, runtime: RuntimeDep) -> User:
    """Sign in. After 5 failed attempts in 15 minutes, that email has to wait."""
    address = request.client.host if request.client else ""
    attempts = Attempts(runtime, "login", body.email, address)
    await attempts.start()
    async with unit_of_work(runtime) as work:
        user = await get_user_by_email(work.session, body.email)
    # An unknown email takes as long as a wrong password.
    password_hash = UNKNOWN_USER_HASH if user is None else user.password_hash
    matches = await verify_password_async(body.password.get_secret_value(), password_hash)
    if user is None or not matches or not user.is_active:
        raise ApiError(401, "wrong_credentials", "That email and password don't match.")
    await attempts.succeeded()
    async with unit_of_work(runtime) as work:
        await record_sign_in(work.session, user.id)
    # If the password was reset meanwhile, this session is already out of date.
    _start_session(response, runtime, user)
    return user


@router.post("/signup", status_code=201, response_model=SignedInUser)
async def sign_up(body: SignUp, response: Response, runtime: RuntimeDep) -> User:
    """Make an explorer's account and sign in, if the superuser has opened sign-up."""
    async with unit_of_work(runtime) as work:
        if not (await get_settings(work.session)).self_signup_enabled:
            raise ApiError(403, "signup_closed", "Ask the superuser to add you.")
    password_hash = await hash_password_async(body.password.get_secret_value())
    async with unit_of_work(runtime) as work:
        user = await create_user(
            work.session,
            name=body.name,
            email=body.email,
            password_hash=password_hash,
            role="explorer",
        )
    _start_session(response, runtime, user)
    return user


@router.get("/me", response_model=SignedInUser)
async def read_me(user: SessionUser) -> User:
    """Say who is signed in."""
    return user


@router.post("/logout", status_code=204)
async def logout(user: SessionUser, response: Response) -> None:
    """Sign out everywhere."""
    end_sessions(user)
    response.delete_cookie(SESSION_COOKIE)


@router.post("/password", response_model=SignedInUser)
async def change_password(
    body: PasswordChange, user: SessionUser, response: Response, runtime: RuntimeDep, work: WorkDep
) -> User:
    """Replace one's own password. Every other session of theirs ends."""
    current = body.current_password.get_secret_value()
    new = body.new_password.get_secret_value()
    attempts = Attempts(runtime, "password", str(user.id))
    await attempts.start()
    await lock_session(work.session, user)
    if not await verify_password_async(current, user.password_hash):
        raise invalid({"current_password": "That isn't your current password."})
    await attempts.succeeded()
    if new == current:
        raise invalid({"new_password": "Choose a password you aren't using now."})
    await set_password(work.session, user, new, is_temporary=False)
    _start_session(response, runtime, user)
    return user
