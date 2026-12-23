"""Stand-ins for what the service doesn't own."""

import time
from typing import Any
from uuid import uuid4

from kombu.exceptions import OperationalError
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult
from openai import OpenAIError
from pydantic import Field

from assistant.model import Script, ScriptedChatModel, ScriptedToolCall, ScriptedTurn


class RecordingSender:
    """Records the Celery tasks the service would send."""

    def __init__(self) -> None:
        """Start with nothing sent."""
        self.sent: list[tuple[str, tuple[str, ...]]] = []

    def send(self, name: str, *args: str) -> None:
        """Record a task by its name and arguments."""
        self.sent.append((name, args))


class BrokenSender:
    """A broker that can't be reached."""

    def send(self, name: str, *args: str) -> None:
        """Fail as Celery does when Redis is down."""
        raise OperationalError("The broker can't be reached.")


class ListeningModel(ScriptedChatModel):
    """A scripted model that remembers what it was told, and can fail as a provider does."""

    scripts: list[Script] = Field(default_factory=lambda: [Script(turns=[])])
    heard: list[list[BaseMessage]] = Field(default_factory=list)
    is_down: bool = False
    delay_seconds: float = 0

    def says(self, *turns: ScriptedTurn) -> None:
        """Script what it answers next."""
        self.scripts = [Script(turns=list(turns))]

    def everything_heard(self) -> str:
        """Return the text of every message it was sent."""
        return "\n".join(str(message.content) for told in self.heard for message in told)

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.heard.append(messages)
        time.sleep(self.delay_seconds)
        if self.is_down or not self.scripts[0].turns:
            raise OpenAIError("The provider can't be reached.")
        return super()._generate(messages, *args, **kwargs)


def turn(content: str = "", *calls: tuple[str, dict[str, Any]], tokens: int = 0) -> ScriptedTurn:
    """Script one answer: what the model says, and the tools it calls."""
    return ScriptedTurn(
        content=content,
        tokens=tokens,
        tool_calls=[
            ScriptedToolCall(id=f"call_{uuid4().hex}", name=name, args=args) for name, args in calls
        ],
    )
