"""Limits on guessing passwords (architecture §6.1)."""

import hashlib

from errors import ApiError
from runtime import Runtime

MAX_ATTEMPTS = 5
ATTEMPT_WINDOW_SECONDS = 15 * 60


class Attempts:
    """Counts the attempts at one password from one place."""

    def __init__(self, runtime: Runtime, *what: str) -> None:
        """Count under a key made from `what`, hashed so that Redis holds no emails."""
        digest = hashlib.sha256("\0".join(what).encode()).hexdigest()
        self._redis = runtime.redis
        self._key = f"{runtime.redis_prefix}:attempts:{digest}"

    async def start(self) -> None:
        """Count an attempt before it's made, so that parallel guesses can't slip through.

        Raises:
            ApiError: 429 when there were too many in the last 15 minutes.
        """
        async with self._redis.pipeline() as pipeline:
            pipeline.incr(self._key)
            pipeline.expire(self._key, ATTEMPT_WINDOW_SECONDS, nx=True)
            pipeline.ttl(self._key)
            count, _, seconds_left = await pipeline.execute()
        if count > MAX_ATTEMPTS:
            raise ApiError(
                429,
                "too_many_attempts",
                f"Too many attempts. Try again in {-(-seconds_left // 60)} min.",
                headers={"Retry-After": str(seconds_left)},
            )

    async def succeeded(self) -> None:
        """Forget the failed attempts."""
        await self._redis.delete(self._key)
