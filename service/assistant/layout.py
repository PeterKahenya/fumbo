"""The charts a table opens with: the model's choice, or rules when it has none (§6.4)."""

import asyncio
import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from openai import OpenAIError
from pydantic import BaseModel, Field, ValidationError

from assistant.describe import TableFacts, describe_table
from assistant.untrusted import as_data
from errors import ApiError
from models import DataColumn
from schema.base import MAX_LINE_CHARS
from schema.widgets import (
    MAX_POINTS,
    Aggregate,
    Bucket,
    FilterOp,
    RawRowsSpec,
    WidgetDraft,
)
from utils.query_builder import check_spec

logger = logging.getLogger(__name__)

LAYOUT_TIMEOUT_SECONDS = 45  # someone is waiting for the table to open
MAX_WIDGETS = 8
MAX_BARS = 20
MAX_STATS = 4  # one row of them
MAX_SAMPLE_CHARS = 100

_PROMPT = (Path(__file__).parent / "prompts" / "layout.md").read_text()
_NUMBERS = {"number", "integer"}


# --- The model's choice --------------------------------------------------------------------


class SuggestedColumn(BaseModel):
    """A column to show, or a figure worked out from it."""

    column: str | None = Field(None, description="Its name. Leave it out only to count rows.")
    agg: Aggregate | None = None
    bucket: Bucket | None = Field(None, description="Groups a date by its week, month and so on.")


class SuggestedFilter(BaseModel):
    """A condition the rows have to meet."""

    column: str
    op: FilterOp
    value: str | float | bool | list[str | float] | None = Field(
        None, description="A list for `in`. Dates are written as 2026-12-31."
    )


class SuggestedOrder(BaseModel):
    """What to order rows by."""

    position: int
    descending: bool = False


class SuggestedWidget(BaseModel):
    """One chart, figure or list."""

    title: str
    kind: Literal["stat", "line", "area", "bar", "scatter", "heatmap", "table"]
    table: str
    select: list[SuggestedColumn]
    filters: list[SuggestedFilter] = []
    order_by: list[SuggestedOrder] = []
    limit: int = 500
    x: int | None = None
    y: list[int] = []
    series: int | None = None
    value: int | None = None
    time: int | None = None


class StartingLayout(BaseModel):
    """The widgets a table opens with, most important first."""

    widgets: list[SuggestedWidget]


async def suggest_layout(
    model: BaseChatModel,
    subject: TableFacts,
    related: Mapping[UUID, TableFacts],
    samples: Sequence[Mapping[str, Any]],
) -> list[WidgetDraft]:
    """Ask the model which widgets suit a table.

    Args:
        model: The language model.
        subject: The table.
        related: The tables it's related to, by ID. The model isn't given any of their rows,
            because not everyone who sees the result may see them.
        samples: A few rows of the table itself.

    Returns:
        The widgets that can be drawn. None if the model couldn't be reached or took too long.
    """
    described = {subject.table.id: subject, **related}
    told = [
        "The table:",
        describe_table(subject, described),
        "Some of its rows:",
        *(json.dumps(_shortened(row), ensure_ascii=False) for row in samples),
        "Related tables:",
        *(describe_table(facts, described) for facts in related.values()),
    ]
    # Calling a function takes any schema. The provider's own JSON mode takes fewer.
    answering = model.with_structured_output(StartingLayout, method="function_calling")
    messages = [SystemMessage(_PROMPT), HumanMessage(as_data("\n".join(told)))]
    try:
        async with asyncio.timeout(LAYOUT_TIMEOUT_SECONDS):
            answer = await answering.ainvoke(messages)
    except (OpenAIError, OutputParserException, ValidationError, TimeoutError):
        logger.exception("The language model couldn't suggest a layout for %s", subject.table.id)
        return []
    if not isinstance(answer, StartingLayout):
        return []
    drafts = (_draft(suggested, described) for suggested in answer.widgets[:MAX_WIDGETS])
    return [draft for draft in drafts if draft is not None]


def _shortened(row: Mapping[str, Any]) -> dict[str, str]:
    return {name: str(value)[:MAX_SAMPLE_CHARS] for name, value in row.items()}


def _draft(given: SuggestedWidget, described: Mapping[UUID, TableFacts]) -> WidgetDraft | None:
    """Turn a suggestion into a widget, if it can be drawn."""
    facts = next((f for f in described.values() if f.table.name == given.table), None)
    if facts is None:
        return None
    ids = {column.name: column.id for column in facts.columns}

    def _by_id(named: SuggestedColumn | SuggestedFilter) -> dict[str, Any]:
        stated = named.model_dump(exclude={"column"})
        # A name that isn't there stays, and is refused below as no column's ID.
        return stated | {"column_id": named.column and ids.get(named.column, named.column)}

    spec: dict[str, Any] = {
        "kind": given.kind,
        "query": {
            "table_id": facts.table.id,
            "select": [_by_id(column) for column in given.select],
            "filters": [_by_id(condition) for condition in given.filters],
            "order_by": [order.model_dump() for order in given.order_by],
            "limit": given.limit,
        },
    }
    if given.kind == "stat":
        spec |= {"value": given.value, "time": given.time}
    elif given.kind != "table":
        spec |= {"kind": "chart", "chart": given.kind}
        spec |= {"x": given.x, "y": given.y, "series": given.series}
    try:
        draft = WidgetDraft.model_validate({"title": given.title, "spec": spec})
        check_spec(draft.spec, {facts.table.id: (facts.table, facts.columns)})
    except (ValidationError, ApiError) as e:
        logger.info("Left out a suggested widget that can't be drawn: %s", e)
        return None
    return draft


# --- Rules ---------------------------------------------------------------------------------


def series_of(columns: Sequence[DataColumn]) -> DataColumn | None:
    """Return the key column that tells rows of the same date apart, if there is one."""
    kinds = ("string", "integer")
    return next(
        (c for c in columns if c.is_primary_key and c.format is None and c.json_type in kinds), None
    )


def rule_based_layout(subject: TableFacts, series_values: Sequence[Any]) -> list[WidgetDraft]:
    """Choose widgets from the kinds of columns a table has.

    Args:
        subject: The table.
        series_values: The most common values of the column `series_of` returns.
    """
    table_id, columns = subject.table.id, subject.columns
    figures = [c for c in columns if c.json_type in _NUMBERS and not c.is_primary_key]
    if not figures:
        count: dict[str, Any] = {"select": [{"agg": "count"}]}
        return [_widget("Number of rows", table_id, count, kind="stat", value=0)]
    day = next((c for c in columns if c.format in ("date", "date-time")), None)
    series = series_of(columns)
    figure = figures[0]
    average = {"column_id": figure.id, "agg": "avg"}
    drafts = []
    if day is not None:
        by_day = [{"column_id": day.id}, average]
        # The latest first, so that a long history loses its start and not its end.
        latest = [{"position": 0, "descending": True}]
        tiles: list[tuple[str, list[dict[str, Any]]]] = [(figure.title, [])]
        if series is not None:
            tiles = [
                (f"{figure.title}: {value}", [{"column_id": series.id, "op": "=", "value": value}])
                for value in series_values[:MAX_STATS]
            ]
        for title, only in tiles:
            query = {"select": by_day, "filters": only, "order_by": latest, "limit": 30}
            drafts.append(_widget(title, table_id, query, kind="stat", value=1, time=0))
        apart = [{"column_id": series.id}] if series else []
        query = {"select": by_day + apart, "order_by": latest, "limit": MAX_POINTS}
        axes = {"x": 0, "y": [1], "series": 2 if series else None}
        title = f"{figure.title} over time"
        drafts.append(_widget(title, table_id, query, kind="chart", chart="line", **axes))
    category = series or next(
        (c for c in columns if c.json_type == "string" and c.format is None), None
    )
    if category is not None:
        query = {
            "select": [{"column_id": category.id}, average],
            "order_by": [{"position": 1, "descending": True}],
            "limit": MAX_BARS,
        }
        title = f"{figure.title} by {category.title.lower()}"
        drafts.append(_widget(title, table_id, query, kind="chart", chart="bar", x=0, y=[1]))
    if len(figures) > 1:
        other = figures[1]
        query = {"select": [{"column_id": figure.id}, {"column_id": other.id}], "limit": 1000}
        title = f"{figure.title} and {other.title.lower()}"
        drafts.append(_widget(title, table_id, query, kind="chart", chart="scatter", x=0, y=[1]))
    return drafts


def raw_rows(subject: TableFacts) -> WidgetDraft:
    """Return the widget that shows a whole table, which every layout ends with."""
    spec = RawRowsSpec(kind="raw_rows", table_id=subject.table.id)
    return WidgetDraft(title=_as_line(subject.table.title), spec=spec)


def _widget(title: str, table_id: UUID, query: dict[str, Any], **spec: Any) -> WidgetDraft:
    whole = spec | {"query": query | {"table_id": table_id}}
    return WidgetDraft.model_validate({"title": _as_line(title), "spec": whole})


def _as_line(text: str) -> str:
    """Make a title of text that may hold anything a document does."""
    return " ".join(text.split())[:MAX_LINE_CHARS] or "Untitled"
