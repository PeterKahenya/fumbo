"""The service's two database engines (architecture §4.1)."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

CONNECT_TIMEOUT_SECONDS = 5  # a request shouldn't hang on a database that isn't there


def create_engine(url: str) -> AsyncEngine:
    """Build an engine that connects when it's first used, and replaces dead connections."""
    return create_async_engine(
        url, pool_pre_ping=True, connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS}
    )
