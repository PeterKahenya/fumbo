"""Answering a question with a language model that can only look (architecture §6.5)."""

import asyncio
import logging
import re
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, AgentState
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import AIMessage, AIMessageChunk, AnyMessage, HumanMessage
from langchain_core.utils.json import parse_partial_json
from langgraph.runtime import Runtime as GraphRuntime
from openai import OpenAIError

from assistant.parts import Answer, DraftPart, GivenPart, make_parts
from assistant.tools import TOOLS, AnswerContext
from models import User
from runtime import Runtime
from schema.conversations import NoticePart, TracePart

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS = 10
MAX_ANSWER_TOKENS = 300_000  # input and output over all steps; caps what one question can cost
ANSWER_TIMEOUT_SECONDS = 180  # someone is watching
TOKEN_STEP_CHARS = 40  # how much more of an answer has to arrive before it's read again

_PROMPT = (Path(__file__).parent / "prompts" / "ask.md").read_text()
_MODEL_NODE = "model"
_HALF_CHARACTER_RE = re.compile("[\ud800-\udfff]$")
_TOO_MUCH = "Fumbo looked at a lot without finding the answer. Ask something narrower."
_NO_ANSWER = "Fumbo couldn't answer just now. Try again in a moment."


class AnswerTooLongError(RuntimeError):
    """The model used up what one answer may take."""


@dataclass(frozen=True)
class Said:
    """Something to show while the answer is being made."""

    type: Literal["token", "trace"]
    text: str


class AnswerLimits(AgentMiddleware[AgentState[Any], AnswerContext]):
    """End an answer that needs too many steps, before the next one is taken."""

    def after_model(
        self, state: AgentState[Any], runtime: GraphRuntime[AnswerContext]
    ) -> dict[str, Any] | None:
        """Check after each of the model's turns, unless it has answered."""
        said = [message for message in state["messages"] if isinstance(message, AIMessage)]
        if state.get("structured_response") is not None or not said[-1].tool_calls:
            return None
        tokens = sum(m.usage_metadata["total_tokens"] for m in said if m.usage_metadata)
        if sum(len(m.tool_calls) for m in said) > MAX_TOOL_CALLS or tokens > MAX_ANSWER_TOKENS:
            raise AnswerTooLongError
        return None


async def answer_question(
    runtime: Runtime,
    user: User,
    messages: Sequence[HumanMessage | AIMessage],
    drawn_on: set[UUID],
    say: Callable[[Said], None],
) -> list[DraftPart]:
    """Answer the last of `messages`.

    Args:
        runtime: The service's runtime.
        user: Who asks. Only the tables they may see can be read.
        messages: What was said before, then the question.
        drawn_on: The tables that what was said before draws on.
        say: Called with the answer's words as they arrive, and with what is looked at.

    Returns:
        The parts of the answer. If there's no answer, they say so.
    """
    lines: list[str] = []

    def _trace(line: str) -> None:
        lines.append(line)
        say(Said("trace", line))

    context = AnswerContext(runtime, user, _trace, read=set(drawn_on))
    try:
        async with asyncio.timeout(ANSWER_TIMEOUT_SECONDS):
            answer = await _ask_model(runtime, messages, context, say)
    except AnswerTooLongError:
        drafts = [DraftPart(NoticePart(text=_TOO_MUCH), context.read)]
    except (OpenAIError, TimeoutError):
        logger.exception("The language model couldn't answer a question")
        drafts = [DraftPart(NoticePart(text=_NO_ANSWER), context.read)]
    else:
        drafts = await make_parts(runtime, user, answer, context.read)
    if lines:
        drafts.append(DraftPart(TracePart(lines=lines), context.read))
    return drafts


async def _ask_model(
    runtime: Runtime,
    messages: Sequence[HumanMessage | AIMessage],
    context: AnswerContext,
    say: Callable[[Said], None],
) -> Answer:
    agent = create_agent(
        runtime.assistant,
        TOOLS,
        system_prompt=_PROMPT,
        middleware=[AnswerLimits()],
        response_format=ToolStrategy(Answer),
        context_schema=AnswerContext,
    )
    told: list[AnyMessage | dict[str, Any]] = [*messages]
    words = AnswerWords(say)
    answer = Answer(parts=[])
    stream: AsyncIterator[Any] = agent.astream(
        {"messages": told}, context=context, stream_mode=["messages", "updates"]
    )
    async for mode, data in stream:
        if mode == "messages":
            chunk, metadata = data
            if isinstance(chunk, AIMessageChunk) and metadata.get("langgraph_node") == _MODEL_NODE:
                words.hear(chunk)
            continue
        update = data.get(_MODEL_NODE) or {}
        if (given := update.get("structured_response")) is not None:
            answer = given
        elif update.get("messages"):
            # A model may also answer in plain words.
            answer = Answer(parts=[GivenPart(kind="text", text=str(update["messages"][-1].text))])
    return answer


class AnswerWords:
    """Finds the words of an answer in what the model streams, and passes on the new ones."""

    def __init__(self, say: Callable[[Said], None]) -> None:
        """Pass the words on to `say`."""
        self._say = say
        self._message: str | None = None
        self._call: int | str | None = None
        self._written = ""  # the arguments of the call that gives the answer, so far
        self._read_chars = 0
        self._said = ""

    def hear(self, chunk: AIMessageChunk) -> None:
        """Take in the next piece the model streamed."""
        if chunk.id != self._message:
            self._message, self._call = chunk.id, None
            self._written, self._read_chars, self._said = "", 0, ""
        if chunk.text:
            self._say(Said("token", str(chunk.text)))
        for call in chunk.tool_call_chunks:
            if call["name"] == Answer.__name__:
                self._call = call["index"]
            if self._call is not None and call["index"] == self._call:
                self._written += call["args"] or ""
        if len(self._written) - self._read_chars >= TOKEN_STEP_CHARS:
            self._read_chars = len(self._written)
            self._pass_on(_text_of(self._written))

    def _pass_on(self, text: str) -> None:
        if len(text) > len(self._said) and text.startswith(self._said):
            self._say(Said("token", text[len(self._said) :]))
            self._said = text


def _text_of(written: str) -> str:
    """Return the text parts of an answer that is only partly written."""
    try:
        parts = parse_partial_json(written).get("parts", [])
        texts = [part["text"] for part in parts if part.get("kind") == "text" and part.get("text")]
        # The second half of a character may still be on its way.
        return _HALF_CHARACTER_RE.sub("", "\n\n".join(texts))
    except (ValueError, AttributeError, TypeError):
        return ""
