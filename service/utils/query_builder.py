"""Turning a widget's question into SQL (architecture §6.4).

Names come only from the schema description, values are always bound, and only the
aggregates below exist. What doesn't fit the table is refused before it reaches the database.
"""

import operator
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import (
    BigInteger,
    Boolean,
    ColumnElement,
    Date,
    DateTime,
    Numeric,
    Select,
    Text,
    Time,
    Uuid,
    and_,
    cast,
    column,
    func,
    select,
    table,
)
from sqlalchemy.types import TypeEngine

from errors import ApiError, invalid, not_found
from models import DataColumn, DataTable
from schema.base import check_storable
from schema.catalogue import ColumnOut
from schema.widgets import (
    Aggregate,
    ChartSpec,
    Filter,
    Query,
    ResultColumn,
    Selected,
    SqlQuery,
    WidgetSpec,
    query_of,
    tables_of,
)
from utils.clock import LOCAL_TIMEZONE
from utils.sql_queries import DescribedTables, prepare_sql

MAX_LISTED_VALUES = 200

_AGGREGATES: dict[Aggregate, tuple[Callable[[Any], ColumnElement[Any]], str]] = {
    "count": (func.count, "Number of"),
    "sum": (func.sum, "Total"),
    "avg": (func.avg, "Average"),
    "min": (func.min, "Lowest"),
    "max": (func.max, "Highest"),
}
_NUMBERS = {"number", "integer"}
_DATES = {"date", "date-time"}
_TYPES: dict[str, TypeEngine[Any]] = {
    "number": Numeric(),
    "integer": BigInteger(),
    "boolean": Boolean(),
    "date": Date(),
    "date-time": DateTime(timezone=True),
    "time": Time(),
    "uuid": Uuid(),
}


_COMPARISONS: dict[str, Callable[[ColumnElement[Any], Any], ColumnElement[bool]]] = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


@dataclass(frozen=True)
class BuiltQuery:
    """A statement, with what each of its columns is called and holds."""

    statement: Select[*tuple[Any, ...]]
    columns: list[ResultColumn]
    limit: int
    """One less than the statement asks for, which tells whether there was more."""


def build_query(
    stored: DataTable, columns: Sequence[DataColumn], query: Query, *, since: date | None = None
) -> BuiltQuery:
    """Turn a question about a table into a statement.

    Args:
        stored: The table, which the reader may see.
        columns: Its columns.
        query: The question.
        since: Only rows from this day on, if the table has a date to go by.

    Raises:
        ApiError: 422 if a column doesn't exist, or a figure, period or value doesn't suit it.
    """
    builder = _Builder(columns)
    expressions = [builder.expression(selected) for selected in query.select]
    statement = (
        select(*(e.label(f"c{position}") for position, e in enumerate(expressions)))
        .select_from(table(stored.name, schema="data"))
        .where(and_(True, *(builder.condition(condition) for condition in query.filters)))
    )
    if since is not None:
        statement = statement.where(*builder.since(query, since))
    plain = [e for e, s in zip(expressions, query.select, strict=True) if s.agg is None]
    if len(plain) < len(expressions):
        statement = statement.group_by(*plain)
    asked = [
        expressions[order.position].desc().nulls_last()
        if order.descending
        else expressions[order.position].asc().nulls_last()
        for order in query.order_by
    ]
    # The rest keeps the order the same every time.
    statement = statement.order_by(*asked, *plain).limit(query.limit + 1)
    return BuiltQuery(statement, [builder.describe(s) for s in query.select], query.limit)


def check_spec(spec: WidgetSpec, described: DescribedTables) -> None:
    """Check that a widget can be drawn from the tables as they are now.

    Args:
        spec: The widget.
        described: The tables it may read, by ID, with their columns.

    Raises:
        ApiError: 404 if it reads another table, or 422 if its query doesn't fit its table or
            what it should draw isn't a number.
    """
    for table_id in tables_of(spec):
        if table_id not in described:
            raise not_found("That table")
    query = query_of(spec)
    if query is None:
        return
    if isinstance(query, SqlQuery):
        prepare_sql(query, described)  # whether its figures are numbers is known once it runs
        return
    built = build_query(*described[query.table_id], query)
    figures = spec.y if isinstance(spec, ChartSpec) else []
    for position in figures:
        if built.columns[position].type not in _NUMBERS:
            raise invalid({"y": f"{built.columns[position].title} has no numbers to draw."})


class _Builder:
    def __init__(self, columns: Sequence[DataColumn]) -> None:
        self.columns: Mapping[UUID, DataColumn] = {c.id: c for c in columns}

    def _column(self, column_id: UUID) -> DataColumn:
        found = self.columns.get(column_id)
        if found is None:
            raise ApiError(422, "column_gone", "A column this uses doesn't exist any more.")
        return found

    def expression(self, selected: Selected) -> ColumnElement[Any]:
        if selected.column_id is None:
            return func.count()
        stored = self._column(selected.column_id)
        value = _reference(stored)
        if selected.bucket is not None:
            if stored.format not in _DATES:
                raise invalid({"select": f"{stored.title} has no dates to put together."})
            return cast(func.date_trunc(selected.bucket, _local(stored)), Date())
        if selected.agg is None:
            return value
        if selected.agg in ("sum", "avg") and stored.json_type not in _NUMBERS:
            raise invalid({"select": f"{stored.title} has no numbers to add up."})
        if selected.agg in ("min", "max") and stored.json_type in ("boolean", "object", "array"):
            raise invalid({"select": f"{stored.title} has no lowest or highest value."})
        return _AGGREGATES[selected.agg][0](value)

    def describe(self, selected: Selected) -> ResultColumn:
        if selected.column_id is None:
            return ResultColumn(title="Number of rows", type="integer", format=None, decimals=None)
        stored = ColumnOut.of(self._column(selected.column_id))
        shown = ResultColumn(
            title=stored.title, type=stored.type, format=stored.format, decimals=stored.decimals
        )
        if selected.bucket is not None:
            shown.format = "date"
        if selected.agg is not None:
            shown.title = f"{_AGGREGATES[selected.agg][1]} {shown.title}"
        if selected.agg == "count":
            shown.type, shown.format, shown.decimals = "integer", None, None
        elif selected.agg == "avg":
            shown.type = "number"
        return shown

    def condition(self, given: Filter) -> ColumnElement[bool]:
        stored = self._column(given.column_id)
        value = _reference(stored)
        if given.op in ("is_empty", "is_not_empty"):
            return value.is_(None) if given.op == "is_empty" else value.is_not(None)
        if stored.json_type in ("object", "array"):
            raise invalid({"filters": f"{stored.title} can't be compared."})
        if given.op == "in":
            if not isinstance(given.value, list) or len(given.value) > MAX_LISTED_VALUES:
                raise invalid({"filters": f"List up to {MAX_LISTED_VALUES} values."})
            return value.in_([_value(stored, item) for item in given.value])
        wanted = _value(stored, given.value)
        if given.op == "contains":
            if not isinstance(wanted, str):
                raise invalid({"filters": f"{stored.title} isn't text to search in."})
            return value.icontains(wanted, autoescape=True)
        return _COMPARISONS[given.op](value, wanted)

    def since(self, query: Query, day: date) -> list[ColumnElement[bool]]:
        """Return the condition that rows are from a day on, by the date the query shows."""
        shown = [self._column(s.column_id) for s in query.select if s.column_id is not None]
        dated = [c for c in (*shown, *self.columns.values()) if c.format in _DATES]
        return [_local(dated[0]) >= day] if dated else []


def _reference(stored: DataColumn) -> ColumnElement[Any]:
    return column(stored.name, _TYPES.get(stored.format or stored.json_type, Text()))


def _local(stored: DataColumn) -> ColumnElement[Any]:
    """Return a date, or a time as the clock showed it where Fumbo is used."""
    value = _reference(stored)
    return func.timezone(LOCAL_TIMEZONE, value) if stored.format == "date-time" else value


def _value(stored: DataColumn, given: Any) -> Any:
    """Turn a value from JSON into one that can be compared with a column's."""
    read: Callable[[Any], Any] = _READERS.get(stored.format or stored.json_type, _text)
    try:
        return read(given)
    except (TypeError, ValueError, InvalidOperation) as e:
        raise invalid({"filters": f"{stored.title} can't be compared with that."}) from e


def _uuid(given: Any) -> UUID:
    return UUID(_text(given))


def _text(given: Any) -> str:
    if not isinstance(given, str):
        raise TypeError(given)
    return check_storable(given)


def _number(given: Any) -> Decimal:
    if isinstance(given, bool) or not isinstance(given, int | float | str):
        raise TypeError(given)
    number = Decimal(str(given))
    if not number.is_finite():
        raise ValueError(given)
    return number


def _moment(given: Any) -> datetime:
    moment = datetime.fromisoformat(given)
    return moment if moment.tzinfo else moment.replace(tzinfo=ZoneInfo(LOCAL_TIMEZONE))


def _boolean(given: Any) -> bool:
    if not isinstance(given, bool):
        raise TypeError(given)
    return given


_READERS: dict[str, Callable[[Any], Any]] = {
    "number": _number,
    "integer": _number,
    "boolean": _boolean,
    "date": date.fromisoformat,
    "date-time": _moment,
    "time": time.fromisoformat,
    "uuid": _uuid,
}
