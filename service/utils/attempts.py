"""Limits on how often something is done: guessing passwords (architecture §6.1), and asking."""

import hashlib

from errors import ApiError
from runtime import Runtime

MAX_ATTEMPTS = 5
ATTEMPT_WINDOW_SECONDS = 15 * 60


async def count_use(runtime: Runtime, name: str, window_seconds: int) -> tuple[int, int]:
    """Count one more use of something, in a window that starts at its first use.

    Args:
        runtime: The service's runtime.
        name: What is counted, as part of its Redis key.
        window_seconds: How long until the count starts again.

    Returns:
        The number of uses so far, this one included, and the seconds until it starts again.
    """
    key = f"{runtime.redis_prefix}:{name}"
    async with runtime.redis.pipeline() as pipeline:
        pipeline.incr(key)
        pipeline.expire(key, window_seconds, nx=True)
        pipeline.ttl(key)
        count, _, seconds_left = await pipeline.execute()
    return count, seconds_left


def too_many(code: str, what: str, seconds_left: int) -> ApiError:
    """Build the 429 that says when to try again."""
    minutes = -(-seconds_left // 60)
    return ApiError(
        429,
        code,
        f"Too many {what}. Try again in {minutes} min.",
        headers={"Retry-After": str(seconds_left)},
    )


class Attempts:
    """Counts the attempts at one password from one place."""

    def __init__(self, runtime: Runtime, *what: str) -> None:
        """Count under a key made from `what`, hashed so that Redis holds no emails."""
        digest = hashlib.sha256("\0".join(what).encode()).hexdigest()
        self._runtime = runtime
        self._name = f"attempts:{digest}"

    async def start(self) -> None:
        """Count an attempt before it's made, so that parallel guesses can't slip through.

        Raises:
            ApiError: 429 when there were too many in the last 15 minutes.
        """
        count, seconds_left = await count_use(self._runtime, self._name, ATTEMPT_WINDOW_SECONDS)
        if count > MAX_ATTEMPTS:
            raise too_many("too_many_attempts", "attempts", seconds_left)

    async def succeeded(self) -> None:
        """Forget the failed attempts."""
        await self._runtime.redis.delete(f"{self._runtime.redis_prefix}:{self._name}")
