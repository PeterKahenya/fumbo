"""The extraction agent: building it, and running it for one run (architecture §5.4)."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ClearToolUsesEdit,
    ContextEditingMiddleware,
    TodoListMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot
from sqlalchemy import select

from crud.approvals import open_approval, read_decisions
from crud.locks import lock_rows
from crud.rows import SourceSection
from crud.schema_description import find_drift, load_schema, schema_view
from graph.checkpoints import open_checkpointer
from graph.context import RunContext, RunFailedError, check_may_continue
from graph.middleware import (
    ModelCalls,
    Proposals,
    RunLimits,
    StopCheck,
    ToolErrors,
    approval_pause,
    gated_calls,
)
from graph.streaming import log_stream
from runtime import Runtime, unit_of_work
from sources.load import LoadedSource
from sources.wrap import SourceWrapper
from tools.read import describe_table, query_data, search_rows
from tools.schema import (
    add_column,
    change_column,
    change_table,
    create_table,
    remove_column,
    remove_table,
)
from tools.source import read_source
from tools.write import delete_rows, insert_row, insert_rows, update_rows

PROMPT = (Path(__file__).parent / "prompts" / "extraction.md").read_text()
SCHEMA_BUDGET_CHARS = 60_000  # past this, the model gets a list of tables to describe
TAG_SUFFIX_CHARS = 8

# LangGraph counts every node, several per turn. RunLimits is the real limit on turns.
RECURSION_LIMIT = 10_000

TOOLS = [
    read_source,
    describe_table,
    search_rows,
    query_data,
    create_table,
    change_table,
    remove_table,
    add_column,
    change_column,
    remove_column,
    insert_row,
    insert_rows,
    update_rows,
    delete_rows,
]


LONG_CONVERSATION_TOKENS = 100_000  # each turn sends all of it, so its cost grows
KEPT_READS = 6  # answers that always stay, as the model may still be working from them
READING_TOOLS = {"read_source", "search_rows", "query_data"}
CLEARED = "This was cleared to save space. Call the tool again if you need to read it again."


def build_agent(
    model: BaseChatModel, checkpointer: BaseCheckpointSaver[Any]
) -> CompiledStateGraph[Any, RunContext, Any, Any]:
    """Build the agent with its tools and middleware, saving progress in `checkpointer`."""
    middleware: list[AgentMiddleware[Any, RunContext, Any]] = [
        StopCheck(),
        RunLimits(),
        ContextEditingMiddleware(
            edits=[
                ClearToolUsesEdit(
                    trigger=LONG_CONVERSATION_TOKENS,
                    keep=KEPT_READS,
                    exclude_tools=[tool.name for tool in TOOLS if tool.name not in READING_TOOLS],
                    placeholder=CLEARED,
                )
            ]
        ),
        ModelCalls(),
        ToolErrors(),
        # After the model answers, these run from the last to the first: calls are
        # proposed, then the run pauses on them.
        approval_pause(),
        Proposals(),
        TodoListMiddleware(),
    ]
    return create_agent(
        model,
        TOOLS,
        system_prompt=PROMPT,
        middleware=middleware,
        context_schema=RunContext,
        checkpointer=checkpointer,
    )


def run_agent(runtime: Runtime, run_id: UUID, source: LoadedSource, *, attempt: int = 0) -> bool:
    """Run the agent until it has finished with the source, or needs an approval.

    Progress is saved after every step under the run's id. If there is some already,
    the agent carries on from it: with the admins' decisions if it was waiting for
    them, and from its last step if its worker was lost.

    Args:
        runtime: The worker's runtime.
        run_id: The run.
        source: The run's source.
        attempt: How many times the run had been recovered when this worker took it.

    Returns:
        Whether it finished. If not, its approval was opened and the run now waits.

    Raises:
        RunFailedError: If the run reaches a limit, the model can't be used, or the
            stored tables no longer match their description at the end.
        RunCancelledError: If an admin cancelled the run.
        RunTakenOverError: If the run is no longer this worker's.
        WorkerStoppingError: If the worker is shutting down.
    """
    context = RunContext(
        runtime=runtime,
        run_id=run_id,
        attempt=attempt,
        source=SourceWrapper(source.sections, _tag_suffix(run_id)),
        sections=[SourceSection(s.index, s.title, s.pages) for s in source.sections],
    )
    config: RunnableConfig = {
        "configurable": {"thread_id": str(run_id)},
        "recursion_limit": RECURSION_LIMIT,
    }
    with open_checkpointer(str(runtime.settings.agent_database_url)) as checkpointer:
        agent = build_agent(runtime.model, checkpointer)
        state = agent.get_state(config)
        decisions = _decisions(context, state)
        if not (state.interrupts and decisions is None):
            step: Any = None
            if not state.values:
                step = {"messages": [HumanMessage(_first_message(context, source))]}
            elif state.interrupts:
                step = Command(resume={"decisions": decisions})
            log_stream(
                runtime,
                run_id,
                agent.stream(
                    step,
                    config,
                    context=context,
                    stream_mode=["updates", "messages"],
                    durability="sync",  # a step is saved before the next starts
                ),
            )
            state = agent.get_state(config)
        if state.interrupts:
            # Opened only once the pause is saved, so a quick decision finds it.
            with unit_of_work(runtime) as work:
                check_may_continue(work, run_id, attempt, lock=True)
                open_approval(work, run_id, state.interrupts[0].value)
            return False
    _check_drift(runtime)
    return True


def _decisions(context: RunContext, state: StateSnapshot) -> list[dict[str, Any]] | None:
    """Return what was decided on the calls a run is paused on; None if nothing yet."""
    if not state.interrupts:
        return None
    waiting = [str(call["id"]) for call in gated_calls(state.values["messages"])]
    with unit_of_work(context.runtime) as work:
        return read_decisions(work, context.run_id, waiting)


def _tag_suffix(run_id: UUID) -> str:
    """Choose the source tag's suffix: random, as run ids are, but the same on a resume."""
    return hashlib.sha256(run_id.bytes).hexdigest()[:TAG_SUFFIX_CHARS]


def _first_message(context: RunContext, source: LoadedSource) -> str:
    with unit_of_work(context.runtime) as work:
        runs, tasks = work.tables.runs, work.tables.tasks
        task = work.connection.execute(
            select(
                tasks.c.name, tasks.c.description, tasks.c.special_instructions, tasks.c.timezone
            )
            .join(runs, runs.c.task_id == tasks.c.id)
            .where(runs.c.id == context.run_id)
        ).one()
        schema = schema_view(
            load_schema(work.connection, work.tables), budget_chars=SCHEMA_BUDGET_CHARS
        )
    today = datetime.now(UTC).astimezone(ZoneInfo(task.timezone)).date()
    parts = [
        "# This run",
        f"Task: {task.name}",
        f"Task description: {task.description or 'None given.'}",
        f"Source: {source.origin_uri}",
        f"Retrieved: {source.retrieved_at.isoformat()}, SHA-256 {source.sha256}",
        f"Today: {today.isoformat()}",
        "# What is stored now",
        json.dumps(schema, ensure_ascii=False),
        f"# The source\n\nIt is inside {context.source.tag} tags. Its sections:",
        context.source.outline(),
        "The first section:",
        context.source.section(source.sections[0].index),
    ]
    if task.special_instructions:
        parts += ["# Special instructions from an admin", task.special_instructions]
    return "\n\n".join(parts)


def _check_drift(runtime: Runtime) -> None:
    with unit_of_work(runtime) as work:
        lock_rows(work)  # else a table changed between the queries would look like drift
        drift = find_drift(work.connection, work.tables)
    if drift:
        raise RunFailedError(
            f"The stored tables no longer match their description. {' '.join(drift)}"
        )
