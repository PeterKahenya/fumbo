"""Liveness and readiness, for probes (architecture §9.6)."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from dependencies import RuntimeDep
from errors import ApiError

router = APIRouter(tags=["Health"])


class Health(BaseModel):
    """The process is up."""

    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    """Everything the service needs is answering."""

    status: Literal["ready"] = "ready"


@router.get("/health")
async def health() -> Health:
    """Say that the process is up, without looking at anything else."""
    return Health()


@router.get("/ready")
async def ready(runtime: RuntimeDep) -> Readiness:
    """Say whether PostgreSQL and Redis answer, naming the first that doesn't."""
    try:
        async with runtime.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as e:
        raise ApiError(503, "not_ready", "PostgreSQL isn't answering.") from e
    try:
        await runtime.redis.ping()
    except (RedisError, OSError) as e:
        raise ApiError(503, "not_ready", "Redis isn't answering.") from e
    return Readiness()
