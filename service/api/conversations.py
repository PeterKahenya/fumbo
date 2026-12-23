"""Asking Fumbo about the data (spec 14)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path
from fastapi.responses import StreamingResponse

from api.allowed import Allowed
from crud.conversations import (
    ask,
    describe_conversation,
    get_conversation,
    list_conversations,
    pin_part,
    read_part_data,
    start_conversation,
    stream_answer,
)
from dependencies import CurrentUser, RuntimeDep, WorkDep
from schema.conversations import (
    ConversationList,
    ConversationOut,
    ConversationSummary,
    NewQuestion,
    Pinned,
    PinTarget,
)
from schema.widgets import QueryResult
from utils.sse import sse_response

router = APIRouter(tags=["Conversations"])

type PartIndex = Annotated[int, Path(ge=0, le=1000)]


@router.get("/conversations")
async def read_conversations(user: CurrentUser, work: WorkDep) -> ConversationList:
    """List the user's conversations, the latest first."""
    return ConversationList(conversations=await list_conversations(work.session, user))


@router.post("/conversations", status_code=201)
async def make_conversation(user: CurrentUser, work: WorkDep) -> ConversationSummary:
    """Start a conversation."""
    return await start_conversation(work.session, user)


@router.get("/conversations/{conversation_id}")
async def read_conversation(
    conversation_id: UUID, user: CurrentUser, allowed: Allowed, work: WorkDep
) -> ConversationOut:
    """Return a conversation, without what draws on tables the user can't see any more."""
    conversation = await get_conversation(work.session, user, conversation_id)
    return await describe_conversation(work.session, allowed, conversation)


@router.post("/conversations/{conversation_id}/messages", response_class=StreamingResponse)
async def ask_question(
    conversation_id: UUID,
    question: NewQuestion,
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
) -> StreamingResponse:
    """Ask a question and stream the answer as server-sent events.

    Each event is JSON with a `type`: `token` has more of the answer's words, `trace` says what
    Fumbo is looking at, and `part` has a finished part. The parts replace the words. The last
    event is called `end` and holds the answer's `message_id`.
    """
    conversation = await get_conversation(work.session, user, conversation_id)
    await ask(work.session, runtime, user, allowed, conversation, question)
    return sse_response(stream_answer(runtime, user, conversation_id, question))


@router.get("/messages/{message_id}/parts/{index}/data")
async def read_data_of_part(
    message_id: UUID,
    index: PartIndex,
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
) -> QueryResult:
    """Return what a chart or table of an answer shows, as the data is now."""
    return await read_part_data(work.session, runtime, user, allowed, message_id, index)


@router.post("/messages/{message_id}/parts/{index}/pin", status_code=201)
async def pin_part_of_answer(
    message_id: UUID,
    index: PartIndex,
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    pin: PinTarget | None = None,
) -> Pinned:
    """Copy a chart or table of an answer to a dashboard the user can change."""
    dashboard_id = pin.dashboard_id if pin else None
    return await pin_part(work.session, user, allowed, message_id, index, dashboard_id)
