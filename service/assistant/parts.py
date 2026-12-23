"""Turning what the model answers into parts that can be shown (architecture §6.5)."""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import get_args
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError

from crud.access import allowed_tables
from crud.catalogue import read_all_columns
from crud.data import answer_sql
from errors import ApiError
from models import User
from runtime import Runtime, unit_of_work
from schema.conversations import (
    CalloutPart,
    ChartPart,
    Component,
    Fact,
    FactsPart,
    FollowUpsPart,
    NoticePart,
    Part,
    TablePart,
    TextPart,
)
from schema.widgets import ChartKind, ChartSpec, TableSpec
from utils.sql_queries import keep_sql

logger = logging.getLogger(__name__)

MAX_PARTS = 12
MAX_FOLLOW_UPS = 3

_COMPONENTS: dict[str, Component] = {
    "metric": "MetricCard",
    "comparison": "Comparison",
    "timeline": "Timeline",
    "key_values": "KeyValueList",
}
_KINDS = ["text", "chart", "table", *_COMPONENTS, "callout"]
_NUMBERS = {"number", "integer"}
_CANNOT_SHOW = "Fumbo couldn't show this part of its answer."


# --- What the model answers ----------------------------------------------------------------
# These accept nearly anything, so that one bad part doesn't cost the whole answer.


class GivenItem(BaseModel):
    """A value with what it is."""

    label: str
    value: str
    detail: str = ""


class GivenPart(BaseModel):
    """One part of the answer. Fill in only what its kind needs."""

    kind: str = Field(json_schema_extra={"enum": list(_KINDS)})
    text: str | None = Field(None, description="For text and callout.")
    title: str | None = Field(None, description="For every kind but text and callout.")
    sql: str | None = Field(None, description="For chart and table: the query that gives its rows.")
    chart: str | None = Field(
        None, json_schema_extra={"enum": [*get_args(ChartKind.__value__), None]}
    )
    x: str | None = Field(None, description="For chart: the result column on the x axis.")
    y: list[str] = Field([], description="For chart: the result columns that hold figures.")
    series: str | None = Field(
        None, description="For chart: the result column that tells lines or bars apart."
    )
    items: list[GivenItem] = Field(
        [], description="For metric, comparison, timeline and key_values."
    )
    tone: str = Field("info", json_schema_extra={"enum": ["info", "warning"]})


class Answer(BaseModel):
    """Give the finished answer, once everything it says has been looked up."""

    parts: list[GivenPart]
    follow_ups: list[str] = Field([], description="Up to three short questions to ask next.")


# --- What is shown -------------------------------------------------------------------------


@dataclass(frozen=True)
class DraftPart:
    """A part that isn't saved yet, with the tables it draws on."""

    part: Part
    table_ids: set[UUID] = field(default_factory=set)


async def make_parts(
    runtime: Runtime, user: User, answer: Answer, read: set[UUID]
) -> list[DraftPart]:
    """Check each part of an answer, and put a notice in place of those that can't be shown.

    Charts and tables are run once, as the asker, to know that they can be. Words and figures
    may come from anything that was read, so they count as drawing on all of it.

    Args:
        runtime: The service's runtime.
        user: Who asked.
        answer: What the model answered.
        read: The tables the model read.
    """
    drafts = []
    for given in answer.parts[:MAX_PARTS]:
        try:
            if given.kind in ("chart", "table"):
                drafts.append(await _query_part(runtime, user, given))
            else:
                drafts.append(DraftPart(_plain_part(given), read))
        except (ValidationError, ApiError, ValueError) as e:
            logger.info("Left out a part of an answer that can't be shown: %s", e)
            drafts.append(DraftPart(NoticePart(text=_CANNOT_SHOW), read))
    if not drafts:
        drafts.append(DraftPart(NoticePart(text="Fumbo has no answer. Ask it another way."), read))
    questions = [q for q in map(str.strip, answer.follow_ups) if q]
    if questions:
        try:
            follow_ups = FollowUpsPart(questions=questions[:MAX_FOLLOW_UPS])
        except ValidationError as e:
            logger.info("Left out follow-up questions that can't be shown: %s", e)
        else:
            drafts.append(DraftPart(follow_ups, read))
    return drafts


def _plain_part(given: GivenPart) -> Part:
    if given.kind == "text":
        return TextPart(text=given.text or "")
    if given.kind == "callout":
        return CalloutPart.model_validate({"text": given.text, "tone": given.tone})
    component = _COMPONENTS.get(given.kind)
    if component is None:
        raise ValueError(f"There's no part of the kind {given.kind!r}.")
    if component == "Comparison" and len(given.items) < 2:
        raise ValueError("A comparison needs two things to compare.")
    items = [Fact.model_validate(item.model_dump()) for item in given.items]
    return FactsPart(component=component, title=given.title, items=items)


async def _query_part(runtime: Runtime, user: User, given: GivenPart) -> DraftPart:
    """Make a chart or table of SQL, which is kept in place of the figures it gives.

    Raises:
        ApiError: If the SQL can't run for this user.
        ValueError: If the chart can't be drawn from what the SQL gives.
    """
    async with unit_of_work(runtime) as work:
        allowed = await allowed_tables(work.session, user)
        kept = keep_sql(given.sql or "", await read_all_columns(work.session, allowed.values()))
        answer = await answer_sql(work.session, runtime, allowed, kept)
    title, table_ids = given.title or "", set(kept.table_ids)
    if given.kind == "table":
        return DraftPart(
            TablePart(title=title, spec=TableSpec(kind="table", query=kept)), table_ids
        )
    positions = {name: position for position, name in enumerate(answer.names)}
    y = _positions(positions, given.y)
    [x, *series] = _positions(positions, [given.x, *([given.series] if given.series else [])])
    if any(answer.result.columns[position].type not in _NUMBERS for position in y):
        raise ValueError("A chart draws numbers.")
    spec = ChartSpec.model_validate(
        {
            "kind": "chart",
            "chart": given.chart,
            "query": kept,
            "x": x,
            "y": y,
            "series": series[0] if series else None,
        }
    )
    return DraftPart(ChartPart(title=title, spec=spec), table_ids)


def _positions(positions: Mapping[str, int], names: Sequence[str | None]) -> list[int]:
    missing = [name for name in names if name not in positions]
    if missing:
        raise ValueError(f"The query doesn't give {missing[0]}.")
    return [positions[name] for name in names if name is not None]
