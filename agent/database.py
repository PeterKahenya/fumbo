"""The agent's database connections, and the management tables it reflects (architecture §3.4).

The service owns the management tables and creates them with its migrations. The
agent never defines them: it reads their definitions from the live database at
start-up, so the two applications can't drift apart.
"""

from dataclasses import dataclass, fields

from sqlalchemy import Engine, MetaData, Table, create_engine
from sqlalchemy.exc import SQLAlchemyError

from config import Settings

MANAGEMENT_SCHEMA = "management"


@dataclass(frozen=True)
class ManagementTables:
    """The management tables the agent reads or writes, as reflected from the database."""

    users: Table
    system_settings: Table
    tasks: Table
    files: Table
    sources: Table
    runs: Table
    run_events: Table
    notifications: Table
    data_tables: Table
    data_columns: Table
    schema_changes: Table
    row_changes: Table
    approvals: Table
    operations: Table
    rollbacks: Table


@dataclass(frozen=True)
class Database:
    """The agent's two engines and the management tables."""

    engine: Engine
    """Connects as `fumbo_agent`, for everything the agent writes."""

    reader: Engine
    """Connects as `fumbo_reader`, which can only read extracted data."""

    tables: ManagementTables

    def dispose(self) -> None:
        """Close every pooled connection of both engines."""
        self.engine.dispose()
        self.reader.dispose()


class MissingManagementTablesError(RuntimeError):
    """The database has none, or only some, of the management tables the agent needs."""


def open_database(settings: Settings) -> Database:
    """Connect to the database and reflect the management tables.

    Args:
        settings: The agent's settings.

    Returns:
        The engines and the reflected tables.

    Raises:
        MissingManagementTablesError: If any management table the agent needs
            is missing, which means the service's migrations haven't run.
        sqlalchemy.exc.SQLAlchemyError: If the database can't be reached.
    """
    engine = create_engine(str(settings.agent_database_url), pool_pre_ping=True)
    reader = create_engine(str(settings.reader_database_url), pool_pre_ping=True)
    try:
        tables = _reflect_management(engine)
    except (MissingManagementTablesError, SQLAlchemyError):
        engine.dispose()
        reader.dispose()
        raise
    return Database(engine=engine, reader=reader, tables=tables)


def _reflect_management(engine: Engine) -> ManagementTables:
    metadata = MetaData()
    metadata.reflect(engine, schema=MANAGEMENT_SCHEMA)
    needed = [field.name for field in fields(ManagementTables)]
    found = {table.name: table for table in metadata.tables.values()}
    missing = [name for name in needed if name not in found]
    if missing:
        raise MissingManagementTablesError(
            f"The management tables are missing: {', '.join(missing)}. "
            "Run the service's migrations before starting the agent."
        )
    return ManagementTables(**{name: found[name] for name in needed})
