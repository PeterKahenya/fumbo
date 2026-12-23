"""Passwords and session tokens (architecture §6.1)."""

import asyncio
import secrets
import string
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import bcrypt
import jwt

BCRYPT_ROUNDS = 12  # about a quarter of a second per attempt
MIN_PASSWORD_CHARS = 12
MAX_PASSWORD_BYTES = 72  # bcrypt can't use more than this
TEMPORARY_PASSWORD_CHARS = 20
SESSION_COOKIE = "fumbo_session"
SESSION_LIFETIME = timedelta(hours=12)

UNKNOWN_USER_HASH = "$2b$12$gR474YhCplfBr.my0Q8IBOjFBEbxrDHcwYm6E.ZeQwZrih.76j6Ym"
"""Checked when an email is unknown, so that it takes as long. Nobody knows its password."""

MAX_PARALLEL_HASHES = 4  # so that a burst of sign-ins leaves the processor to everyone else
_HASHING = ThreadPoolExecutor(MAX_PARALLEL_HASHES, thread_name_prefix="hashing")

_ALGORITHM = "HS256"
_LETTERS_AND_DIGITS = string.ascii_letters + string.digits


def hash_password(password: str) -> str:
    """Hash a password with bcrypt and a new salt.

    It is slow on purpose: call it in a thread from async code.
    """
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Say whether a password matches a hash.

    It is slow on purpose: call it in a thread from async code.
    """
    # A lone surrogate, which JSON can carry, becomes a "?".
    typed = password.encode(errors="replace")
    if len(typed) > MAX_PASSWORD_BYTES or b"\0" in typed:
        # No stored password can be like this. Do the work anyway, so it takes as long.
        bcrypt.checkpw(b"", password_hash.encode())
        return False
    return bcrypt.checkpw(typed, password_hash.encode())


async def hash_password_async(password: str) -> str:
    """Hash a password without blocking other requests."""
    return await asyncio.get_running_loop().run_in_executor(_HASHING, hash_password, password)


async def verify_password_async(password: str, password_hash: str) -> bool:
    """Check a password without blocking other requests."""
    return await asyncio.get_running_loop().run_in_executor(
        _HASHING, verify_password, password, password_hash
    )


def new_temporary_password() -> str:
    """Make a password for the superuser to pass on, in letters and digits only."""
    return "".join(secrets.choice(_LETTERS_AND_DIGITS) for _ in range(TEMPORARY_PASSWORD_CHARS))


@dataclass(frozen=True)
class Session:
    """What a session token says."""

    user_id: UUID
    version: int
    """The user's `session_version` when they signed in."""


def create_token(user_id: UUID, version: int, secret: str) -> str:
    """Sign a session token that lasts `SESSION_LIFETIME`."""
    claims = {"sub": str(user_id), "ver": version, "exp": datetime.now(UTC) + SESSION_LIFETIME}
    return jwt.encode(claims, secret, algorithm=_ALGORITHM)


def read_token(token: str, secret: str) -> Session | None:
    """Check a token's signature and expiry.

    Returns:
        What it says, or None if it's expired or isn't one of ours.
    """
    try:
        claims = jwt.decode(
            token, secret, algorithms=[_ALGORITHM], options={"require": ["sub", "ver", "exp"]}
        )
        version = claims["ver"]
        if not isinstance(version, int):
            return None
        return Session(UUID(claims["sub"]), version)
    except (jwt.InvalidTokenError, ValueError):
        return None
