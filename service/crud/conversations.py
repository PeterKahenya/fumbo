"""Conversations with Fumbo: whose they are, and what is said in them (spec 14, §6.5)."""

import asyncio
import json
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from uuid import UUID

from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from assistant.answer import Said, answer_question
from assistant.parts import DraftPart
from crud.access import AllowedTables, allowed_tables, require_table
from crud.dashboards import add_widget, get_dashboard, get_default
from crud.data import answer_sql
from errors import ApiError, not_found
from models import Conversation, Message, MessageTable, User
from models.conversations import MessageRole
from runtime import Runtime, unit_of_work
from schema.catalogue import TableRef
from schema.conversations import (
    PARTS,
    AnyPart,
    ChartPart,
    ConversationOut,
    ConversationSummary,
    FollowUpsPart,
    MessageOut,
    NewQuestion,
    Pinned,
    TablePart,
    TextPart,
    TracePart,
)
from schema.dashboards import NewWidget
from schema.widgets import QueryResult, SqlQuery
from utils.attempts import count_use, too_many
from utils.sse import HEARTBEAT, sse, sse_end

MAX_QUESTIONS = 20
QUESTIONS_WINDOW_SECONDS = 10 * 60
MAX_LISTED = 200
MAX_TITLE_CHARS = 120
MAX_REMEMBERED = 10  # messages before the question that the model is told
MAX_REMEMBERED_CHARS = 4_000  # of each of them
HEARTBEAT_SECONDS = 15

_WHEN_SHOWN = {"index", "tables"}


# --- Finding them --------------------------------------------------------------------------


async def list_conversations(session: AsyncSession, user: User) -> list[ConversationSummary]:
    """Return the user's conversations in which something was asked, the latest first."""
    found = await session.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id, Conversation.title != "")
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(MAX_LISTED)
    )
    return [_summarise(conversation) for conversation in found]


async def start_conversation(session: AsyncSession, user: User) -> ConversationSummary:
    """Start a conversation. It's listed once something is asked in it."""
    conversation = Conversation(user_id=user.id)
    session.add(conversation)
    await session.flush()
    return _summarise(conversation)


async def get_conversation(
    session: AsyncSession, user: User, conversation_id: UUID
) -> Conversation:
    """Return a user's own conversation.

    Raises:
        ApiError: 404 if it's someone else's, even for an admin, or doesn't exist.
    """
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise not_found("That conversation")
    return conversation


async def describe_conversation(
    session: AsyncSession, allowed: AllowedTables, conversation: Conversation
) -> ConversationOut:
    """Return a conversation, without the parts that draw on tables its owner can't see now."""
    messages = await session.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
    )
    return ConversationOut(
        **dict(_summarise(conversation)),
        messages=await _show(session, allowed, messages.all()),
    )


def _summarise(conversation: Conversation) -> ConversationSummary:
    return ConversationSummary(
        id=conversation.id, title=conversation.title, updated_at=conversation.updated_at
    )


async def _show(
    session: AsyncSession, allowed: AllowedTables, messages: Sequence[Message]
) -> list[MessageOut]:
    """Return messages with only the parts whose tables may all be seen."""
    drawn_on: dict[tuple[UUID, int], set[UUID]] = {}
    for message_id, part, table_id in await session.execute(
        select(MessageTable.message_id, MessageTable.part, MessageTable.table_id).where(
            MessageTable.message_id.in_([message.id for message in messages])
        )
    ):
        drawn_on.setdefault((message_id, part), set()).add(table_id)
    shown = []
    for message in messages:
        parts = []
        for index, piece in enumerate(PARTS.validate_python(message.parts)):
            table_ids = drawn_on.get((message.id, index), set())
            if table_ids <= allowed.keys():
                piece.index, piece.tables = index, _refs(allowed, table_ids)
                parts.append(piece)
        shown.append(
            MessageOut(
                id=message.id,
                role=message.role,
                parts=parts,
                has_hidden_parts=len(parts) < len(message.parts),
                created_at=message.created_at,
            )
        )
    return shown


def _refs(allowed: AllowedTables, table_ids: set[UUID]) -> list[TableRef]:
    return [TableRef(id=t.id, title=t.title) for t in allowed.values() if t.id in table_ids]


# --- Asking --------------------------------------------------------------------------------


async def ask(
    session: AsyncSession,
    runtime: Runtime,
    user: User,
    allowed: AllowedTables,
    conversation: Conversation,
    question: NewQuestion,
) -> None:
    """Add a question to a conversation. `stream_answer` then answers it.

    Raises:
        ApiError: 404 if it names a table the user may not see, or 429 if they have asked too
            much lately.
    """
    for table_id in question.table_ids:
        require_table(allowed, table_id)
    count, seconds_left = await count_use(runtime, f"questions:{user.id}", QUESTIONS_WINDOW_SECONDS)
    if count > MAX_QUESTIONS:
        raise too_many("too_many_questions", "questions", seconds_left)
    await _say(session, conversation, "user", [DraftPart(TextPart(text=question.text))])
    if not conversation.title:
        conversation.title = " ".join(question.text.split())[:MAX_TITLE_CHARS]


async def stream_answer(
    runtime: Runtime, user: User, conversation_id: UUID, question: NewQuestion
) -> AsyncIterator[str]:
    """Answer the last question of a conversation, as server-sent events.

    The words come first, as they arrive, with what is looked at. Then come the finished
    parts, which replace them, and last an event called `end` with the answer's ID. An answer
    nobody waits for is given up. No database connection is held while the model thinks.

    Args:
        runtime: The service's runtime.
        user: Who asked.
        conversation_id: Their conversation, with the question in it.
        question: The question.
    """
    async with unit_of_work(runtime) as work:
        allowed = await allowed_tables(work.session, user)
        messages, drawn_on = await _remember(work.session, allowed, conversation_id)
    names = [allowed[id].name for id in question.table_ids if id in allowed]
    if names:
        messages.append(HumanMessage(f"The question is about: {', '.join(names)}"))
    said: asyncio.Queue[Said | None] = asyncio.Queue()

    async def _answer() -> list[DraftPart]:
        try:
            return await answer_question(runtime, user, messages, drawn_on, said.put_nowait)
        finally:
            said.put_nowait(None)

    answering = asyncio.create_task(_answer())
    try:
        while True:
            try:
                something = await asyncio.wait_for(said.get(), HEARTBEAT_SECONDS)
            except TimeoutError:
                yield HEARTBEAT
                continue
            if something is None:
                break
            yield sse(json.dumps({"type": something.type, "text": something.text}))
        drafts = await answering
    finally:
        answering.cancel()
    async with unit_of_work(runtime) as work:
        conversation = await work.session.get_one(Conversation, conversation_id)
        answer = await _say(work.session, conversation, "assistant", drafts)
        allowed = await allowed_tables(work.session, user)
        [shown] = await _show(work.session, allowed, [answer])
    for part in shown.parts:
        yield sse(json.dumps({"type": "part", "part": part.model_dump(mode="json")}))
    yield sse_end({"message_id": str(answer.id)})


async def _say(
    session: AsyncSession, conversation: Conversation, role: MessageRole, drafts: list[DraftPart]
) -> Message:
    """Add a message to a conversation, and record which tables each of its parts draws on."""
    message = Message(
        conversation_id=conversation.id,
        role=role,
        parts=[draft.part.model_dump(mode="json", exclude=_WHEN_SHOWN) for draft in drafts],
    )
    session.add(message)
    conversation.updated_at = datetime.now(UTC)
    await session.flush()
    session.add_all(
        MessageTable(message_id=message.id, part=index, table_id=table_id)
        for index, draft in enumerate(drafts)
        for table_id in draft.table_ids
    )
    await session.flush()
    return message


async def _remember(
    session: AsyncSession, allowed: AllowedTables, conversation_id: UUID
) -> tuple[list[HumanMessage | AIMessage], set[UUID]]:
    """Return the last messages as the model is told them, and the tables they draw on.

    What the user may not see any more isn't told.
    """
    latest = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(MAX_REMEMBERED + 1)
    )
    told: list[HumanMessage | AIMessage] = []
    drawn_on = set[UUID]()
    for message in await _show(session, allowed, latest.all()[::-1]):
        words = "\n\n".join(filter(None, map(_in_words, message.parts)))
        if message.role == "user":
            told.append(HumanMessage(words))
        else:
            told.append(AIMessage(words[:MAX_REMEMBERED_CHARS] or "(This can't be shown now.)"))
            drawn_on |= {table.id for part in message.parts for table in part.tables}
    return told, drawn_on


def _in_words(part: AnyPart) -> str:
    match part:
        case FollowUpsPart() | TracePart():
            return ""
        case ChartPart() | TablePart():
            return f"(A {part.kind} was shown here: {part.title})"
        case TextPart():
            return part.text
        case _:
            return json.dumps(part.model_dump(exclude=_WHEN_SHOWN | {"kind"}), ensure_ascii=False)


# --- What an answer shows ------------------------------------------------------------------


async def read_part_data(
    session: AsyncSession,
    runtime: Runtime,
    user: User,
    allowed: AllowedTables,
    message_id: UUID,
    index: int,
) -> QueryResult:
    """Return what a chart or table of an answer shows, read now.

    Raises:
        ApiError: 404 if the user may not see it, or there's no such part. 422 if it isn't a
            chart or table, or can't be read any more.
    """
    part = await _get_drawn_part(session, user, allowed, message_id, index)
    query = part.spec.query
    if not isinstance(query, SqlQuery):
        raise TypeError("An answer's charts and tables are kept as SQL.")
    return (await answer_sql(session, runtime, allowed, query)).result


async def pin_part(
    session: AsyncSession,
    user: User,
    allowed: AllowedTables,
    message_id: UUID,
    index: int,
    dashboard_id: UUID | None,
) -> Pinned:
    """Copy a chart or table of an answer to a dashboard.

    Args:
        session: The database session.
        user: Who pins it.
        allowed: The tables they may see.
        message_id: The answer.
        index: Which part of it.
        dashboard_id: The dashboard. The user's default one if left out.

    Raises:
        ApiError: 403 if the user may not change the dashboard. 404 if they may not see it or
            the part, or there's no such one. 409 if the dashboard is full. 422 if the part
            isn't a chart or table, or can't be read any more.
    """
    part = await _get_drawn_part(session, user, allowed, message_id, index)
    if dashboard_id is None:
        dashboard = await get_default(session, user, allowed)
    else:
        dashboard = await get_dashboard(session, user, allowed, dashboard_id, for_change=True)
    new = NewWidget(title=part.title, spec=part.spec)
    widget = await add_widget(session, allowed, dashboard, new, "pinned_answer")
    widget.pinned_from_message_id = message_id
    return Pinned(dashboard_id=dashboard.id, widget_id=widget.id)


async def _get_drawn_part(
    session: AsyncSession, user: User, allowed: AllowedTables, message_id: UUID, index: int
) -> ChartPart | TablePart:
    message = await session.scalar(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.id == message_id, Conversation.user_id == user.id)
    )
    shown = await _show(session, allowed, [message] if message else [])
    part = next((part for m in shown for part in m.parts if part.index == index), None)
    if part is None:
        raise not_found("That part of an answer")
    if not isinstance(part, ChartPart | TablePart):
        raise ApiError(422, "no_query", "Only charts and tables have data of their own.")
    return part
