"""Pausing for approval, deciding and resuming, with a scripted model (F12.1)."""

import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest

from crud.locks import lock_rows
from crud.operations import ApprovalError, args_digest, claim_operation
from crud.rows import SourceSection, insert_rows
from graph.model import ScriptedToolCall
from runtime import Runtime, unit_of_work
from tasks.approvals import expire_approvals
from tasks.runs import execute_run, resume_run
from tests.agent_helpers import (
    USD_14,
    USD_15,
    approval_of,
    call,
    decide,
    dispatched_run,
    events,
    operations_of,
    play,
    playing,
    run_row,
    stored,
    turn,
    with_tables,
)
from tests.conftest import Connection
from tests.doubles import RecordingSender
from tests.factories import insert_run, insert_task, insert_user, update_settings
from tests.structure_helpers import CURRENCIES_TABLE, EXCHANGE_RATES_TABLE, apply

DONE = turn(says="Done.")
RATE = "/properties/exchange_rates/items/properties/kes_per_unit"
RATES = "observation_date::text, kes_per_unit::text"
IS_14 = {"column": "observation_date", "op": "=", "value": "2026-12-14"}
WHY = {"reason": "The bulletin calls for it.", "source_section": 1}

RATE_AS_TEXT: dict[str, Any] = {
    "op": "replace",
    "path": RATE,
    "value": {"type": "string", "title": "KES per unit", "description": "As printed."},
}
RATE_AS_NUMBER = {
    "type": "number",
    "title": "KES per unit",
    "description": "Mean rate.",
    "x-sql-type": "NUMERIC(12,4)",
}
USD_16 = {"currency": "USD", "observation_date": "2026-12-16", "kes_per_unit": None}


def update_rate(value: float = 130.0, **args: Any) -> ScriptedToolCall:
    given: dict[str, Any] = {
        "table": "exchange_rates",
        "filters": [IS_14],
        "values": {"kes_per_unit": value},
        "is_revision": True,
        **WHY,
    }
    return call("update_rows", **(given | args))


GATED = {
    "create_table": call(
        "create_table",
        operation={
            **CURRENCIES_TABLE,
            "path": "/properties/banks",
            "value": {**CURRENCIES_TABLE["value"], "name": "banks", "title": "Banks"},
        },
        **WHY,
    ),
    "remove_table": call(
        "remove_table", operation={"op": "remove", "path": "/properties/exchange_rates"}, **WHY
    ),
    "change_column": call("change_column", operation=RATE_AS_TEXT, **WHY),
    "remove_column": call("remove_column", operation={"op": "remove", "path": RATE}, **WHY),
    "update_rows": update_rate(),
    "delete_rows": call("delete_rows", table="exchange_rates", filters=[IS_14], **WHY),
}


@pytest.fixture
def task(postgresql: Connection, runtime: Runtime) -> UUID:
    """A task with the example tables, holding two rates."""
    task_id = insert_task(postgresql, name="CBK rates")
    with_tables(runtime, postgresql, task_id)
    insert = call("insert_rows", table="exchange_rates", rows=[USD_14, USD_15], source_section=1)
    play(runtime, postgresql, task_id, turn(insert), DONE)
    return task_id


def _paused(
    runtime: Runtime, postgresql: Connection, task: UUID, *calls: ScriptedToolCall
) -> tuple[Runtime, UUID]:
    playing_runtime = playing(runtime, turn(*calls), DONE)
    run_id = dispatched_run(postgresql, task)
    execute_run(playing_runtime, run_id)
    assert run_row(postgresql, run_id)["status"] == "awaiting_approval"
    return playing_runtime, run_id


def _snapshot(postgresql: Connection) -> list[Any]:
    columns = postgresql.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'data' ORDER BY 1, 2"
    ).fetchall()
    return [columns, stored(postgresql, "exchange_rates", "*")]


# --- Pausing -------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(GATED))
def test_a_gated_tool_pauses_before_anything_is_written(
    postgresql: Connection, runtime: Runtime, task: UUID, name: str
) -> None:
    before = _snapshot(postgresql)

    _, run_id = _paused(runtime, postgresql, task, GATED[name])

    assert _snapshot(postgresql) == before
    [operation] = operations_of(postgresql, run_id)
    assert (operation["kind"], operation["status"]) == (name, "proposed")
    assert operation["args"] == GATED[name].args
    preview = operation["preview"]
    assert preview["reason"] == "The bulletin calls for it."
    assert preview["section"] == {"index": 1, "title": "rates", "pages": []}


@pytest.mark.parametrize("name", sorted(GATED))
def test_an_approved_operation_is_applied_on_resume(
    postgresql: Connection, runtime: Runtime, task: UUID, name: str
) -> None:
    before = _snapshot(postgresql)
    played, run_id = _paused(runtime, postgresql, task, GATED[name])
    decide(postgresql, run_id, ("approved", None))

    assert resume_run(played, run_id) is True

    assert run_row(postgresql, run_id)["status"] == "completed"
    [operation] = operations_of(postgresql, run_id)
    assert operation["status"] == "applied"
    after = postgresql.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'data' ORDER BY 1, 2"
    ).fetchall()
    if name in ("update_rows", "delete_rows"):
        assert stored(postgresql, "exchange_rates", "*") != before[1]
    else:
        assert after != before[0]


def test_a_pause_opens_an_approval_that_expires_after_the_live_timeout(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender, task: UUID
) -> None:
    insert_user(postgresql, "ada@example.com", "admin")
    update_settings(postgresql, approval_timeout_minutes=90)

    _, run_id = _paused(runtime, postgresql, task, GATED["create_table"])

    approval = approval_of(postgresql, run_id)
    [operation] = operations_of(postgresql, run_id)
    assert approval["status"] == "pending"
    assert approval["seconds"] == 90 * 60
    assert approval["interrupt"]["action_requests"][0]["name"] == "create_table"
    assert operation["approval_id"] == approval["id"]
    [(_, payload)] = events(postgresql, run_id, "approval")
    assert payload["approval_id"] == str(approval["id"])
    assert payload["status"] == "pending"
    assert payload["operations"] == [
        {"id": str(operation["id"]), "kind": "create_table", "status": "proposed"}
    ]
    assert events(postgresql, run_id)[-1] == ("status", {"status": "awaiting_approval"})
    notified = postgresql.execute(
        "SELECT kind::text, title, body, approval_id FROM management.notifications "
        "WHERE run_id = %s",
        [run_id],
    ).fetchall()
    [(kind, title, body, approval_id)] = notified
    assert (kind, approval_id) == ("approval_needed", approval["id"])
    assert "CBK rates #" in title
    assert "Create a table: Banks" in body
    assert any(name == "notify.email" for name, _ in sender.sent)


def test_the_admin_sees_what_each_change_would_do(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    calls = [GATED[name] for name in sorted(GATED)]

    _, run_id = _paused(runtime, postgresql, task, *calls)

    previews = {o["kind"]: o["preview"] for o in operations_of(postgresql, run_id)}
    assert previews["create_table"]["after"]["title"] == "Banks"
    assert previews["create_table"]["columns"] == ["code"]
    assert 'CREATE TABLE "data"."banks"' in previews["create_table"]["ddl"]
    assert previews["remove_table"]["row_count"] == 2
    assert previews["remove_table"]["table_title"] == "Exchange rates"
    change = previews["change_column"]
    assert (change["before"]["type"], change["after"]["type"]) == ("number", "string")
    assert (change["rewrites_table"], change["row_count"]) == (True, 2)
    assert change["unconvertible"] == 0
    assert "TYPE TEXT" in change["ddl"]
    assert previews["remove_column"]["archived_values"] == 2
    update = previews["update_rows"]
    assert (update["count"], update["revision"]) == (1, True)
    assert update["sample"][0]["before"] == {"kes_per_unit": "129.3300"}
    assert update["sample"][0]["key"] == {"currency": "USD", "observation_date": "2026-12-14"}
    assert previews["delete_rows"]["count"] == 1
    assert "target_rows" not in update


def test_a_type_change_counts_the_values_that_would_not_convert(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    code_as_number = {
        "op": "add",
        "path": "/properties/currencies/items/properties/note",
        "value": {"type": "string", "title": "Note", "description": "Free text."},
    }
    rows = [{"code": "EUR", "note": "12"}, {"code": "GBP", "note": "n/a"}]
    play(
        runtime,
        postgresql,
        task,
        turn(call("add_column", operation=code_as_number, source_section=1)),
        turn(call("insert_rows", table="currencies", rows=rows, source_section=1)),
        DONE,
    )
    as_number = {
        "op": "replace",
        "path": "/properties/currencies/items/properties/note",
        "value": {"type": "number", "title": "Note", "description": "A number."},
    }

    played, run_id = _paused(
        runtime, postgresql, task, call("change_column", operation=as_number, **WHY)
    )

    [operation] = operations_of(postgresql, run_id)
    assert operation["preview"]["unconvertible"] == 1

    decide(postgresql, run_id, ("approved", None))
    resume_run(played, run_id)
    [operation] = operations_of(postgresql, run_id)
    assert operation["status"] == "failed"
    assert "refused the change" in operation["error"]
    assert run_row(postgresql, run_id)["status"] == "completed"


@pytest.mark.parametrize(
    ("value", "altered"),
    [
        ({"type": "integer"}, 2),
        ({"type": "number", "x-sql-type": "NUMERIC(12,1)"}, 2),
        ({"type": "number", "x-sql-type": "NUMERIC(14,6)"}, 0),
        ({"type": "string"}, 0),
    ],
)
def test_a_type_change_counts_the_values_it_would_round(
    postgresql: Connection, runtime: Runtime, task: UUID, value: dict[str, Any], altered: int
) -> None:
    replace_rate = {
        "op": "replace",
        "path": RATE,
        "value": value | {"title": "KES per unit", "description": "Mean rate."},
    }

    run_id = play(
        runtime,
        postgresql,
        task,
        turn(call("change_column", operation=replace_rate, **WHY)),
        DONE,
    )

    assert operations_of(postgresql, run_id)[-1]["preview"]["altered"] == altered


def test_a_type_change_counts_the_text_it_would_round(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    path = "/properties/currencies/items/properties/note"
    note = {"type": "string", "title": "Note", "description": "Free text."}
    as_number = note | {"type": "number", "x-sql-type": "NUMERIC(6,1)"}
    rows = [{"code": "EUR", "note": "1.25"}, {"code": "GBP", "note": "1.50"}]
    turns = [
        call("add_column", operation={"op": "add", "path": path, "value": note}, source_section=1),
        call("insert_rows", table="currencies", rows=rows, source_section=1),
        call("change_column", operation={"op": "replace", "path": path, "value": as_number}, **WHY),
    ]

    run_id = play(runtime, postgresql, task, *(turn(c) for c in turns), DONE)

    preview = operations_of(postgresql, run_id)[-1]["preview"]
    assert (preview["unconvertible"], preview["altered"]) == (0, 1)


def _add_row(runtime: Runtime, run: UUID) -> None:
    with unit_of_work(runtime) as work:
        insert_rows(
            work, run, "exchange_rates", [USD_16], section=1, sections=[SourceSection(1, "", [])]
        )


def _make_the_table_again(runtime: Runtime, run: UUID) -> None:
    remove = {"op": "remove", "path": "/properties/exchange_rates"}
    apply(runtime, run, "remove_table", remove)
    apply(runtime, run, "create_table", EXCHANGE_RATES_TABLE)


@pytest.mark.parametrize("meanwhile", [_add_row, _make_the_table_again])
def test_a_table_that_changed_since_its_removal_was_approved_stays(
    postgresql: Connection,
    runtime: Runtime,
    task: UUID,
    meanwhile: Callable[[Runtime, UUID], None],
) -> None:
    """The admin agreed to lose what the preview showed, not what came after it."""
    remove = {"op": "remove", "path": "/properties/exchange_rates"}
    played = playing(runtime, turn(call("remove_table", operation=remove, **WHY)), DONE)
    run_id = dispatched_run(postgresql, task)
    execute_run(played, run_id)
    other = insert_run(postgresql, insert_task(postgresql, name="Another"), status="completed")

    meanwhile(runtime, other)
    decide(postgresql, run_id, ("approved", None))
    resume_run(played, run_id)

    [operation] = operations_of(postgresql, run_id)
    assert operation["status"] == "failed"
    assert "changed since" in operation["error"]
    assert run_row(postgresql, run_id)["status"] == "completed"
    assert stored(postgresql, "exchange_rates", RATES) is not None


@pytest.mark.parametrize(
    ("bad", "says"),
    [
        (call("create_table", operation=CURRENCIES_TABLE, **WHY), "already"),
        (call("create_table", operation={"op": "add"}, **WHY), "path"),
        (update_rate(filters=[]), "at least one filter"),
        (update_rate(filters=[{**IS_14, "value": "2020-01-01"}]), "No rows match"),
        (update_rate(source_section=7), "no section 7"),
        (update_rate(reason=""), "reason"),
        (
            call(
                "remove_table", operation={"op": "remove", "path": "/properties/currencies"}, **WHY
            ),
            "refers to it",
        ),
        (
            call(
                "change_column",
                operation={**RATE_AS_TEXT, "value": {**RATE_AS_TEXT["value"], "type": "boolean"}},
                **WHY,
            ),
            "can't become BOOLEAN",
        ),
        (
            call(
                "change_column",
                operation={**RATE_AS_TEXT, "value": {**RATE_AS_NUMBER, "x-nullable": False}},
                **WHY,
            ),
            "1 rows have no value",
        ),
    ],
)
def test_a_change_that_could_never_be_applied_is_refused_without_asking_anyone(
    postgresql: Connection, runtime: Runtime, task: UUID, bad: ScriptedToolCall, says: str
) -> None:
    missing = call("insert_row", table="exchange_rates", row=USD_16, source_section=1)
    play(runtime, postgresql, task, turn(missing), DONE)

    run_id = play(runtime, postgresql, task, turn(bad), DONE)

    assert run_row(postgresql, run_id)["status"] == "completed"
    assert operations_of(postgresql, run_id) == []
    [(_, result)] = events(postgresql, run_id, "tool_result")
    assert result["status"] == "error"
    assert says in result["output"]


# --- Deciding ------------------------------------------------------------------------------


def test_feedback_reaches_the_model_word_for_word_and_the_run_carries_on(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    played, run_id = _paused(runtime, postgresql, task, update_rate())
    decide(postgresql, run_id, ("rejected", "Use the buying rate — not the mean."))

    resume_run(played, run_id)

    [(_, result)] = events(postgresql, run_id, "tool_result")
    assert "Use the buying rate — not the mean." in result["output"]
    assert stored(postgresql, "exchange_rates", RATES)[0] == ("2026-12-14", "129.3300")
    row = run_row(postgresql, run_id)
    assert row["status"] == "completed"
    assert row["summary"]["revisions"]["rejected"] == 1
    [declined] = row["summary"]["declined"]
    assert (declined["kind"], declined["status"]) == ("update_rows", "rejected")
    assert declined["table"] == "Exchange rates"


def test_only_the_approved_operation_of_an_approval_is_applied(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    is_15 = {**IS_14, "value": "2026-12-15"}
    played, run_id = _paused(
        runtime, postgresql, task, update_rate(130), update_rate(131, filters=[is_15])
    )
    decide(postgresql, run_id, ("rejected", None), ("approved", None))

    resume_run(played, run_id)

    assert stored(postgresql, "exchange_rates", RATES) == [
        ("2026-12-14", "129.3300"),
        ("2026-12-15", "131.0000"),
    ]
    assert run_row(postgresql, run_id)["summary"]["revisions"] == {
        "applied": 1,
        "rejected": 1,
        "timed_out": 0,
    }
    decided = events(postgresql, run_id, "approval")[-1][1]
    assert decided["status"] == "decided"
    assert [o["status"] for o in decided["operations"]] == ["rejected", "approved"]


def test_a_run_can_ask_again_after_an_approval(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    played = playing(runtime, turn(update_rate(130)), turn(update_rate(131)), DONE)
    run_id = dispatched_run(postgresql, task)
    execute_run(played, run_id)
    decide(postgresql, run_id, ("approved", None))
    resume_run(played, run_id)
    assert run_row(postgresql, run_id)["status"] == "awaiting_approval"
    decide(postgresql, run_id, ("approved", None))
    resume_run(played, run_id)

    assert run_row(postgresql, run_id)["status"] == "completed"
    assert stored(postgresql, "exchange_rates", RATES)[0] == ("2026-12-14", "131.0000")


def test_rows_that_changed_since_approval_are_left_alone(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    played, run_id = _paused(runtime, postgresql, task, update_rate())
    postgresql.execute(
        "UPDATE data.exchange_rates SET kes_per_unit = 1 WHERE observation_date = '2026-12-14'"
    )
    decide(postgresql, run_id, ("approved", None))

    resume_run(played, run_id)

    assert stored(postgresql, "exchange_rates", RATES)[0] == ("2026-12-14", "1.0000")
    [operation] = operations_of(postgresql, run_id)
    assert operation["status"] == "failed"
    assert "changed since approval" in operation["error"]


def test_a_duplicate_resume_does_nothing(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    played, run_id = _paused(runtime, postgresql, task, update_rate())
    assert resume_run(played, run_id) is False  # nobody has decided yet
    decide(postgresql, run_id, ("approved", None))

    assert resume_run(played, run_id) is True
    assert resume_run(played, run_id) is False


# --- The guard -----------------------------------------------------------------------------


def test_the_guard_refuses_changed_arguments_and_a_second_claim(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    proposed = update_rate()
    _, run_id = _paused(runtime, postgresql, task, proposed)
    changed = {**proposed.args, "values": {"kes_per_unit": 999}}

    def claim(args: dict[str, Any]) -> None:
        with unit_of_work(runtime) as work:
            lock_rows(work)
            claim_operation(work, run_id, proposed.id, args)

    with pytest.raises(ApprovalError):  # not decided yet
        claim(proposed.args)
    decide(postgresql, run_id, ("approved", None))
    with pytest.raises(ApprovalError):
        claim(changed)
    claim(dict(reversed(proposed.args.items())))
    with pytest.raises(ApprovalError):
        claim(proposed.args)


def test_the_digest_ignores_key_order_only() -> None:
    assert args_digest({"a": 1, "b": {"c": 2, "d": 3}}) == args_digest(
        {"b": {"d": 3, "c": 2}, "a": 1}
    )
    assert args_digest({"a": [1, 2]}) != args_digest({"a": [2, 1]})


# --- Timing out ----------------------------------------------------------------------------


def _let_expire(postgresql: Connection, run_id: UUID) -> None:
    postgresql.execute(
        "UPDATE management.approvals SET expires_at = now() - interval '1 second' "
        "WHERE run_id = %s",
        [run_id],
    )
    postgresql.commit()


def test_an_expired_approval_times_out_only_what_nobody_decided(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender, task: UUID
) -> None:
    insert_user(postgresql, "ada@example.com", "admin")
    is_15 = {**IS_14, "value": "2026-12-15"}
    played, run_id = _paused(
        runtime, postgresql, task, update_rate(130), update_rate(131, filters=[is_15])
    )
    first = operations_of(postgresql, run_id)[0]
    postgresql.execute(
        "UPDATE management.operations SET status = 'approved' WHERE id = %s", [first["id"]]
    )
    _let_expire(postgresql, run_id)

    assert expire_approvals(played) == 1
    assert expire_approvals(played) == 0

    assert approval_of(postgresql, run_id)["status"] == "timed_out"
    assert [o["status"] for o in operations_of(postgresql, run_id)] == ["approved", "timed_out"]
    assert sender.sent.count(("runs.resume", (str(run_id),))) == 1
    kinds = postgresql.execute(
        "SELECT kind::text, email_wanted FROM management.notifications "
        "WHERE run_id = %s ORDER BY id",
        [run_id],
    ).fetchall()
    assert kinds == [("approval_needed", True), ("approval_timed_out", True)]

    resume_run(played, run_id)

    results = [payload for _, payload in events(postgresql, run_id, "tool_result")]
    assert "in time" in next(r["output"] for r in results if r["status"] == "error")
    assert run_row(postgresql, run_id)["summary"]["revisions"] == {
        "applied": 1,
        "rejected": 0,
        "timed_out": 1,
    }


def test_an_approval_still_in_time_is_left_open(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    _, run_id = _paused(runtime, postgresql, task, update_rate())

    assert expire_approvals(runtime) == 0
    assert approval_of(postgresql, run_id)["status"] == "pending"


def test_a_pause_saved_just_before_a_crash_still_opens_its_approval(
    postgresql: Connection, runtime: Runtime, task: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    import graph.agent

    def _crash(*_: object, **__: object) -> None:
        raise RuntimeError("the worker died")

    played = playing(runtime, turn(update_rate()), DONE)
    run_id = dispatched_run(postgresql, task)
    with monkeypatch.context() as patch:
        patch.setattr(graph.agent, "open_approval", _crash)
        patch.setattr("tasks.runs.finish_run", lambda *_, **__: False)
        with pytest.raises(RuntimeError):
            execute_run(played, run_id)
    from graph.agent import run_agent
    from sources.load import load_source

    paused = run_agent(played, run_id, load_source(played, run_id))

    assert paused is False
    assert approval_of(postgresql, run_id)["status"] == "pending"
    assert len(operations_of(postgresql, run_id)) == 1


def test_the_model_is_not_called_while_a_run_waits(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    played, run_id = _paused(runtime, postgresql, task, update_rate())
    decide(postgresql, run_id, ("approved", None))
    silent = replace(played, model=playing(runtime).model)

    with pytest.raises(RuntimeError, match="no turns left"):
        resume_run(silent, run_id)

    # The approved change came first, then the model was asked again, and failed.
    [operation] = operations_of(postgresql, run_id)
    assert operation["status"] == "applied"
    assert run_row(postgresql, run_id)["status"] == "failed"
    result = json.loads(events(postgresql, run_id, "tool_result")[0][1]["output"])
    assert result["updated"] == 1
