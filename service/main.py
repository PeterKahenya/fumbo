"""The FastAPI application (architecture §3.3). Run it with `uvicorn main:app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from api import health
from celery_client import CelerySender, create_celery
from config import Settings, load_settings
from database import create_engine
from errors import add_error_handlers
from logs import configure_logging
from runtime import Runtime, Sender

REDIS_TIMEOUT_SECONDS = 5  # a request shouldn't hang on a Redis that isn't there


def create_app(
    settings: Settings, *, sender: Sender | None = None, redis_prefix: str = "fumbo"
) -> FastAPI:
    """Build the application. Nothing connects until it's first used.

    Args:
        settings: The service's settings.
        sender: Where tasks for the agent go. Celery, unless a test says otherwise.
        redis_prefix: In front of every Redis key the service writes.

    Returns:
        The application, with its `Runtime` in `app.state.runtime`.
    """
    engine = create_engine(str(settings.service_database_url))
    runtime = Runtime(
        settings=settings,
        engine=engine,
        reader=create_engine(str(settings.reader_database_url)),
        sessions=async_sessionmaker(engine, expire_on_commit=False),
        redis=Redis.from_url(
            str(settings.redis_url),
            decode_responses=True,
            socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        ),
        sender=sender or CelerySender(create_celery(str(settings.redis_url))),
        redis_prefix=redis_prefix,
    )

    @asynccontextmanager
    async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await runtime.close()

    app = FastAPI(
        title="Fumbo",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=_lifespan,
    )
    app.state.runtime = runtime
    add_error_handlers(app)
    api = APIRouter(prefix="/api")
    api.include_router(health.router)
    app.include_router(api)
    return app


configure_logging()
app = create_app(load_settings())
