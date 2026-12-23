"""Deciding what runs may do (spec 9, architecture §5.7)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI

from tests.conftest import AddPerson, Connection, make_client, sign_in, wait_until_blocked
from tests.doubles import RecordingSender
from tests.factories import (
    insert_approval,
    insert_data_table,
    insert_operation,
    insert_row,
    insert_run,
    insert_task,
    value_of,
)

AN_ID = "0198c5a0-0000-7000-8000-000000000001"
SECTION = {"index": 3, "title": "Exchange rates", "pages": [2, 3]}
NEW_TABLE: dict[str, Any] = {
    "table": "exchange_rates",
    "table_id": None,
    "table_title": "Exchange rates",
    "change": "create_table",
    "ddl": "CREATE TABLE data.exchange_rates (...)",
    "reason": "The bulletin has rates, and there's no table for them.",
    "section": SECTION,
    "columns": ["currency_code", "kes_per_unit"],
    "after": {
        "name": "exchange_rates",
        "title": "Exchange rates",
        "description": "One row per currency and day.",
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "currency_code": {
                    "type": "string",
                    "title": "Currency",
                    "description": "ISO 4217 code.",
                    "x-nullable": False,
                    "x-primary-key": True,
                    "x-references": {"table": "currencies", "column": "code"},
                },
                "kes_per_unit": {
                    "type": "number",
                    "title": "KES per unit",
                    "description": "Mean rate.",
                    "x-nullable": True,
                    "x-sql-type": "NUMERIC(12,4)",
                },
            },
        },
    },
}


def waiting(postgresql: Connection, *operations: dict[str, Any], **approval: Any) -> UUID:
    """A run that waits for a decision on some operations; returns its approval."""
    run_id = insert_run(postgresql, insert_task(postgresql), status="awaiting_approval")
    approval_id = insert_approval(postgresql, run_id, **approval)
    for seq, operation in enumerate(operations or ({},), start=1):
        values = {"approval_id": approval_id, "preview": NEW_TABLE} | operation
        insert_operation(postgresql, run_id, seq, **values)
    return approval_id


def ids_of(postgresql: Connection) -> list[str]:
    rows = postgresql.execute("SELECT id FROM management.operations ORDER BY seq").fetchall()
    postgresql.commit()
    return [str(row[0]) for row in rows]


# --- Reading -------------------------------------------------------------------------------


async def test_approvals_that_wait_come_first_with_their_run_and_the_time_left(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    now = datetime.now(UTC)
    task_id = insert_task(postgresql, name="CBK weekly bulletin")
    run_id = insert_run(postgresql, task_id, status="awaiting_approval")
    later = insert_approval(postgresql, run_id, expires_at=now + timedelta(hours=1))
    insert_operation(postgresql, run_id, 1, approval_id=later, preview=NEW_TABLE)
    soon = waiting(postgresql, expires_at=now + timedelta(minutes=5))
    old = waiting(postgresql, status="timed_out", resolved_at=now - timedelta(days=2))
    recent = waiting(postgresql, status="decided", resolved_at=now - timedelta(days=1))
    waiting(postgresql, status="pending", expires_at=now - timedelta(minutes=1))

    listed = (await admin.get("/api/approvals")).json()["approvals"]

    assert [approval["id"] for approval in listed][1:] == [
        str(soon),
        str(later),
        str(recent),
        str(old),
    ]
    assert 3590 <= listed[2]["seconds_left"] <= 3600
    assert (listed[0]["seconds_left"], listed[3]["seconds_left"]) == (0, None)
    run = listed[2]["run"]
    assert (run["id"], run["number"], run["task"]["name"]) == (
        str(run_id),
        1,
        "CBK weekly bulletin",
    )


async def test_closed_approvals_are_paged(admin: httpx.AsyncClient, postgresql: Connection) -> None:
    closed = [str(waiting(postgresql, status="decided")) for _ in range(3)]
    pending = str(waiting(postgresql))

    first = (await admin.get("/api/approvals", params={"limit": 2})).json()
    second = (
        await admin.get("/api/approvals", params={"limit": 2, "before": first["next"]})
    ).json()

    assert [a["id"] for a in first["approvals"]] == [pending, closed[2], closed[1]]
    assert ([a["id"] for a in second["approvals"]], second["next"]) == ([closed[0]], None)


async def test_a_new_table_is_shown_by_its_readable_names(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    insert_data_table(postgresql, "currencies", "Currencies", {"code": "Code"})
    approval_id = waiting(postgresql)

    approval = (await admin.get(f"/api/approvals/{approval_id}")).json()

    [operation] = approval["operations"]
    assert (operation["kind"], operation["status"]) == ("create_table", "proposed")
    preview = operation["preview"]
    assert (preview["table_title"], preview["reason"], preview["section"]) == (
        "Exchange rates",
        NEW_TABLE["reason"],
        SECTION,
    )
    assert preview["description"] == "One row per currency and day."
    assert preview["columns"] == [
        {
            "title": "Currency",
            "description": "ISO 4217 code.",
            "type": "string",
            "format": None,
            "sql_type": None,
            "is_key": True,
            "is_required": True,
            "refers_to": "Currencies",
        },
        {
            "title": "KES per unit",
            "description": "Mean rate.",
            "type": "number",
            "format": None,
            "sql_type": "NUMERIC(12,4)",
            "is_key": False,
            "is_required": False,
            "refers_to": None,
        },
    ]
    shown = json.dumps(approval)
    assert not [name for name in ("exchange_rates", "kes_per_unit", "CREATE") if name in shown]


async def test_a_change_that_refers_to_another_new_table_names_it(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    currencies = NEW_TABLE | {"table": "currencies", "table_title": "All currencies"}
    approval_id = waiting(postgresql, {"preview": currencies}, {})

    approval = (await admin.get(f"/api/approvals/{approval_id}")).json()

    [refers, _] = approval["operations"][1]["preview"]["columns"]
    assert refers["refers_to"] == "All currencies"


async def test_a_removal_says_how_much_would_go(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    preview = {
        "table": "bills",
        "table_id": AN_ID,
        "table_title": "Bills",
        "change": "remove_table",
        "ddl": "DROP TABLE ...",
        "row_count": 40,
        "reason": "It's empty.",
        "section": SECTION,
    }
    approval_id = waiting(postgresql, {"kind": "remove_table", "preview": preview})

    approval = (await admin.get(f"/api/approvals/{approval_id}")).json()

    assert approval["operations"][0]["preview"]["row_count"] == 40


async def test_revised_figures_are_shown_side_by_side_under_readable_names(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    table_id = insert_data_table(
        postgresql,
        "exchange_rates",
        "Exchange rates",
        {"code": "Currency", "kes": "KES per unit", "on": "Day"},
    )
    preview = {
        "table": "exchange_rates",
        "table_id": str(table_id),
        "table_title": "Exchange rates",
        "change": "update_rows",
        "filters": [{"column": "code", "op": "=", "value": "USD"}],
        "values": {"kes": 129.41},
        "revision": True,
        "count": 1,
        "sample": [
            {
                "row_id": 7,
                "key": {"on": "2026-12-14", "code": "USD"},
                "before": {"kes": 129.4},
                "after": {"kes": 129.41},
            }
        ],
        "reason": "The new bulletin corrects it.",
        "section": SECTION,
    }
    approval_id = waiting(postgresql, {"kind": "update_rows", "preview": preview})

    approval = (await admin.get(f"/api/approvals/{approval_id}")).json()

    shown = approval["operations"][0]["preview"]
    assert (shown["is_revision"], shown["count"]) == (True, 1)
    assert shown["filters"] == [{"title": "Currency", "op": "=", "value": "USD"}]
    assert shown["values"] == [{"title": "KES per unit", "value": 129.41}]
    assert shown["sample"] == [
        {
            "row_id": 7,
            "key": [
                {"title": "Currency", "value": "USD"},
                {"title": "Day", "value": "2026-12-14"},
            ],
            "before": [{"title": "KES per unit", "value": 129.4}],
            "after": [{"title": "KES per unit", "value": 129.41}],
        }
    ]
    assert '"kes"' not in json.dumps(approval)


async def test_a_changed_column_is_shown_before_and_after(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    table_id = insert_data_table(postgresql, "bills", "Bills", {"amount": "Amount"})
    before = {"type": "string", "title": "Amount", "description": "", "x-nullable": True}
    preview = {
        "table": "bills",
        "table_id": str(table_id),
        "table_title": "Bills",
        "change": "change_column",
        "ddl": "ALTER TABLE ...",
        "column": "amount",
        "column_title": "Amount",
        "before": before,
        "after": before | {"type": "number", "title": "Amount accepted"},
        "row_count": 40,
        "rewrites_table": True,
        "unconvertible": 2,
        "altered": 1,
        "reason": "These are figures.",
        "section": SECTION,
    }
    approval_id = waiting(postgresql, {"kind": "change_column", "preview": preview})

    approval = (await admin.get(f"/api/approvals/{approval_id}")).json()

    shown = approval["operations"][0]["preview"]
    assert (shown["column_title"], shown["before"]["type"], shown["after"]["type"]) == (
        "Amount",
        "string",
        "number",
    )
    assert shown["after"]["title"] == "Amount accepted"
    assert (shown["row_count"], shown["unconvertible"], shown["altered"]) == (40, 2, 1)
    assert "ALTER" not in json.dumps(approval)


async def test_a_waiting_run_says_which_approval_it_waits_for(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    approval_id = waiting(postgresql)
    run_id = value_of(postgresql, "SELECT run_id FROM management.approvals")

    assert (await admin.get(f"/api/runs/{run_id}")).json()["approval_id"] == str(approval_id)


# --- Deciding ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("decision", "status", "feedback"),
    [
        ({"decision": "approve"}, "approved", None),
        ({"decision": "reject"}, "rejected", None),
        (
            {"decision": "feedback", "message": "Call it Mean rates."},
            "rejected",
            "Call it Mean rates.",
        ),
    ],
)
async def test_the_last_decision_closes_the_approval_and_resumes_the_run(
    admin: httpx.AsyncClient,
    postgresql: Connection,
    sender: RecordingSender,
    decision: dict[str, Any],
    status: str,
    feedback: str | None,
) -> None:
    approval_id = waiting(postgresql, {"status": "approved"}, {})
    operation_id = ids_of(postgresql)[1]

    response = await admin.post(
        f"/api/approvals/{approval_id}/decisions", json={"operation_id": operation_id} | decision
    )

    assert response.status_code == 200
    approval = response.json()
    assert (approval["status"], approval["seconds_left"]) == ("decided", None)
    operation = approval["operations"][1]
    assert (operation["status"], operation["feedback"]) == (status, feedback)
    assert operation["decided_by"] == "admin@example.com"
    assert operation["decided_at"] is not None
    run_id = value_of(postgresql, "SELECT run_id FROM management.approvals")
    assert sender.sent == [("runs.resume", (str(run_id),))]


async def test_the_run_keeps_waiting_until_everything_is_decided(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    approval_id = waiting(postgresql, {}, {})
    first, _ = ids_of(postgresql)

    response = await admin.post(
        f"/api/approvals/{approval_id}/decisions",
        json={"operation_id": first, "decision": "approve"},
    )

    assert response.json()["status"] == "pending"
    assert sender.sent == []


@pytest.mark.parametrize(
    "decision",
    [
        {"decision": "feedback"},
        {"decision": "feedback", "message": "  "},
        {"decision": "approve", "message": "Fine."},
        {"decision": "maybe"},
    ],
)
async def test_only_feedback_carries_a_message_and_it_must(
    admin: httpx.AsyncClient, postgresql: Connection, decision: dict[str, Any]
) -> None:
    approval_id = waiting(postgresql)
    body = {"operation_id": ids_of(postgresql)[0]} | decision

    response = await admin.post(f"/api/approvals/{approval_id}/decisions", json=body)

    assert response.status_code == 422
    assert value_of(postgresql, "SELECT status::text FROM management.operations") == "proposed"


async def test_an_operation_is_decided_only_once(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    approval_id = waiting(postgresql, {}, {})
    body = {"operation_id": ids_of(postgresql)[0], "decision": "approve"}
    path = f"/api/approvals/{approval_id}/decisions"
    await admin.post(path, json=body)

    response = await admin.post(path, json=body | {"decision": "reject"})

    assert (response.status_code, response.json()["code"]) == (409, "already_decided")


@pytest.mark.parametrize(
    ("approval", "code"),
    [
        ({"status": "cancelled"}, "approval_closed"),
        ({"expires_at": datetime(2026, 1, 1, tzinfo=UTC)}, "approval_expired"),
    ],
)
async def test_a_decision_that_comes_too_late_is_refused(
    admin: httpx.AsyncClient,
    postgresql: Connection,
    sender: RecordingSender,
    approval: dict[str, Any],
    code: str,
) -> None:
    approval_id = waiting(postgresql, **approval)
    body = {"operation_id": ids_of(postgresql)[0], "decision": "approve"}

    response = await admin.post(f"/api/approvals/{approval_id}/decisions", json=body)

    assert (response.status_code, response.json()["code"]) == (409, code)
    assert sender.sent == []


async def test_an_operation_of_another_approval_is_not_found(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    waiting(postgresql)
    theirs = ids_of(postgresql)[0]
    approval_id = waiting(postgresql)
    body = {"operation_id": theirs, "decision": "approve"}

    assert (
        await admin.post(f"/api/approvals/{approval_id}/decisions", json=body)
    ).status_code == 404
    assert (await admin.post(f"/api/approvals/{AN_ID}/decisions", json=body)).status_code == 404
    assert (await admin.get(f"/api/approvals/{AN_ID}")).status_code == 404


# --- Races ---------------------------------------------------------------------------------


async def test_two_admins_deciding_the_last_operation_at_once_resume_the_run_once(
    app: FastAPI,
    admin: httpx.AsyncClient,
    add_person: AddPerson,
    postgresql: Connection,
    sender: RecordingSender,
) -> None:
    approval_id = waiting(postgresql)
    body = {"operation_id": ids_of(postgresql)[0]}
    path = f"/api/approvals/{approval_id}/decisions"

    async with make_client(app) as other:
        sign_in(other, add_person("admin"))
        answers = await asyncio.gather(
            admin.post(path, json=body | {"decision": "approve"}),
            other.post(path, json=body | {"decision": "reject"}),
        )

    assert sorted(answer.status_code for answer in answers) == [200, 409]
    assert len(sender.sent) == 1


async def test_two_admins_deciding_the_last_two_at_once_resume_the_run_once(
    app: FastAPI,
    admin: httpx.AsyncClient,
    add_person: AddPerson,
    postgresql: Connection,
    sender: RecordingSender,
) -> None:
    approval_id = waiting(postgresql, {}, {})
    path = f"/api/approvals/{approval_id}/decisions"

    async with make_client(app) as other:
        sign_in(other, add_person("admin"))
        answers = await asyncio.gather(
            *(
                person.post(path, json={"operation_id": id, "decision": "approve"})
                for person, id in zip((admin, other), ids_of(postgresql), strict=True)
            )
        )

    assert [answer.status_code for answer in answers] == [200, 200]
    assert value_of(postgresql, "SELECT status::text FROM management.approvals") == "decided"
    assert len(sender.sent) == 1


async def test_a_decision_that_loses_to_the_timeout_changes_nothing(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    approval_id = waiting(postgresql)
    operation_id = ids_of(postgresql)[0]
    # What `approvals.expire` does, not committed yet.
    postgresql.execute("UPDATE management.approvals SET status = 'timed_out'")
    postgresql.execute("UPDATE management.operations SET status = 'timed_out'")

    deciding = asyncio.create_task(
        admin.post(
            f"/api/approvals/{approval_id}/decisions",
            json={"operation_id": operation_id, "decision": "approve"},
        )
    )
    await wait_until_blocked(postgresql)
    postgresql.commit()

    assert (await deciding).json()["code"] == "approval_closed"
    assert value_of(postgresql, "SELECT status::text FROM management.operations") == "timed_out"
    assert sender.sent == []


async def test_a_decision_and_a_cancel_at_once_leave_consistent_statuses(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    approval_id = waiting(postgresql)
    run_id = value_of(postgresql, "SELECT run_id FROM management.approvals")

    decision, cancel = await asyncio.gather(
        admin.post(
            f"/api/approvals/{approval_id}/decisions",
            json={"operation_id": ids_of(postgresql)[0], "decision": "approve"},
        ),
        admin.post(f"/api/runs/{run_id}/cancel"),
    )

    statuses = (
        value_of(postgresql, "SELECT status::text FROM management.approvals"),
        value_of(postgresql, "SELECT status::text FROM management.operations"),
    )
    assert cancel.status_code == 200
    expected = {200: ("decided", "approved"), 409: ("cancelled", "cancelled")}
    assert statuses == expected[decision.status_code]


# --- What the list says --------------------------------------------------------------------


async def test_the_list_says_what_each_approval_would_change(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    revision = {
        "table": "rates",
        "table_id": AN_ID,
        "table_title": "Exchange rates",
        "change": "update_rows",
        "revision": True,
        "count": 4,
        "values": {},
        "filters": [],
        "sample": [],
        "reason": "The bulletin corrects them.",
        "section": SECTION,
    }
    waiting(postgresql, {}, {"kind": "update_rows", "preview": revision})
    [first, second] = ids_of(postgresql)
    path = "/api/approvals/{}/decisions"
    [listed] = (await admin.get("/api/approvals")).json()["approvals"]
    await admin.post(
        path.format(listed["id"]),
        json={"operation_id": second, "decision": "feedback", "message": "Only December."},
    )

    [listed] = (await admin.get("/api/approvals")).json()["approvals"]

    new, revised = listed["changes"]
    assert new == {
        "id": first,
        "kind": "create_table",
        "status": "proposed",
        "table_title": "Exchange rates",
        "column_title": None,
        "count": None,
        "is_revision": False,
        "decided_by": None,
        "decided_at": None,
        "feedback": None,
    }
    assert (revised["is_revision"], revised["count"]) == (True, 4)
    assert (revised["status"], revised["decided_by"], revised["feedback"]) == (
        "rejected",
        "admin@example.com",
        "Only December.",
    )


# --- What the source says ------------------------------------------------------------------


def _with_sections(postgresql: Connection, files_root: Path, content: str) -> UUID:
    """An approval whose run read a source with one converted section."""
    source = insert_row(
        postgresql,
        "sources",
        {
            "kind": "web_page",
            "origin_uri": "https://www.example.com/bulletin",
            "sha256": "a" * 64,
            "snapshot_path": f"snapshots/{'a' * 64}",
            "size_bytes": 1,
        },
    )
    (files_root / "snapshots").mkdir()
    (files_root / "snapshots" / f"{'a' * 64}.sections.json").write_text(
        json.dumps([SECTION | {"content": content}])
    )
    approval_id = waiting(postgresql)
    postgresql.execute("UPDATE management.runs SET source_id = %s", [source])
    postgresql.commit()
    return approval_id


async def test_a_change_comes_with_the_part_of_the_source_it_is_from(
    admin: httpx.AsyncClient, postgresql: Connection, files_root: Path
) -> None:
    approval_id = _with_sections(postgresql, files_root, "| USD | 129.31 |")

    [change] = (await admin.get(f"/api/approvals/{approval_id}")).json()["operations"]

    assert change["excerpt"] == {"text": "| USD | 129.31 |", "is_cut_short": False}


async def test_a_long_excerpt_is_cut_short_and_says_so(
    admin: httpx.AsyncClient, postgresql: Connection, files_root: Path
) -> None:
    approval_id = _with_sections(postgresql, files_root, "x" * 30_000)

    [change] = (await admin.get(f"/api/approvals/{approval_id}")).json()["operations"]

    assert change["excerpt"] == {"text": "x" * 20_000, "is_cut_short": True}


async def test_an_approval_can_be_read_when_its_source_is_gone(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    approval_id = waiting(postgresql)

    [change] = (await admin.get(f"/api/approvals/{approval_id}")).json()["operations"]

    assert change["excerpt"] is None
