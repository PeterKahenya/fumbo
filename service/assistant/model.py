"""Building a language model from its name (architecture §5.4, plan §2.4).

The agent and the service each have a copy of this file, and a test keeps them the same.

Models are named `provider:model`, so switching provider is a change of setting.
`fake:<path>` names a scripted model for tests: a JSON file of turns, each with the
message and tool calls the model should return, played back in order. A folder holds
several, each for the questions that contain what its `said` names.
"""

import json
import logging
import os
import re
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import BaseModel, JsonValue, ValidationError

from config import ConfigurationError, Environment

logger = logging.getLogger(__name__)

FAKE_PROVIDER = "fake"
MODEL_TIMEOUT_SECONDS = 300  # an answer about a long document can take minutes
MODEL_MAX_RETRIES = 3  # rides out brief provider outages without stalling a run for long

# OpenAI's reasoning models only combine reasoning with tools on the Responses API.
_PROVIDER_OPTIONS: dict[str, dict[str, Any]] = {"openai": {"use_responses_api": True}}


def make_model(spec: str, environment: Environment) -> BaseChatModel:
    """Build the chat model named by `spec`.

    Args:
        spec: `provider:model`, such as `openai:gpt-5.6-luna`, or `fake:<path>` for
            a scripted model read from a JSON file, or from a folder of them.
        environment: The running environment. Scripted models are refused in
            production.

    Returns:
        The chat model, with a timeout and retries when it calls a provider.

    Raises:
        ConfigurationError: If `spec` isn't `provider:model`, names an unknown
            provider or one whose package isn't installed, or names a scripted
            model in production or one whose script can't be read.
    """
    provider, _, model = spec.partition(":")
    if not provider or not model:
        raise ConfigurationError(
            f"The model {spec!r} must be written as provider:model, "
            "for example openai:gpt-5.6-luna."
        )
    if provider == FAKE_PROVIDER:
        if environment == "production":
            raise ConfigurationError("Scripted `fake:` models can't be used in production.")
        return _scripted_model(Path(model))
    options = _PROVIDER_OPTIONS.get(provider, {})
    if provider == "openai" and not os.environ.get("OPENAI_API_KEY"):
        # Everything that doesn't need the model still works, and what does says it failed.
        logger.warning("OPENAI_API_KEY isn't set, so the language model will refuse every request")
        options = options | {"api_key": "not-set"}
    try:
        chat_model = init_chat_model(
            model,
            model_provider=provider,
            timeout=MODEL_TIMEOUT_SECONDS,
            max_retries=MODEL_MAX_RETRIES,
            **options,
        )
    except ImportError as e:
        raise ConfigurationError(
            f"The model {spec!r} needs a package that isn't installed: {e}"
        ) from e
    except ValueError as e:
        raise ConfigurationError(
            f"The model {spec!r} names an unknown provider {provider!r}: {e}"
        ) from e
    if not isinstance(chat_model, BaseChatModel):
        raise ConfigurationError(f"The model {spec!r} isn't a chat model.")
    return chat_model


# --- Scripted models -------------------------------------------------------------------------


class ScriptedToolCall(BaseModel):
    """One tool call in a scripted turn."""

    id: str
    name: str
    args: dict[str, JsonValue] = {}


class ScriptedTurn(BaseModel):
    """What the scripted model answers on one call."""

    content: str = ""
    tool_calls: list[ScriptedToolCall] = []
    tokens: int = 0
    """How many tokens the turn is counted as using."""
    seconds: float = 0
    """How long the answer takes, so that a run can be watched while it goes."""


class Script(BaseModel):
    """A scripted model's whole conversation, as stored in its JSON file."""

    said: str = ""
    """What a message has to contain for this script to answer it."""
    turns: list[ScriptedTurn]


class ScriptedChatModel(BaseChatModel):
    """A fake chat model that plays back scripted turns and accepts bound tools.

    It answers with the turn the conversation has reached, counting the answers
    already in it. It keeps no state of its own, so a run resumed in another process
    carries on where its script was. The tools are ignored: the script already says
    which tools the model calls.

    With several scripts, the latest message that one of them is for decides which one
    answers, and the script starts there.
    """

    scripts: list[Script]
    """Those for certain messages first."""

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        """Return the model itself: a script doesn't depend on the tools offered."""
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        script, since = self._script_for(messages)
        reached = sum(isinstance(message, AIMessage) for message in since)
        if reached >= len(script.turns):
            raise RuntimeError("The scripted model has no turns left.")
        turn = script.turns[reached]
        if turn.seconds:
            time.sleep(turn.seconds)
        answer = AIMessage(
            content=turn.content,
            tool_calls=[
                {"id": call.id, "name": call.name, "args": call.args, "type": "tool_call"}
                for call in turn.tool_calls
            ],
            usage_metadata={
                "input_tokens": 0,
                "output_tokens": turn.tokens,
                "total_tokens": turn.tokens,
            },
        )
        return ChatResult(generations=[ChatGeneration(message=answer)])

    def _script_for(self, messages: list[BaseMessage]) -> tuple[Script, list[BaseMessage]]:
        """Return the script that answers, and the messages since it started."""
        if len(self.scripts) == 1:
            return self.scripts[0], messages
        for index in range(len(messages) - 1, -1, -1):
            if isinstance(messages[index], HumanMessage):
                for script in self.scripts:
                    if script.said in messages[index].text:
                        return script, messages[index:]
        raise RuntimeError("No script is for this conversation.")

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        """Stream the turn word by word, as a provider does, then its tool calls."""
        answer = self._generate(messages).generations[0].message
        assert isinstance(answer, AIMessage)  # noqa: S101 - narrows the type for mypy
        for word in re.findall(r"\S+\s*|\s+", answer.text):
            yield ChatGenerationChunk(message=AIMessageChunk(content=word))
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                tool_call_chunks=[
                    {
                        "id": call["id"],
                        "name": call["name"],
                        "args": json.dumps(call["args"]),
                        "index": index,
                        "type": "tool_call_chunk",
                    }
                    for index, call in enumerate(answer.tool_calls)
                ],
                usage_metadata=answer.usage_metadata,
                chunk_position="last",
            )
        )


def _scripted_model(path: Path) -> ScriptedChatModel:
    paths = sorted(path.glob("*.json")) if path.is_dir() else [path]
    try:
        scripts = [Script.model_validate_json(each.read_text()) for each in paths]
    except (OSError, ValidationError) as e:
        raise ConfigurationError(f"The model script {str(path)!r} can't be read: {e}") from e
    if not scripts:
        raise ConfigurationError(f"The folder {str(path)!r} holds no model scripts.")
    return ScriptedChatModel(scripts=sorted(scripts, key=lambda script: not script.said))
