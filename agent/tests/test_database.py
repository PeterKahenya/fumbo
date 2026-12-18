"""Connecting to the database and finding the management tables (architecture §3.4)."""

import re

import pytest
from sqlalchemy import text

from config import Settings, load_settings
from database import MissingManagementTablesError, open_database
from tests.conftest import Connection, database_url


@pytest.fixture
def settings(postgresql: Connection) -> Settings:
    return load_settings().model_copy(
        update={
            "agent_database_url": database_url(postgresql, "fumbo_agent"),
            "reader_database_url": database_url(postgresql, "fumbo_reader"),
        }
    )


def test_the_management_tables_are_found(settings: Settings) -> None:
    database = open_database(settings)

    try:
        assert database.tables.runs.c.status is not None
        assert database.tables.tasks.schema == "management"
    finally:
        database.dispose()


def test_the_agent_and_reader_connect_as_their_own_roles(settings: Settings) -> None:
    database = open_database(settings)

    try:
        with database.engine.connect() as conn:
            assert conn.scalar(text("SELECT current_user")) == "fumbo_agent"
        with database.reader.connect() as conn:
            assert conn.scalar(text("SELECT current_user")) == "fumbo_reader"
    finally:
        database.dispose()


def test_start_up_stops_when_management_tables_are_missing(
    postgresql: Connection, settings: Settings
) -> None:
    postgresql.execute("DROP TABLE management.run_events")
    postgresql.commit()

    with pytest.raises(
        MissingManagementTablesError,
        match=re.escape("management tables are missing: run_events. Run the service's migrations"),
    ):
        open_database(settings)
