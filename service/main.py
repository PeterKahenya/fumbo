"""The FastAPI application (architecture §3.3). Run it with `uvicorn main:app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from langchain_core.language_models import BaseChatModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from api import (
    access,
    approvals,
    auth,
    catalogue,
    conversations,
    dashboards,
    data,
    files,
    health,
    home,
    notifications,
    rollbacks,
    runs,
    tasks,
    users,
)
from api import settings as settings_api
from assistant.model import make_model
from celery_client import CelerySender, create_celery
from config import Settings, load_settings
from database import create_engine
from dependencies import require_same_origin
from errors import add_error_handlers
from logs import configure_logging
from runtime import Runtime, Sender
from utils.live import LiveRuns

MAX_BODY_BYTES = 1024 * 1024  # bodies are read before the caller is known
REDIS_TIMEOUT_SECONDS = 5  # a request shouldn't hang on a Redis that isn't there


def create_app(
    settings: Settings,
    *,
    sender: Sender | None = None,
    assistant: BaseChatModel | None = None,
    redis_prefix: str = "fumbo",
) -> FastAPI:
    """Build the application. Nothing connects until it's first used.

    Args:
        settings: The service's settings.
        sender: Where tasks for the agent go. Celery, unless a test says otherwise.
        assistant: The language model. The one the settings name, unless a test says
            otherwise.
        redis_prefix: In front of every Redis key the service writes.

    Returns:
        The application, with its `Runtime` in `app.state.runtime`.

    Raises:
        ConfigurationError: If the settings name a model that can't be used.
    """
    engine = create_engine(str(settings.service_database_url))
    redis = Redis.from_url(
        str(settings.redis_url),
        decode_responses=True,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
    )
    runtime = Runtime(
        settings=settings,
        engine=engine,
        reader=create_engine(str(settings.reader_database_url)),
        sessions=async_sessionmaker(engine, expire_on_commit=False),
        redis=redis,
        live=LiveRuns(redis),
        sender=sender or CelerySender(create_celery(str(settings.redis_url))),
        assistant=assistant or make_model(settings.assistant_model, settings.environment),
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
        max_body_size=MAX_BODY_BYTES,
    )
    app.state.runtime = runtime
    add_error_handlers(app)
    api = APIRouter(prefix="/api", dependencies=[Depends(require_same_origin)])
    for area in (
        health,
        auth,
        users,
        settings_api,
        files,
        tasks,
        runs,
        approvals,
        rollbacks,
        access,
        catalogue,
        data,
        dashboards,
        conversations,
        home,
        notifications,
    ):
        api.include_router(area.router)
    app.include_router(api)
    return app


configure_logging()
app = create_app(load_settings(Settings))
