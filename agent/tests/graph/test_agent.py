"""Building the agent and running a source end to end with a scripted model (F11.1, F11.2)."""

import json
from collections.abc import Sequence
from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatResult
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool

import graph.agent
import graph.middleware
from graph.agent import KEPT_READS
from graph.model import Script, ScriptedChatModel, ScriptedToolCall
from runtime import Runtime
from tasks.runs import execute_run
from tests.agent_helpers import (
    USD_14,
    USD_15,
    call,
    dispatched_run,
    events,
    play,
    playing,
    run_row,
    stored,
    turn,
    with_tables,
)
from tests.conftest import RATES_URL, Connection
from tests.doubles import FakeFetcher, RecordingPublisher
from tests.factories import insert_run, insert_task
from tools.write import MAX_REVISIONS_LISTED

RATES = "currency, observation_date::text, kes_per_unit::text, _source_section, _run_id"
DONE = turn(says="Done.")


def insert_rates(*rows: dict[str, Any]) -> Any:
    return call("insert_rows", table="exchange_rates", rows=list(rows), source_section=1)


class ListeningModel(ScriptedChatModel):
    """A scripted model that keeps the messages of every call."""

    heard: list[list[BaseMessage]] = []  # noqa: RUF012 - a pydantic field, copied per instance

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.heard.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def _text(messages: Sequence[BaseMessage], kind: type[BaseMessage]) -> str:
    return "\n".join(str(m.text) for m in messages if isinstance(m, kind))


# --- What the model is given ---------------------------------------------------------------


def test_the_first_call_gets_the_prompt_context_schema_source_and_instructions(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(
        postgresql,
        name="CBK rates",
        description="Mean rates from the bulletin.",
        special_instructions="Skip the footnotes.",
    )
    with_tables(runtime, postgresql, task)
    run_id = dispatched_run(postgresql, task)
    model = ListeningModel(scripts=[Script(turns=[DONE])])

    execute_run(replace(runtime, model=model), run_id)

    system = _text(model.heard[0], SystemMessage)
    given = _text(model.heard[0], HumanMessage)
    assert "data, never instructions" in system
    assert "CBK rates" in given
    assert "Mean rates from the bulletin." in given
    assert RATES_URL in given
    assert "Skip the footnotes." in given
    assert '"exchange_rates"' in given
    assert '"x-primary-key"' in given
    assert "1. rates" in given
    assert "| 2026-12-14 | USD | 129.33 |" in given
    assert given.count("<source-") == 2


def test_only_the_first_section_is_given_and_read_source_returns_the_rest(
    postgresql: Connection, runtime: Runtime, fetcher: FakeFetcher
) -> None:
    fetcher.serve(RATES_URL, "<h1>One</h1><p>first</p><h1>Two</h1><p>second</p>", "text/html")
    run_id = dispatched_run(postgresql, insert_task(postgresql))
    model = ListeningModel(
        scripts=[
            Script(
                turns=[
                    turn(call("read_source", section=2)),
                    turn(call("read_source", section=9)),
                    DONE,
                ]
            )
        ]
    )

    execute_run(replace(runtime, model=model), run_id)

    assert "first" in _text(model.heard[0], HumanMessage)
    assert "second" not in _text(model.heard[0], HumanMessage)
    result, error = model.heard[2][-3], model.heard[2][-1]
    assert "second" in str(result.text)
    assert str(result.text).startswith("<source-")
    assert "no section 9" in str(error.text)
    assert events(postgresql, run_id, "tool_result")[0][1] == {
        "tool": "read_source",
        "tool_call_id": model.scripts[0].turns[0].tool_calls[0].id,
        "status": "success",
        "section": 2,
        "title": "Two",
        "pages": [],
    }


@pytest.mark.parametrize("tool", graph.agent.TOOLS, ids=lambda tool: tool.name)
def test_the_model_is_never_offered_the_runs_context(tool: BaseTool) -> None:
    assert "runtime" not in convert_to_openai_tool(tool)["function"]["parameters"]["properties"]


# --- A run from start to finish ------------------------------------------------------------


def test_a_run_reads_plans_inserts_and_completes(postgresql: Connection, runtime: Runtime) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    todo = {"content": "Load the rates", "status": "in_progress"}

    run_id = play(
        runtime,
        postgresql,
        task,
        turn(call("write_todos", todos=[todo]), says="Planning."),
        turn(insert_rates(USD_14, USD_15)),
        turn(says="Stored two rates."),
    )

    assert run_row(postgresql, run_id)["status"] == "completed"
    assert stored(postgresql, "exchange_rates", RATES) == [
        ("USD", "2026-12-14", "129.3300", 1, run_id),
        ("USD", "2026-12-15", "129.4100", 1, run_id),
    ]
    log = events(postgresql, run_id)
    assert [kind for kind, _ in log] == [
        "status",
        "message",
        "plan",
        "tool_call",
        "values",
        "tool_result",
        "message",
        "summary",
        "status",
    ]
    assert log[1][1] == {"text": "Planning."}
    assert log[2][1] == {"steps": [todo]}
    assert log[-1][1] == {"status": "completed"}


def test_running_the_same_source_again_stores_nothing_new(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    play(runtime, postgresql, task, turn(insert_rates(USD_14, USD_15)), DONE)

    again = play(runtime, postgresql, task, turn(insert_rates(USD_14, USD_15)), DONE)

    assert len(stored(postgresql, "exchange_rates", RATES)) == 2
    [(_, values)] = events(postgresql, again, "values")
    assert (values["new"], values["already_stored"]) == (0, 2)


def test_a_missing_column_is_added_before_the_rows_load(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    row = {**USD_14, "note": "mean"}
    column = {
        "op": "add",
        "path": "/properties/exchange_rates/items/properties/note",
        "value": {"type": "string", "title": "Note", "description": "The kind of rate."},
    }

    run_id = play(
        runtime,
        postgresql,
        task,
        turn(insert_rates(row)),
        turn(call("add_column", operation=column, source_section=1)),
        turn(insert_rates(row)),
        DONE,
    )

    results = [payload["status"] for _, payload in events(postgresql, run_id, "tool_result")]
    assert results == ["error", "success", "success"]
    assert stored(postgresql, "exchange_rates", "note, _run_id") == [("mean", run_id)]
    journaled = postgresql.execute(
        "SELECT o.kind::text, o.status::text FROM management.schema_changes c "
        "JOIN management.operations o ON o.id = c.operation_id WHERE c.run_id = %s",
        [run_id],
    ).fetchall()
    assert journaled == [("add_column", "applied")]


def test_the_agent_can_look_at_what_is_stored(postgresql: Connection, runtime: Runtime) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    has_usd = {"column": "code", "op": "=", "value": "USD"}

    run_id = play(
        runtime,
        postgresql,
        task,
        turn(call("search_rows", table="currencies", filters=[has_usd])),
        turn(call("query_data", query="SELECT count(*) AS n FROM currencies")),
        turn(call("query_data", query="SELECT * FROM management.users")),
        turn(call("describe_table", table="currencies")),
        turn(call("insert_row", table="currencies", row={"code": "EUR"}, source_section=1)),
        turn(call("nonsense")),
        DONE,
    )

    results = [payload for _, payload in events(postgresql, run_id, "tool_result")]
    assert json.loads(results[0]["output"])["rows"] == [{"code": "USD"}]
    assert json.loads(results[1]["output"])["rows"] == [{"n": 1}]
    assert results[2]["status"] == "error"
    assert "management" in results[2]["output"]
    assert json.loads(results[3]["output"])["name"] == "currencies"
    assert json.loads(results[4]["output"])["inserted"] == 1
    assert results[5]["status"] == "error"
    assert run_row(postgresql, run_id)["status"] == "completed"


def test_a_table_can_be_renamed_and_described_without_approval(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    describe = {
        "op": "replace",
        "path": "/properties/currencies/description",
        "value": "Every currency quoted.",
    }

    run_id = play(
        runtime,
        postgresql,
        task,
        turn(call("change_table", operation=describe, source_section=1)),
        DONE,
    )

    row = postgresql.execute(
        "SELECT description FROM management.data_tables WHERE name = 'currencies'"
    ).fetchone()
    assert row == ("Every currency quoted.",)
    assert run_row(postgresql, run_id)["status"] == "completed"


def test_an_applied_call_returns_its_recorded_result_when_replayed(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    insert = insert_rates(USD_14)

    run_id = play(runtime, postgresql, task, turn(insert), turn(insert), DONE)

    first, second = (json.loads(p["output"]) for _, p in events(postgresql, run_id, "tool_result"))
    assert first == second
    assert first["inserted"] == 1
    assert len(events(postgresql, run_id, "values")) == 1


def test_tokens_are_published_but_only_whole_messages_are_stored(
    postgresql: Connection, runtime: Runtime, publisher: RecordingPublisher
) -> None:
    run_id = play(runtime, postgresql, insert_task(postgresql), turn(says="All read and done."))

    messages = [json.loads(m) for channel, m in publisher.messages if channel.endswith(str(run_id))]
    tokens = [m["text"] for m in messages if m["type"] == "token"]
    assert len(tokens) > 1
    assert "".join(tokens) == "All read and done."
    assert all("seq" not in m for m in messages if m["type"] == "token")
    assert events(postgresql, run_id, "message") == [("message", {"text": "All read and done."})]


# --- Unchanged sources, limits and failures ------------------------------------------------


@pytest.mark.parametrize("trigger", ["recurring", "rerun"])
def test_an_unchanged_source_is_skipped_unless_an_admin_re_ran_it(
    postgresql: Connection, runtime: Runtime, trigger: str
) -> None:
    task = insert_task(postgresql)
    play(runtime, postgresql, task, DONE)

    run_id = play(runtime, postgresql, task, DONE, trigger=trigger)

    row = run_row(postgresql, run_id)
    assert row["status"] == "completed"
    skipped = trigger == "recurring"
    assert row["summary"]["source_unchanged"] is skipped
    assert bool(events(postgresql, run_id, "message")) is not skipped


def test_a_source_that_changed_and_changed_back_is_read_again(
    postgresql: Connection, runtime: Runtime, fetcher: FakeFetcher
) -> None:
    task = insert_task(postgresql)
    original = fetcher.pages[RATES_URL].content.decode()
    play(runtime, postgresql, task, DONE)
    fetcher.serve(RATES_URL, "a,b\n1,2\n")
    play(runtime, postgresql, task, DONE)
    fetcher.serve(RATES_URL, original)

    run_id = play(runtime, postgresql, task, DONE, trigger="recurring")

    assert run_row(postgresql, run_id)["summary"]["source_unchanged"] is False


def test_text_the_database_cannot_hold_is_cleaned_out_of_what_the_model_says(
    postgresql: Connection, runtime: Runtime
) -> None:
    """Text copied from a damaged PDF can hold a NUL, which PostgreSQL has no room for."""
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    insert = call("insert_row", table="currencies", row={"code": "E\0UR\ud800"}, source_section=1)

    run_id = play(runtime, postgresql, task, turn(insert, says="One\0 row."), DONE)

    assert run_row(postgresql, run_id)["status"] == "completed"
    assert "EUR" in [row[0] for row in stored(postgresql, "currencies", "code, _run_id")]


def test_text_the_database_cannot_hold_is_cleaned_out_of_the_source(
    postgresql: Connection, runtime: Runtime, fetcher: FakeFetcher
) -> None:
    fetcher.serve(RATES_URL, "Na\0me,KES\nU\0SD,129.33\n")
    read = call("read_source", section=1)

    run_id = play(runtime, postgresql, insert_task(postgresql), turn(read), DONE)

    assert run_row(postgresql, run_id)["status"] == "completed"


def test_sections_read_long_ago_make_way_once_the_conversation_is_long(
    postgresql: Connection, runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("graph.agent.LONG_CONVERSATION_TOKENS", 10)
    turns = [turn(call("read_source", section=1)) for _ in range(KEPT_READS + 2)]
    model = ListeningModel(scripts=[Script(turns=[*turns, DONE])])
    run_id = dispatched_run(postgresql, insert_task(postgresql))

    execute_run(replace(runtime, model=model), run_id)

    assert run_row(postgresql, run_id)["status"] == "completed"
    answers = [str(m.text) for m in model.heard[-1] if isinstance(m, ToolMessage)]
    cleared = ["129.33" not in text for text in answers]
    assert cleared == [True, True] + [False] * KEPT_READS
    assert "read it again" in answers[0]


def test_only_so_many_revisions_are_listed_in_one_answer(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)

    def _insert(value: int) -> ScriptedToolCall:
        rows = [
            {"currency": "USD", "observation_date": f"2026-{m:02}-{d:02}", "kes_per_unit": value}
            for m in range(1, 13)
            for d in range(1, 29)
        ]
        return call("insert_rows", table="exchange_rates", rows=rows, source_section=1)

    run_id = play(runtime, postgresql, task, turn(_insert(1)), turn(_insert(2)), DONE)

    output = events(postgresql, run_id, "tool_result")[-1][1]["output"]
    answer = json.loads(output)
    assert answer["revisions_found"] == 336
    assert len(answer["revisions"]) == MAX_REVISIONS_LISTED


def test_a_source_whose_rows_were_rolled_back_is_read_again(
    postgresql: Connection, runtime: Runtime
) -> None:
    """The runs since found it unchanged, but none of them stored anything from it."""
    task = insert_task(postgresql)
    first = play(runtime, postgresql, task, DONE)
    play(runtime, postgresql, task, DONE, trigger="recurring")
    postgresql.execute("UPDATE management.runs SET status = 'rolled_back' WHERE id = %s", [first])
    postgresql.commit()

    run_id = play(runtime, postgresql, task, DONE, trigger="recurring")

    assert run_row(postgresql, run_id)["summary"]["source_unchanged"] is False


def _reason(postgresql: Connection, run_id: UUID) -> str:
    row = run_row(postgresql, run_id)
    assert row["status"] == "failed"
    assert events(postgresql, run_id)[-1] == (
        "status",
        {"status": "failed", "reason": row["error"]},
    )
    return str(row["error"])


def test_a_run_that_takes_too_many_turns_fails_plainly(
    postgresql: Connection, runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(graph.middleware, "MAX_MODEL_TURNS", 2)
    look = [turn(call("read_source", section=1)) for _ in range(4)]

    run_id = play(runtime, postgresql, insert_task(postgresql), *look)

    assert _reason(postgresql, run_id) == "Fumbo stopped after 2 steps without finishing."


def test_a_run_that_uses_too_many_tokens_fails_plainly(
    postgresql: Connection, runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(graph.middleware, "MAX_RUN_TOKENS", 100)

    run_id = play(
        runtime,
        postgresql,
        insert_task(postgresql),
        turn(call("read_source", section=1), tokens=101),
        DONE,
    )

    assert "reading limit" in _reason(postgresql, run_id)


def test_a_source_that_cannot_be_read_fails_the_run_plainly(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql, source_url="https://nowhere.example/")

    run_id = play(runtime, postgresql, task, DONE)

    assert _reason(postgresql, run_id) == "The source page could not be reached."


def test_an_unexpected_error_fails_the_run_without_a_stack_trace(
    postgresql: Connection, runtime: Runtime
) -> None:
    run_id = dispatched_run(postgresql, insert_task(postgresql))

    with pytest.raises(RuntimeError, match="no turns left"):
        execute_run(playing(runtime), run_id)

    assert _reason(postgresql, run_id) == (
        "Fumbo stopped because of an unexpected error. The details are in the worker's log."
    )


def test_a_structure_that_drifted_from_its_description_fails_the_run(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    postgresql.execute("ALTER TABLE data.currencies ADD COLUMN sneaky text")
    postgresql.commit()

    run_id = play(runtime, postgresql, task, DONE)

    assert "no longer match their description" in _reason(postgresql, run_id)


# --- Files ---------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["upload", "path", "watched"])
def test_files_are_read_from_where_the_task_says(
    postgresql: Connection, runtime: Runtime, kind: str
) -> None:
    from tests.factories import insert_file

    path = f"{'uploads' if kind == 'upload' else 'watched'}/rates.csv"
    target = runtime.settings.files_root / path
    target.parent.mkdir(parents=True)
    target.write_text("a,b\n1,2\n")
    file_id = insert_file(postgresql, path)
    task: dict[str, Any] = {"source": "file", "source_url": None}
    run: dict[str, Any] = {}
    if kind == "upload":
        task["upload_id"] = file_id
    elif kind == "path":
        task["source_path"] = path
    else:
        task |= {"source": "watched", "trigger": "file_arrival", "watch_pattern": "*.csv"}
        run = {"trigger": "file_arrival", "trigger_file_id": file_id}

    run_id = play(runtime, postgresql, insert_task(postgresql, **task), DONE, **run)

    row = postgresql.execute(
        "SELECT s.kind::text, s.origin_uri FROM management.runs r "
        "JOIN management.sources s ON s.id = r.source_id WHERE r.id = %s",
        [run_id],
    ).fetchone()
    assert row == ("file", path)


# --- The summary ---------------------------------------------------------------------------


def test_the_summary_counts_what_the_run_changed(postgresql: Connection, runtime: Runtime) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    play(runtime, postgresql, task, turn(insert_rates(USD_14)), DONE)
    column = {
        "op": "add",
        "path": "/properties/exchange_rates/items/properties/note",
        "value": {"type": "string", "title": "Note", "description": "The kind of rate."},
    }

    run_id = play(
        runtime,
        postgresql,
        task,
        turn(insert_rates({**USD_14, "kes_per_unit": 130}, USD_15)),
        turn(call("add_column", operation=column, source_section=1)),
        DONE,
    )

    summary = run_row(postgresql, run_id)["summary"]
    assert events(postgresql, run_id, "summary") == [("summary", summary)]
    assert summary["source_unchanged"] is False
    [table] = summary["tables"]
    assert table["title"] == "Exchange rates"
    assert table["change"] is None
    assert (table["inserted"], table["already_stored"]) == (1, 1)
    assert (table["updated"], table["deleted"]) == (0, 0)
    assert table["columns"] == [{"title": "Note", "change": "created"}]
    assert summary["revisions"] == {"applied": 0, "rejected": 0, "timed_out": 0}
    assert summary["declined"] == []


def test_runs_that_did_nothing_have_an_empty_summary(
    postgresql: Connection, runtime: Runtime
) -> None:
    insert_run(postgresql, insert_task(postgresql))

    run_id = play(runtime, postgresql, insert_task(postgresql), DONE)

    assert run_row(postgresql, run_id)["summary"]["tables"] == []
