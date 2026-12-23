"""Turn the agent's stream into the run's log and live tokens (architecture §5.9)."""

import json
from collections.abc import Iterable, Iterator
from typing import Any
from uuid import UUID

from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolMessage

from crud.events import EventType, append_event, run_channel
from runtime import Runtime, unit_of_work

MODEL_NODE = "model"
PLAN_TOOL = "write_todos"
MAX_LOGGED_OUTPUT_CHARS = 20_000  # the log says what a tool answered, not a whole document

type _Event = tuple[EventType, dict[str, Any]]


def log_stream(runtime: Runtime, run_id: UUID, stream: Iterable[Any]) -> None:
    """Drain an agent's stream, storing its events and publishing its tokens.

    Tokens are only published. Each whole message, tool call, tool result and plan is
    stored once, when the step that made it is complete.

    Args:
        runtime: The worker's runtime.
        run_id: The run being streamed.
        stream: `(mode, data)` pairs from `stream_mode=["updates", "messages"]`.
    """
    for mode, data in stream:
        if mode == "messages":
            _publish_token(runtime, run_id, data)
            continue
        found = [event for node, update in data.items() for event in _events(node, update)]
        if found:
            with unit_of_work(runtime) as work:
                for type, payload in found:
                    append_event(work, run_id, type, payload)


def _publish_token(
    runtime: Runtime, run_id: UUID, data: tuple[BaseMessage, dict[str, Any]]
) -> None:
    message, metadata = data
    if isinstance(message, AIMessageChunk) and metadata.get("langgraph_node") == MODEL_NODE:
        text = str(message.text)
        if text:
            token = json.dumps({"run_id": str(run_id), "type": "token", "text": text})
            runtime.publisher.publish(run_channel(run_id), token)


def _events(node: str, update: Any) -> Iterator[_Event]:
    # A step in which several tools ran gives a list of updates, one per tool.
    for part in update if isinstance(update, list) else [update]:
        if not isinstance(part, dict):
            continue
        if node == "tools" and "todos" in part:
            yield "plan", {"steps": part["todos"]}
        for message in part.get("messages", []):
            # Middleware hands the model's message back too; only the model's own counts.
            if isinstance(message, AIMessage) and node == MODEL_NODE:
                yield from _answer_events(message)
            elif isinstance(message, ToolMessage) and not _is_plan(message):
                yield "tool_result", _result_payload(message)


def _answer_events(message: AIMessage) -> Iterator[_Event]:
    text = str(message.text)
    if text.strip():
        yield "message", {"text": text}
    for call in message.tool_calls:
        if call["name"] != PLAN_TOOL:
            yield (
                "tool_call",
                {"tool": call["name"], "tool_call_id": call["id"], "args": call["args"]},
            )


def _is_plan(message: ToolMessage) -> bool:
    return message.name == PLAN_TOOL or (
        message.name is None and str(message.text).startswith("Updated todo list")
    )


def _result_payload(message: ToolMessage) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "tool": message.name,
        "tool_call_id": message.tool_call_id,
        "status": message.status,
    }
    if isinstance(message.artifact, dict):  # what the tool wants logged instead of its answer
        return payload | message.artifact
    output = str(message.text)
    if len(output) > MAX_LOGGED_OUTPUT_CHARS:
        return payload | {"output": output[:MAX_LOGGED_OUTPUT_CHARS], "truncated": True}
    return payload | {"output": output}
