"""Questions and answers, as people see them (spec 14)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, TypeAdapter

from models.conversations import MessageRole
from schema.base import Body, Line, Prose, check_storable
from schema.catalogue import TableRef
from schema.widgets import ChartSpec, TableSpec

MAX_QUESTION_CHARS = 4_000
MAX_NAMED_TABLES = 10
MAX_FACTS = 30

type Words = Annotated[Prose, Field(min_length=1)]
type Component = Literal["MetricCard", "Comparison", "Timeline", "KeyValueList"]
type Tone = Literal["info", "warning"]


# --- What an answer is made of ---------------------------------------------------------------


class Part(BaseModel):
    """One piece of a message. The two fields here are worked out when it's shown."""

    index: int = 0
    """Its place in the message, which stays the same when others are hidden."""
    tables: list[TableRef] = []
    """The tables it draws on."""


class TextPart(Part):
    """Words, in Markdown."""

    kind: Literal["text"] = "text"
    text: Words


class ChartPart(Part):
    """A chart. Its data is read each time it's shown."""

    kind: Literal["chart"] = "chart"
    title: Line
    spec: ChartSpec


class TablePart(Part):
    """A list of rows. Its data is read each time it's shown."""

    kind: Literal["table"] = "table"
    title: Line
    spec: TableSpec


class Fact(BaseModel):
    """A value with what it is, and anything to add."""

    label: Line
    value: Line
    detail: Prose = ""


class FactsPart(Part):
    """Figures shown by one of the web's components."""

    kind: Literal["ui"] = "ui"
    component: Component
    title: Line | None = None
    items: list[Fact] = Field(min_length=1, max_length=MAX_FACTS)


class CalloutPart(Part):
    """Something to take note of."""

    kind: Literal["ui"] = "ui"
    component: Literal["Callout"] = "Callout"
    text: Words
    tone: Tone = "info"


class NoticePart(Part):
    """What Fumbo says about its own answer, such as that part of it is missing."""

    kind: Literal["notice"] = "notice"
    text: str


class FollowUpsPart(Part):
    """Questions to ask next."""

    kind: Literal["follow_ups"] = "follow_ups"
    questions: list[Line]


class TracePart(Part):
    """What Fumbo looked at, a line at a time."""

    kind: Literal["trace"] = "trace"
    lines: list[str]


type UiPart = Annotated[FactsPart | CalloutPart, Field(discriminator="component")]
type AnyPart = Annotated[
    TextPart | ChartPart | TablePart | UiPart | NoticePart | FollowUpsPart | TracePart,
    Field(discriminator="kind"),
]

PARTS: TypeAdapter[list[AnyPart]] = TypeAdapter(list[AnyPart])


# --- Conversations -------------------------------------------------------------------------


class NewQuestion(Body):
    """A question to ask."""

    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS),
        AfterValidator(check_storable),
    ]
    table_ids: list[UUID] = Field(default=[], max_length=MAX_NAMED_TABLES)
    """The tables it names, if it names any."""


class ConversationSummary(BaseModel):
    """A conversation, as lists show it."""

    id: UUID
    title: str
    updated_at: datetime


class ConversationList(BaseModel):
    """The user's conversations, the latest first."""

    conversations: list[ConversationSummary]


class MessageOut(BaseModel):
    """A question, or the parts of an answer that the reader may still see."""

    id: UUID
    role: MessageRole
    parts: list[AnyPart]
    has_hidden_parts: bool
    """Whether some draw on tables the reader can't see any more."""
    created_at: datetime


class ConversationOut(ConversationSummary):
    """A conversation with everything said in it."""

    messages: list[MessageOut]


class PinTarget(Body):
    """The dashboard to pin to."""

    dashboard_id: UUID


class Pinned(BaseModel):
    """Where a part of an answer was pinned."""

    dashboard_id: UUID
    widget_id: UUID
