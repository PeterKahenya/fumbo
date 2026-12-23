"""What charts, tables and figures show (architecture §6.4).

The web holds the same shapes in `lib/types/widgets.ts`. Tables and columns are named by ID,
so a widget keeps working when the agent renames them.
"""

from collections.abc import Iterable, Sequence
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    Discriminator,
    Field,
    Tag,
    TypeAdapter,
    model_validator,
)

from schema.base import Body, Line, Prose, check_line

MAX_POINTS = 2_000  # what a chart can draw; more would only be slower
MAX_SELECTED = 20
MAX_FILTERS = 20
MAX_LINES = 8  # there are eight colours for them
MAX_SQL_CHARS = 10_000
MAX_SQL_COLUMNS = 50

type Aggregate = Literal["count", "sum", "avg", "min", "max"]
type Bucket = Literal["day", "week", "month", "quarter", "year"]
type FilterOp = Literal[
    "=", "!=", "<", "<=", ">", ">=", "in", "contains", "is_empty", "is_not_empty"
]
type ChartKind = Literal["line", "area", "bar", "scatter", "heatmap"]
type Position = Annotated[int, Field(ge=0)]
"""Which of a query's selected columns, counted from 0."""


# --- Queries -------------------------------------------------------------------------------


class Selected(Body):
    """A column to show, or a figure worked out from it."""

    column_id: UUID | None = None
    """Left out only to count rows."""
    agg: Aggregate | None = None
    bucket: Bucket | None = None
    """Puts dates together by their week, month and so on."""

    @model_validator(mode="after")
    def _is_something(self) -> Self:
        if self.column_id is None and self.agg != "count":
            raise ValueError("Choose a column.")
        if self.agg is not None and self.bucket is not None:
            raise ValueError("Choose either a figure or a period.")
        return self


class Filter(Body):
    """A condition the rows have to meet."""

    column_id: UUID
    op: FilterOp
    value: Any = None
    """A list for `in`; nothing for `is_empty` and `is_not_empty`."""


class Order(Body):
    """What to put rows in order by."""

    position: Position
    descending: bool = False


class Query(Body):
    """A question about one table.

    When any selected column is a figure, the rows are grouped by the others.
    """

    table_id: UUID
    select: list[Selected] = Field(min_length=1, max_length=MAX_SELECTED)
    filters: list[Filter] = Field(default=[], max_length=MAX_FILTERS)
    order_by: list[Order] = Field(default=[], max_length=MAX_SELECTED)
    limit: int = Field(default=500, ge=1, le=MAX_POINTS)

    @model_validator(mode="after")
    def _orders_by_what_it_selects(self) -> Self:
        check_positions(self, *(order.position for order in self.order_by))
        return self


class SqlQuery(Body):
    """A question that takes SQL to ask, such as one about several tables.

    Only `utils/sql_queries.py` makes these. The SQL names tables and columns by ID.
    """

    sql: str = Field(min_length=1, max_length=2 * MAX_SQL_CHARS)  # IDs are longer than names
    table_ids: list[UUID] = Field(max_length=MAX_SELECTED)
    """The tables it reads."""
    titles: list[Line | None] = Field(min_length=1, max_length=MAX_SQL_COLUMNS)
    """What each column of the result is called; null for the name of the stored column."""


def _kind_of_question(given: Any) -> str:
    is_sql = "sql" in given if isinstance(given, dict) else isinstance(given, SqlQuery)
    return "sql" if is_sql else "columns"


type Question = Annotated[
    Annotated[Query, Tag("columns")] | Annotated[SqlQuery, Tag("sql")],
    Discriminator(_kind_of_question),
]


class ResultColumn(BaseModel):
    """What a column of a result holds and how it's written."""

    title: str
    type: str
    format: str | None
    decimals: int | None


class QueryResult(BaseModel):
    """The answer to a query."""

    columns: list[ResultColumn]
    rows: list[list[Any]]
    is_cut_short: bool
    """Whether there were more rows than the limit."""


def check_positions(query: Query | SqlQuery, *positions: int) -> None:
    """Check that a query selects a column at each position.

    Raises:
        ValueError: If one is past the last.
    """
    width = len(query.titles if isinstance(query, SqlQuery) else query.select)
    if any(position >= width for position in positions):
        raise ValueError("Choose from the columns that are selected.")


# --- Widgets -------------------------------------------------------------------------------


class ChartSpec(Body):
    """A chart."""

    kind: Literal["chart"]
    chart: ChartKind
    query: Question
    x: Position
    y: list[Position] = Field(min_length=1, max_length=MAX_LINES)
    """The figures. A heat map has one, which its colour shows."""
    series: Position | None = None
    """The column that tells lines or bars apart; a heat map's second axis."""

    @model_validator(mode="after")
    def _draws_what_it_selects(self) -> Self:
        series = [] if self.series is None else [self.series]
        check_positions(self.query, self.x, *self.y, *series)
        if self.chart == "heatmap" and (not series or len(self.y) > 1):
            raise ValueError("A heat map needs two axes and one figure.")
        if series and len(self.y) > 1:
            raise ValueError("Choose either several figures or a column to tell them apart.")
        return self


class StatSpec(Body):
    """One figure. With a time, it's the latest one, beside how it changed."""

    kind: Literal["stat"]
    query: Question
    value: Position
    time: Position | None = None
    context: Prose = ""
    """A few words under it, such as where it comes from."""

    @model_validator(mode="after")
    def _shows_what_it_selects(self) -> Self:
        check_positions(self.query, self.value, *([] if self.time is None else [self.time]))
        return self


class TableSpec(Body):
    """The rows of a query."""

    kind: Literal["table"]
    query: Question


class RawRowsSpec(Body):
    """A whole table, page by page."""

    kind: Literal["raw_rows"]
    table_id: UUID


class TextSpec(Body):
    """A note."""

    kind: Literal["text"]
    text: Annotated[Prose, AfterValidator(lambda text: text or check_line(text))]


type WidgetSpec = Annotated[
    ChartSpec | StatSpec | TableSpec | RawRowsSpec | TextSpec, Field(discriminator="kind")
]

WIDGET_SPECS: TypeAdapter[WidgetSpec] = TypeAdapter(WidgetSpec)


class WidgetDraft(Body):
    """A widget that isn't on a dashboard yet."""

    title: Line
    spec: WidgetSpec


def query_of(spec: WidgetSpec) -> Query | SqlQuery | None:
    """Return the query behind a widget, if it has one."""
    return spec.query if isinstance(spec, ChartSpec | StatSpec | TableSpec) else None


def tables_of(spec: WidgetSpec) -> set[UUID]:
    """Return the tables a widget reads."""
    if isinstance(spec, RawRowsSpec):
        return {spec.table_id}
    query = query_of(spec)
    if isinstance(query, SqlQuery):
        return set(query.table_ids)
    return {query.table_id} if query else set()


# --- Layout --------------------------------------------------------------------------------

GRID_COLUMNS = 12


class Place(Body):
    """Where a widget is on its dashboard, in columns and rows of the grid."""

    x: int = Field(ge=0, lt=GRID_COLUMNS)
    y: int = Field(ge=0, le=10_000)
    w: int = Field(ge=1, le=GRID_COLUMNS)
    h: int = Field(ge=1, le=40)

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.x + self.w > GRID_COLUMNS:
            raise ValueError("This reaches past the edge.")
        return self


_SIZES = {"stat": (3, 2), "text": (6, 2), "raw_rows": (12, 8)}


def arrange(specs: Iterable[WidgetSpec], top: int = 0) -> list[Place]:
    """Place widgets of their usual sizes in rows, one after another.

    Args:
        specs: The widgets, in reading order.
        top: The first free row.
    """
    places = []
    x, y, tallest = 0, top, 0
    for spec in specs:
        w, h = _SIZES.get(spec.kind, (6, 5))
        if x + w > GRID_COLUMNS:
            x, y, tallest = 0, y + tallest, 0
        places.append(Place(x=x, y=y, w=w, h=h))
        x, tallest = x + w, max(tallest, h)
    return places


def place_after(places: Sequence[Place], spec: WidgetSpec) -> Place:
    """Find a place for one more widget: beside the last ones if it fits, or else below them."""
    [place] = arrange([spec], top=max((there.y + there.h for there in places), default=0))
    last_row = max((there.y for there in places), default=0)
    right = max((there.x + there.w for there in places if there.y + there.h > last_row), default=0)
    if right + place.w > GRID_COLUMNS:
        return place
    return place.model_copy(update={"x": right, "y": last_row})
