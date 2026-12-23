# syntax=docker/dockerfile:1
# The service image: the API, and the migrate step that runs before it (architecture §8).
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
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS prod
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev
COPY . .
# The same user id as the agent's, because both write to the shared file storage.
RUN useradd --system --uid 10001 --no-create-home fumbo
USER fumbo
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
