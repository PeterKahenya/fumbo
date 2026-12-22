"""The extraction agent: building it, and running it for one run (architecture §5.4)."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, TodoListMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy import select

from crud.rows import SourceSection
from crud.schema_description import find_drift, load_schema, schema_view
from graph.checkpoints import open_checkpointer
from graph.context import RunContext, RunFailedError
from graph.middleware import ModelCalls, RunLimits, ToolErrors
from graph.streaming import log_stream
from runtime import Runtime, unit_of_work
from sources.load import LoadedSource
from sources.wrap import SourceWrapper
from tools.read import describe_table, query_data, search_rows
from tools.schema import add_column, change_table
from tools.source import read_source
from tools.write import insert_row, insert_rows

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
    change_table,
    add_column,
    insert_row,
    insert_rows,
]


def build_agent(
    model: BaseChatModel, checkpointer: BaseCheckpointSaver[Any]
) -> CompiledStateGraph[Any, RunContext, Any, Any]:
    """Build the agent with its tools and middleware, saving progress in `checkpointer`."""
    middleware: list[AgentMiddleware[Any, RunContext, Any]] = [
        RunLimits(),
        ModelCalls(),
        ToolErrors(),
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


def run_agent(runtime: Runtime, run_id: UUID, source: LoadedSource) -> None:
    """Run the agent until it has finished with the source.

    Progress is saved after every step under the run's id. If there is some already,
    the agent carries on from it.

    Args:
        runtime: The worker's runtime.
        run_id: The run.
        source: The run's source.

    Raises:
        RunFailedError: If the run reaches a limit, the model can't be used, or the
            stored tables no longer match their description at the end.
    """
    context = RunContext(
        runtime=runtime,
        run_id=run_id,
        source=SourceWrapper(source.sections, _tag_suffix(run_id)),
        sections=[SourceSection(s.index, s.title, s.pages) for s in source.sections],
    )
    config: RunnableConfig = {
        "configurable": {"thread_id": str(run_id)},
        "recursion_limit": RECURSION_LIMIT,
    }
    with open_checkpointer(str(runtime.settings.agent_database_url)) as checkpointer:
        agent = build_agent(runtime.model, checkpointer)
        started = bool(agent.get_state(config).values)
        first = None if started else {"messages": [HumanMessage(_first_message(context, source))]}
        log_stream(
            runtime,
            run_id,
            agent.stream(
                first,
                config,
                context=context,
                stream_mode=["updates", "messages"],
                durability="sync",  # a step is saved before the next starts, so none is lost
            ),
        )
    _check_drift(runtime)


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
        drift = find_drift(work.connection, work.tables)
    if drift:
        raise RunFailedError(
            f"The stored tables no longer match their description. {' '.join(drift)}"
        )
