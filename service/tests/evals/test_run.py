"""Scoring the assistant's answers against the stored data (plan F22.3)."""

from typing import Any

import pytest
from fastapi import FastAPI
from pydantic import TypeAdapter

from evals.run import QUESTIONS_FILE, SampleQuestion, Shown, ask_all, judge
from seed import EXPLORER, World
from tests.doubles import ListeningModel, turn

RATE = SampleQuestion(
    question="What was the rate?", expected_form="chart", must_not_say=["pension"]
)


@pytest.mark.parametrize(
    ("expected", "shown", "problems"),
    [
        ([1299.24], Shown({"chart"}, "It was 1,299.2 shillings.", []), []),
        ([129.24, "Euro"], Shown({"chart"}, "", [129.2401, "euro"]), []),
        ([129.24], Shown({"chart"}, "It was 131.", []), ["129.24 is missing"]),
        (["Euro"], Shown({"chart"}, "The dollar.", []), ["Euro is missing"]),
        ([], Shown({"text"}, "Pension funds.", []), ["no chart", "says 'pension'"]),
        ([], Shown({"notice"}, "", []), ["no chart", "no answer"]),
    ],
)
def test_an_answer_is_judged_by_what_it_shows(
    expected: list[Any], shown: Shown, problems: list[str]
) -> None:
    assert judge(RATE, expected, shown) == problems


async def test_the_sample_questions_are_scored_against_the_data(
    app: FastAPI, world: World, assistant: ListeningModel
) -> None:
    samples = TypeAdapter(list[SampleQuestion]).validate_json(QUESTIONS_FILE.read_bytes())
    ugx = next(sample for sample in samples if "UGX" in sample.question)
    table = {"kind": "table", "title": "Currencies", "sql": "SELECT name FROM currencies"}
    assistant.says(turn("", ("Answer", {"parts": [table]})))

    results = await ask_all(app.state.runtime, EXPLORER, samples)

    assert results[ugx.question] == []
    assert len([question for question, problems in results.items() if problems]) >= 5
