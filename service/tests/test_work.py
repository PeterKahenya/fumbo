"""The unit of work: one transaction per request, and tasks sent only once it commits."""

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from config import Settings
from dependencies import WorkDep
from main import create_app
from tests.conftest import ConnectAs, Connection, make_client
from tests.doubles import BrokenSender, RecordingSender


@pytest.fixture
def notes(postgresql: Connection) -> None:
    """A table whose foreign key is only checked at commit, so that a commit can fail."""
    postgresql.execute(
        "CREATE TABLE management.notes (id int PRIMARY KEY,"
        " parent int REFERENCES management.notes DEFERRABLE INITIALLY DEFERRED)"
    )
    postgresql.execute("GRANT SELECT, INSERT ON management.notes TO fumbo_service")
    postgresql.commit()


def _add_routes(app: FastAPI) -> None:
    @app.post("/api/notes/{id}")
    async def add(id: int, work: WorkDep, parent: int | None = None, fail: bool = False) -> None:
        await work.session.execute(
            text("INSERT INTO management.notes VALUES (:id, :parent)"), {"id": id, "parent": parent}
        )
        work.send("notes.added", str(id))
        if fail:
            raise RuntimeError("after the insert")


@pytest.mark.usefixtures("notes")
async def test_work_is_committed_and_its_tasks_sent(
    app: FastAPI, client: httpx.AsyncClient, sender: RecordingSender, postgresql: Connection
) -> None:
    _add_routes(app)

    response = await client.post("/api/notes/1")

    assert response.status_code == 200
    assert postgresql.execute("SELECT id FROM management.notes").fetchall() == [(1,)]
    assert sender.sent == [("notes.added", ("1",))]


@pytest.mark.usefixtures("notes")
async def test_an_error_undoes_the_work_and_sends_nothing(
    app: FastAPI, client: httpx.AsyncClient, sender: RecordingSender, postgresql: Connection
) -> None:
    _add_routes(app)

    response = await client.post("/api/notes/1?fail=true")

    assert response.status_code == 500
    assert postgresql.execute("SELECT id FROM management.notes").fetchall() == []
    assert sender.sent == []


@pytest.mark.usefixtures("notes")
async def test_a_commit_that_fails_is_never_reported_as_success(
    app: FastAPI, client: httpx.AsyncClient, sender: RecordingSender
) -> None:
    _add_routes(app)

    response = await client.post("/api/notes/1?parent=99")

    assert response.status_code == 500
    assert sender.sent == []


@pytest.mark.usefixtures("notes")
async def test_a_broker_that_is_down_does_not_fail_the_request(
    settings: Settings, postgresql: Connection
) -> None:
    app = create_app(settings, sender=BrokenSender())
    _add_routes(app)

    async with make_client(app) as client:
        response = await client.post("/api/notes/1")

    assert response.status_code == 200
    assert postgresql.execute("SELECT id FROM management.notes").fetchall() == [(1,)]


async def test_a_database_error_does_not_show_what_was_being_saved(app: FastAPI) -> None:
    async with app.state.runtime.engine.connect() as connection:
        with pytest.raises(DBAPIError) as caught:
            await connection.execute(text("SELECT CAST(:value AS int)"), {"value": "a-secret"})

    assert "[SQL parameters hidden" in str(caught.value)


async def test_the_reader_connects_as_the_read_only_role(
    app: FastAPI, connect_as: ConnectAs
) -> None:
    connect_as("fumbo_agent").execute("CREATE TABLE data.rates (day date PRIMARY KEY)")

    async with app.state.runtime.reader.connect() as reader:
        assert (await reader.execute(text("SELECT count(*) FROM data.rates"))).scalar() == 0
        assert (await reader.execute(text("SELECT current_user"))).scalar() == "fumbo_reader"
