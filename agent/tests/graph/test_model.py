"""Building the language model from a provider:model string (architecture §5.4, plan §2.4)."""

import json
from functools import reduce
from operator import add
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_openai import ChatOpenAI

from config import ConfigurationError
from graph.model import MODEL_MAX_RETRIES, MODEL_TIMEOUT_SECONDS, make_model

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "models"
TWO_TURNS = f"fake:{FIXTURES / 'two-turns.json'}"


def _ask(model_spec: str) -> AIMessage:
    model = make_model(model_spec, environment="test")
    reply = model.invoke([HumanMessage("Go")])
    assert isinstance(reply, AIMessage)
    return reply


def test_a_fake_model_plays_its_script_in_order() -> None:
    model = make_model(TWO_TURNS, environment="test")

    first = model.invoke([HumanMessage("Go")])
    second = model.invoke([HumanMessage("Go"), first, HumanMessage("Go on")])

    assert isinstance(first, AIMessage)
    assert first.content == "I will read the first section."
    assert [(c["name"], c["args"], c["id"]) for c in first.tool_calls] == [
        ("read_source", {"section": 1}, "call_1")
    ]
    assert second.content == "Done."


def test_a_fake_model_accepts_bound_tools() -> None:
    model = make_model(TWO_TURNS, environment="test")

    bound = model.bind_tools([])

    assert bound.invoke([HumanMessage("Go")]).content == "I will read the first section."


def test_a_fake_model_that_runs_out_of_turns_says_so() -> None:
    model = make_model(TWO_TURNS, environment="test")

    with pytest.raises(RuntimeError, match="no turns left"):
        model.invoke([AIMessage("1"), AIMessage("2"), HumanMessage("3")])


def test_a_scripted_turn_can_take_its_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waited: list[float] = []
    monkeypatch.setattr("time.sleep", waited.append)
    script = tmp_path / "slow.json"
    script.write_text(json.dumps({"turns": [{"content": "Done.", "seconds": 1.5}]}))

    assert _ask(f"fake:{script}").content == "Done."
    assert waited == [1.5]


def test_every_script_of_the_browser_journeys_can_be_played() -> None:
    make_model(f"fake:{FIXTURES / 'journeys'}", environment="test")


def test_a_fake_model_picks_its_script_up_again_in_another_process() -> None:
    conversation = [HumanMessage("Go"), AIMessage("I will read the first section.")]

    assert make_model(TWO_TURNS, environment="test").invoke(conversation).content == "Done."


@pytest.fixture
def folder(tmp_path: Path) -> str:
    """Two scripts for what is said, and one for everything else."""
    scripts = {
        "auction": {"said": "bill auction", "turns": [{"content": "7.84"}, {"content": "End"}]},
        "rate": {"said": "dollar", "turns": [{"content": "129.31"}]},
        "anything": {"turns": [{"content": "I can't say."}]},
    }
    for name, script in scripts.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(script))
    return f"fake:{tmp_path}"


def test_a_folder_of_scripts_answers_by_what_is_said(folder: str) -> None:
    model = make_model(folder, environment="test")

    assert model.invoke([HumanMessage("How is the dollar?")]).content == "129.31"
    assert model.invoke([HumanMessage("And the bill auction?")]).content == "7.84"
    assert model.invoke([HumanMessage("What is the weather?")]).content == "I can't say."


def test_a_folder_of_scripts_starts_one_for_each_question(folder: str) -> None:
    model = make_model(folder, environment="test")
    asked = [HumanMessage("How is the dollar?"), AIMessage("129.31")]

    first = model.invoke([*asked, HumanMessage("And the bill auction?")])
    second = model.invoke([*asked, HumanMessage("And the bill auction?"), first])

    assert (first.content, second.content) == ("7.84", "End")


def test_a_fake_model_streams_its_words_and_tool_calls() -> None:
    chunks = list(make_model(TWO_TURNS, environment="test").stream([HumanMessage("Go")]))

    assert len(chunks) > 3
    whole = reduce(add, chunks)
    assert whole.text == "I will read the first section."
    assert whole.tool_calls[0]["args"] == {"section": 1}


def test_a_fake_model_is_refused_in_production() -> None:
    with pytest.raises(ConfigurationError, match="production"):
        make_model(TWO_TURNS, environment="production")


def test_a_missing_script_is_named() -> None:
    with pytest.raises(ConfigurationError, match=r"missing\.json"):
        make_model("fake:missing.json", environment="test")


def test_an_openai_model_is_built_with_a_timeout_and_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")

    model = make_model("openai:gpt-5.6-luna", environment="production")

    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "gpt-5.6-luna"
    assert model.request_timeout == MODEL_TIMEOUT_SECONDS
    assert model.max_retries == MODEL_MAX_RETRIES
    assert model.use_responses_api is True


def test_a_missing_key_is_only_felt_when_the_model_is_asked(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")  # as .env.example leaves it

    make_model("openai:gpt-5.6-luna", environment="development")

    assert "OPENAI_API_KEY isn't set" in caplog.text


def test_an_unknown_provider_stops_start_up() -> None:
    with pytest.raises(ConfigurationError, match="unknown provider 'nope'"):
        make_model("nope:model", environment="test")


def test_a_provider_whose_package_is_not_installed_is_named() -> None:
    with pytest.raises(ConfigurationError, match="needs a package that isn't installed"):
        make_model("anthropic:claude-x", environment="test")


def test_a_model_without_a_provider_is_refused() -> None:
    with pytest.raises(ConfigurationError, match="provider:model"):
        make_model("gpt-5.6-luna", environment="test")
