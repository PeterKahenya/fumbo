"""The language model behind the extraction agent (architecture §5.4, plan §2.4).

Models are named `provider:model`, so switching provider is a change of setting.
`fake:<path>` names a scripted model for tests: a JSON file of turns, each with the
message and tool calls the model should return, played back in order.
"""

from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import BaseModel, JsonValue, ValidationError

from config import ConfigurationError, Environment

FAKE_PROVIDER = "fake"
MODEL_TIMEOUT_SECONDS = 300  # a long section of a document can take minutes to answer
MODEL_MAX_RETRIES = 3  # rides out brief provider outages without stalling a run for long


def make_model(spec: str, environment: Environment) -> BaseChatModel:
    """Build the chat model named by `spec`.

    Args:
        spec: `provider:model`, such as `openai:gpt-5.6-luna`, or `fake:<path>` for
            a scripted model read from a JSON file.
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
    try:
        chat_model = init_chat_model(
            model,
            model_provider=provider,
            timeout=MODEL_TIMEOUT_SECONDS,
            max_retries=MODEL_MAX_RETRIES,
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


class Script(BaseModel):
    """A scripted model's whole conversation, as stored in its JSON file."""

    turns: list[ScriptedTurn]


class ScriptedChatModel(GenericFakeChatModel):
    """A fake chat model that plays back scripted turns and accepts bound tools.

    The tools are ignored: the script already says which tools the model calls.
    """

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
        try:
            return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
        except StopIteration as e:
            raise RuntimeError("The scripted model has no turns left.") from e


def _scripted_model(path: Path) -> ScriptedChatModel:
    try:
        script = Script.model_validate_json(path.read_text())
    except (OSError, ValidationError) as e:
        raise ConfigurationError(f"The model script {str(path)!r} can't be read: {e}") from e
    return ScriptedChatModel(messages=_messages(script))


def _messages(script: Script) -> Iterator[AIMessage]:
    for turn in script.turns:
        yield AIMessage(
            content=turn.content,
            tool_calls=[
                {"id": call.id, "name": call.name, "args": call.args, "type": "tool_call"}
                for call in turn.tool_calls
            ],
        )
