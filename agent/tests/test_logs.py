"""Structured JSON logs."""

import json
import logging
import sys

import pytest

from logs import JsonFormatter, bind_run, configure_logging


def _format(message: str, *, exc_info: bool = False) -> dict[str, object]:
    record = logging.LogRecord("fumbo.test", logging.INFO, __file__, 1, message, (), None)
    if exc_info:
        try:
            raise ValueError("boom")
        except ValueError:
            record.exc_info = sys.exc_info()
    parsed: dict[str, object] = json.loads(JsonFormatter().format(record))
    return parsed


def test_a_log_line_is_one_json_object() -> None:
    line = _format("Run started")

    assert line["message"] == "Run started"
    assert line["level"] == "INFO"
    assert line["logger"] == "fumbo.test"
    assert str(line["time"]).endswith("+00:00")


def test_a_log_line_carries_the_run_and_task_while_they_are_bound() -> None:
    with bind_run(run_id="run-1", task_id="task-1"):
        inside = _format("Reading the source")
    outside = _format("Idle")

    assert (inside["run_id"], inside["task_id"]) == ("run-1", "task-1")
    assert "run_id" not in outside
    assert "task_id" not in outside


def test_a_log_line_includes_the_exception() -> None:
    line = _format("Run failed", exc_info=True)

    assert "ValueError: boom" in str(line["exception"])


@pytest.mark.usefixtures("restore_root_logging")
def test_configuring_logging_sends_json_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()

    logging.getLogger("fumbo.test").warning("Disk nearly full")

    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["message"] == "Disk nearly full"
