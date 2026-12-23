"""Ask the sample questions and compare the answers with the stored data (plan F22.3).

Run it from `service/` with `make evals`, against a Fumbo that holds the seed world and a real
model. Each question says what its answer has to hold, as SQL that is run on the same data, so
the expected figures can't go stale. A person still has to judge how well an answer reads.
"""

import argparse
import asyncio
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from langchain_core.messages import HumanMessage
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import select

from assistant.answer import answer_question
from assistant.parts import DraftPart
from config import Settings, load_settings
from crud.access import allowed_tables, every_table
from crud.catalogue import read_all_columns
from crud.data import answer_sql
from main import create_app
from models import User
from runtime import Runtime, unit_of_work
from schema.conversations import CalloutPart, ChartPart, FactsPart, TablePart, TextPart
from schema.widgets import SqlQuery
from seed import EXPLORER
from utils.sql_queries import keep_sql

QUESTIONS_FILE = Path(__file__).parent / "questions.json"
TOLERANCE = 0.005  # answers round their figures

_NUMBER_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


class SampleQuestion(BaseModel):
    """A question, and what its answer has to hold."""

    question: str
    expected_sql: str | None = None
    """Gives the values that all have to be in the answer."""
    expected_form: str | None = None
    """A kind of part, or a component."""
    must_not_say: list[str] = []


@dataclass(frozen=True)
class Shown:
    """Everything a reader sees of an answer."""

    forms: set[str]
    words: str
    values: list[Any]


def judge(sample: SampleQuestion, expected: Iterable[Any], shown: Shown) -> list[str]:
    """Return what is wrong with an answer, or nothing if it's right.

    Args:
        sample: The question.
        expected: The values that have to be in the answer.
        shown: The answer.
    """
    words = shown.words.lower()
    numbers = [float(n.replace(",", "")) for n in _NUMBER_RE.findall(words)]
    numbers += [value for value in shown.values if isinstance(value, int | float)]
    texts = [words, *(str(value).lower() for value in shown.values)]
    problems = []
    for value in expected:
        if isinstance(value, int | float):
            is_there = any(abs(n - value) <= abs(value) * TOLERANCE for n in numbers)
        else:
            is_there = any(str(value).lower() in text for text in texts)
        if not is_there:
            problems.append(f"{value} is missing")
    if sample.expected_form is not None and sample.expected_form not in shown.forms:
        problems.append(f"no {sample.expected_form}")
    problems += [f"says {said!r}" for said in sample.must_not_say if said in words]
    if not shown.forms - {"notice", "trace"}:
        problems.append("no answer")
    return problems


async def ask_all(
    runtime: Runtime, email: str, samples: Sequence[SampleQuestion]
) -> dict[str, list[str]]:
    """Ask each question as a user, and return what is wrong with each answer.

    Raises:
        LookupError: If there's no such user.
    """
    async with unit_of_work(runtime) as work:
        user = await work.session.scalar(select(User).where(User.email == email))
    if user is None:
        raise LookupError(f"There's no user {email}.")
    results = {}
    for sample in samples:
        messages = [HumanMessage(sample.question)]
        drafts = await answer_question(runtime, user, messages, set[UUID](), lambda _: None)
        expected = await _values_of(runtime, sample.expected_sql) if sample.expected_sql else []
        results[sample.question] = judge(sample, expected, await _show(runtime, user, drafts))
    return results


async def _values_of(runtime: Runtime, sql: str) -> list[Any]:
    async with unit_of_work(runtime) as work:
        tables = await every_table(work.session)
        kept = keep_sql(sql, await read_all_columns(work.session, tables.values()))
        answer = await answer_sql(work.session, runtime, tables, kept)
    return [value for row in answer.result.rows for value in row]


async def _show(runtime: Runtime, user: User, drafts: Sequence[DraftPart]) -> Shown:
    shown = Shown(set(), "", [])
    words = []
    for draft in drafts:
        part = draft.part
        shown.forms.add(getattr(part, "component", None) or getattr(part, "kind", ""))
        if isinstance(part, TextPart | CalloutPart):
            words.append(part.text)
        elif isinstance(part, FactsPart):
            words += [f"{fact.label} {fact.value} {fact.detail}" for fact in part.items]
        elif isinstance(part, ChartPart | TablePart) and isinstance(part.spec.query, SqlQuery):
            async with unit_of_work(runtime) as work:
                allowed = await allowed_tables(work.session, user)
                answer = await answer_sql(work.session, runtime, allowed, part.spec.query)
            shown.values.extend(value for row in answer.result.rows for value in row)
    return Shown(shown.forms, "\n".join(words), shown.values)


async def _run(email: str) -> int:
    samples = TypeAdapter(list[SampleQuestion]).validate_json(QUESTIONS_FILE.read_bytes())
    app = create_app(load_settings(Settings))
    async with app.router.lifespan_context(app):
        results = await ask_all(app.state.runtime, email, samples)
    for question, problems in results.items():
        sys.stdout.write(f"{'FAIL' if problems else 'ok  '} {question}\n")
        sys.stdout.writelines(f"       {problem}\n" for problem in problems)
    failed = sum(map(bool, results.values()))
    sys.stdout.write(f"{len(results) - failed} of {len(results)} answers match the data\n")
    return min(failed, 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="evals.run", description=__doc__)
    parser.add_argument("--as", dest="email", default=EXPLORER, help="the user who asks")
    raise SystemExit(asyncio.run(_run(parser.parse_args().email)))
