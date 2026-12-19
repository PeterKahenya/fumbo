# syntax=docker/dockerfile:1
# The agent image: one image runs both the worker and beat (architecture §8).
#   dev:  dependencies only; Compose bind-mounts the code over /app.
#   prod: dependencies and code, run as a non-root user.

FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/
# The virtual environment lives outside /app, so bind-mounting the code doesn't hide it.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./

FROM base AS dev
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked
CMD ["celery", "-A", "main", "worker", "-Q", "runs,default", "--loglevel=info"]

FROM base AS prod
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev
COPY . .
RUN useradd --system --uid 10001 --no-create-home fumbo
USER fumbo
CMD ["celery", "-A", "main", "worker", "-Q", "runs,default"]
