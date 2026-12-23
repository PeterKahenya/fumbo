"""The whole way round: the real service over HTTP, and the real worker behind it.

The service runs in its own environment, as a process of its own. Only the model is
scripted.
"""

import os
import socket
import subprocess
import time
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import httpx
import pytest
import redis
from celery import Celery
from celery.contrib.testing.worker import start_worker

import main
import tasks.runs  # noqa: F401 - registers the runs tasks with the app
from crud.schema_description import find_drift
from main import create_app
from runtime import CelerySender, RedisPublisher, Runtime, install_runtime, unit_of_work
from tasks.rollback import plan_run_rollback, run_rollback
from tests.agent_helpers import call, playing, turn
from tests.conftest import RATES_URL, SERVICE_DIR, Connection, database_url
from tests.factories import insert_row
from tests.structure_helpers import CURRENCIES_TABLE

# A Redis database of its own, because the other worker tests empty their queues.
REDIS_URL = "redis://localhost:6379/14"
EMAIL = "amina@example.com"
PASSWORD = "correct horse battery staple"  # noqa: S105 - made up
DEADLINE_SECONDS = 30
WHY = {"reason": "The bulletin has them.", "source_section": 1}

LOADS_CURRENCIES = (
    turn(call("create_table", operation=CURRENCIES_TABLE, **WHY)),
    turn(
        call(
            "insert_rows",
            table="currencies",
            rows=[{"code": "USD"}, {"code": "EUR"}],
            source_section=1,
        )
    ),
    turn(says="Stored two currencies."),
)


@pytest.fixture
def worker(runtime: Runtime, monkeypatch: pytest.MonkeyPatch) -> Iterator[Celery]:
    """A live worker whose model creates a table and loads two rows."""
    monkeypatch.setattr(main, "settings", runtime.settings)  # for the start-up check
    client = redis.Redis.from_url(REDIS_URL)
    client.flushdb()
    app = create_app(runtime.settings.model_copy(update={"redis_url": REDIS_URL}))
    install_runtime(
        replace(
            playing(runtime, *LOADS_CURRENCIES),
            sender=CelerySender(app),
            publisher=RedisPublisher(client),
        )
    )
    with start_worker(
        app, queues=["runs", "default"], perform_ping_check=False, shutdown_timeout=10
    ):
        yield app
    install_runtime(None)
    client.close()


@pytest.fixture
def admin(postgresql: Connection, runtime: Runtime) -> Iterator[httpx.Client]:
    """Someone signed in to the real service as its superuser."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = str(probe.getsockname()[1])
    address = f"http://127.0.0.1:{port}"
    environment = {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"} | {
        "ENVIRONMENT": "development",
        "SERVICE_DATABASE_URL": database_url(postgresql, "fumbo_service"),
        "READER_DATABASE_URL": database_url(postgresql, "fumbo_reader"),
        "MIGRATION_DATABASE_URL": database_url(postgresql, "fumbo_owner"),
        "SUPERUSER_EMAIL": EMAIL,
        "SUPERUSER_PASSWORD": PASSWORD,
        "REDIS_URL": REDIS_URL,
        "FILES_ROOT": str(runtime.settings.files_root),
        "JWT_SECRET": "a-secret-that-only-the-tests-use-0123456789",
        "PUBLIC_BASE_URL": address,
        "ASSISTANT_MODEL": f"fake:{SERVICE_DIR / 'tests/fixtures/models/silent.json'}",
    }
    run = ["uv", "run", "--locked"]
    subprocess.run(  # noqa: S603 - our own command
        [*run, "python", "cli.py", "bootstrap"], cwd=SERVICE_DIR, env=environment, check=True
    )
    serve = [*run, "uvicorn", "main:app", "--port", port, "--timeout-graceful-shutdown", "1"]
    with (
        subprocess.Popen(serve, cwd=SERVICE_DIR, env=environment) as server,  # noqa: S603
        httpx.Client(base_url=f"{address}/api", headers={"Origin": address}, timeout=30) as client,
    ):
        try:
            _wait_until_ready(client, server)
            signed_in = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
            assert signed_in.status_code == 200
            yield client
        finally:
            server.terminate()


def _wait_until_ready(client: httpx.Client, server: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + DEADLINE_SECONDS
    while time.monotonic() < deadline and server.poll() is None:
        try:
            if client.get("/ready").status_code == 200:
                return
        except httpx.TransportError:
            pass  # it isn't listening yet
        time.sleep(0.1)
    raise AssertionError("The service didn't start.")


def _until(client: httpx.Client, path: str, status: str) -> dict[str, Any]:
    """Read something again and again until it has a status."""
    deadline = time.monotonic() + DEADLINE_SECONDS
    while True:
        found: dict[str, Any] = client.get(path).json()
        if found["status"] == status:
            return found
        assert time.monotonic() < deadline, f"{path} never became {status}: {found}"
        time.sleep(0.1)


def test_an_admin_creates_a_task_approves_its_table_and_rolls_the_run_back(
    postgresql: Connection, worker: Celery, admin: httpx.Client
) -> None:
    task = {
        "name": "Currencies",
        "source": "web_page",
        "source_url": RATES_URL,
        "trigger": "one_off",
    }
    assert admin.post("/tasks", json=task).status_code == 201
    [run] = admin.get("/runs").json()["runs"]
    run_path = f"/runs/{run['id']}"

    waiting = _until(admin, run_path, "awaiting_approval")
    approval_path = f"/approvals/{waiting['approval_id']}"
    [operation] = admin.get(approval_path).json()["operations"]
    assert operation["preview"]["table_title"] == "Currencies"
    decision = {"operation_id": operation["id"], "decision": "approve"}
    assert admin.post(f"{approval_path}/decisions", json=decision).status_code == 200

    with admin.stream("GET", f"{run_path}/stream") as stream:
        log = stream.read().decode()  # it ends with the run
    assert "Stored two currencies." in log
    assert log.endswith('event: end\ndata: {"status": "completed"}\n\n')

    [table] = admin.get("/catalogue").json()["tables"]
    assert (table["title"], table["visibility"], table["row_count"]) == ("Currencies", "granted", 2)
    assert [task["name"] for task in table["filled_by"]] == ["Currencies"]
    page = admin.get(f"/data/{table['id']}/rows").json()
    [column], [first, _] = page["columns"], page["rows"]
    assert first["values"] in (["USD"], ["EUR"])
    came_from = admin.get(
        f"/data/{table['id']}/rows/{first['id']}/provenance", params={"column_id": column["id"]}
    ).json()
    assert (came_from["run"]["id"], came_from["section"]["index"]) == (run["id"], 1)

    rollback = admin.post(f"{run_path}/rollbacks").json()
    rollback_path = f"/rollbacks/{rollback['id']}"
    planned = _until(admin, rollback_path, "awaiting_confirmation")
    assert planned["plan"]["complete"] is True
    confirmation = {"plan_digest": planned["plan_digest"]}
    assert admin.post(f"{rollback_path}/confirm", json=confirmation).status_code == 200

    _until(admin, rollback_path, "completed")
    assert admin.get(run_path).json()["status"] == "rolled_back"
    assert postgresql.execute("SELECT to_regclass('data.currencies')").fetchone() == (None,)


def test_the_services_seed_world_is_one_the_agent_can_work_with(
    postgresql: Connection, runtime: Runtime
) -> None:
    environment = {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"} | {
        "ENVIRONMENT": "development",
        "MIGRATION_DATABASE_URL": database_url(postgresql, "fumbo_owner"),
        "AGENT_DATABASE_URL": database_url(postgresql, "fumbo_agent"),
        "FILES_ROOT": str(runtime.settings.files_root),
        "SEED_PASSWORD": PASSWORD,
    }
    subprocess.run(
        ["uv", "run", "--locked", "python", "cli.py", "seed"],  # noqa: S607 - uv is on the PATH
        cwd=SERVICE_DIR,
        env=environment,
        check=True,
    )

    with unit_of_work(runtime) as work:
        assert find_drift(work.connection, work.tables) == []
    # Its latest run can be undone, and then the one before.
    for number, tables_left in ((147, 4), (146, 0)):
        row = postgresql.execute(
            "SELECT id FROM management.runs WHERE number = %s", [number]
        ).fetchone()
        assert row is not None
        rollback = insert_row(
            postgresql,
            "rollbacks",
            {"run_id": row[0], "confirmed_at": "2026-12-19T00:00:00Z"},
        )
        assert plan_run_rollback(runtime, rollback)
        postgresql.execute("UPDATE management.rollbacks SET confirmed_at = now()")
        postgresql.commit()
        assert run_rollback(runtime, rollback)
        left = postgresql.execute(
            "SELECT count(*) FROM pg_tables WHERE schemaname = 'data'"
        ).fetchone()
        assert left == (tables_left,)
        postgresql.commit()
