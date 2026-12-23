"""Naming the assistant's model. The agent's tests cover the rest of this mirrored file."""

from pathlib import Path

import pytest

from assistant.model import make_model
from config import ConfigurationError
from tests.conftest import TEST_ENVIRONMENT

JOURNEYS = Path(__file__).resolve().parents[1] / "fixtures" / "models" / "journeys"


def test_a_scripted_model_is_for_tests_only() -> None:
    make_model(TEST_ENVIRONMENT["ASSISTANT_MODEL"], "test")

    with pytest.raises(ConfigurationError, match="production"):
        make_model(TEST_ENVIRONMENT["ASSISTANT_MODEL"], "production")


@pytest.mark.parametrize("name", ["gpt-5.6-luna", "nope:model", "fake:missing.json"])
def test_a_model_that_cannot_be_used_stops_start_up(name: str) -> None:
    with pytest.raises(ConfigurationError):
        make_model(name, "test")


def test_every_script_of_the_browser_journeys_can_be_played() -> None:
    make_model(f"fake:{JOURNEYS}", "test")


def test_fumbo_starts_without_a_providers_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")  # as .env.example leaves it

    make_model("openai:gpt-5.6-luna", "development")
