"""Structured JSON logs on stdout, carrying the run and task being worked on (architecture §9.6)."""

import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import UUID

_run_id: ContextVar[str | None] = ContextVar("run_id", default=None)
_task_id: ContextVar[str | None] = ContextVar("task_id", default=None)


@contextmanager
def bind_run(run_id: UUID | str, task_id: UUID | str) -> Iterator[None]:
    """Add `run_id` and `task_id` to every log line written inside the block.

    Args:
        run_id: The run being worked on.
        task_id: The task the run belongs to.
    """
    run_token = _run_id.set(str(run_id))
    task_token = _task_id.set(str(task_id))
    try:
        yield
    finally:
        _run_id.reset(run_token)
        _task_id.reset(task_token)


class JsonFormatter(logging.Formatter):
    """Format each record as one JSON object: time (UTC), level, logger and message.

    `run_id` and `task_id` are added while a run is bound with `bind_run`, and
    `exception` when the record carries one.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Return the record as a single line of JSON."""
        line: dict[str, str] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if (run_id := _run_id.get()) is not None:
            line["run_id"] = run_id
        if (task_id := _task_id.get()) is not None:
            line["task_id"] = task_id
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def configure_logging(level: int = logging.INFO) -> None:
    """Send every log record to stdout as JSON, replacing any handlers already installed.

    Args:
        level: The lowest level that is logged.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
