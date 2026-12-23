"""The service's two database engines (architecture §4.1)."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

CONNECT_TIMEOUT_SECONDS = 5  # a request shouldn't hang on a database that isn't there


def create_engine(url: str) -> AsyncEngine:
    """Build an engine that connects when it's first used, and replaces dead connections.

    Its sessions are in UTC, so that every time the API answers with is too.
    """
    return create_async_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,  # errors are logged, and may carry emails and password hashes
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS, "options": "-c timezone=UTC"},
    )
