"""Structured JSON logs."""

import json
import logging

import pytest

from logs import configure_logging


@pytest.mark.usefixtures("restore_root_logging")
def test_log_lines_are_json_and_carry_the_exception(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()

    try:
        raise ValueError("boom")
    except ValueError:
        logging.getLogger("fumbo.test").exception("A request failed")

    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert (line["level"], line["logger"]) == ("ERROR", "fumbo.test")
    assert line["message"] == "A request failed"
    assert line["time"].endswith("+00:00")
    assert "ValueError: boom" in line["exception"]


@pytest.mark.usefixtures("restore_root_logging")
def test_uvicorns_own_lines_are_json_too(capsys: pytest.CaptureFixture[str]) -> None:
    logging.getLogger("uvicorn.error").handlers = [logging.StreamHandler()]
    configure_logging()

    logging.getLogger("uvicorn.error").info("Started server process")

    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["message"] == "Started server process"
