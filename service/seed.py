"""The seed world (plan §2.7): a small, fixed Fumbo for tests, development and end-to-end runs.

It holds what real runs would have left behind: extracted tables made through the agent's own
database role, their descriptions, and the runs, journal and source that explain every value.
"""

import hashlib
import json
import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg import sql
from sqlalchemy import Connection, Engine, create_engine, select, text, update
from sqlalchemy.orm import Session

from models import (
    DataColumn,
    DataTable,
    Operation,
    RowChange,
    Run,
    RunEvent,
    SchemaChange,
    Source,
    SystemSettings,
    TableGrant,
    Task,
    User,
)
from models.settings import TableVisibility
from utils.files import SNAPSHOTS_FOLDER

BULLETIN_URL = "https://www.example.com/cbk/weekly-bulletin"
FIRST_BULLETIN = datetime(2026, 12, 11, 12, 30, tzinfo=UTC)
SECOND_BULLETIN = FIRST_BULLETIN + timedelta(weeks=1)
SECTIONS: list[dict[str, Any]] = [
    {"index": 1, "title": "Exchange rates", "pages": [2, 3]},
    {"index": 2, "title": "Treasury bill auctions", "pages": [4]},
    {"index": 3, "title": "Domestic debt", "pages": [6, 7]},
]
STORED_AFTER = timedelta(minutes=1)  # the start of a run, once its tables are there
CURRENCIES = {
    "USD": ("US dollar", 129.3),
    "EUR": ("Euro", 151.8),
    "GBP": ("Pound sterling", 172.6),
    "UGX": ("Ugandan shilling", 0.0352),
    "TZS": ("Tanzanian shilling", 0.0498),
}
HOLDERS = {
    "Commercial banks": 2_410_000,
    "Pension funds": 1_655_000,
    "Insurance companies": 402_000,
    "Parastatals": 298_000,
}
CORRECTED_RATE = {"currency": "USD", "observation_date": "2026-12-11"}


class SeedError(RuntimeError):
    """The seed world can't be built here."""


# --- The tables ----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Column:
    name: str
    title: str
    description: str
    json_type: str
    sql_type: str
    format: str | None = None
    is_key: bool = False
    refers_to: str | None = None
    """The table whose key it holds."""


@dataclass(frozen=True)
class _Table:
    name: str
    title: str
    description: str
    visibility: TableVisibility
    section: int
    columns: tuple[_Column, ...]
    rows: Callable[[], Iterator[tuple[date, tuple[Any, ...]]]]
    """Each row, with the day it was published."""


def _currencies() -> Iterator[tuple[date, tuple[Any, ...]]]:
    for code, (name, _) in CURRENCIES.items():
        yield date(2026, 1, 1), (code, name)


def _exchange_rates() -> Iterator[tuple[date, tuple[Any, ...]]]:
    first = date(2026, 9, 28)
    for days in range((SECOND_BULLETIN.date() - first).days):
        day = first + timedelta(days=days)
        if day.weekday() >= 5:  # nothing trades at the weekend
            continue
        for code, (_, base) in CURRENCIES.items():
            rate = Decimal(base * (1 + 0.012 * math.sin(days / 9))).quantize(Decimal("0.0001"))
            yield day, (code, day, rate)


def _treasury_bills() -> Iterator[tuple[date, tuple[Any, ...]]]:
    for week in range(60):
        day = SECOND_BULLETIN.date() - timedelta(days=1, weeks=week)
        for tenor, base in ((91, 7.9), (182, 8.1), (364, 9.4)):
            rate = Decimal(base + 0.4 * math.sin(week / 6)).quantize(Decimal("0.001"))
            accepted = Decimal(8_000 + tenor * 10 + 900 * math.cos(week / 4)).quantize(Decimal(1))
            yield day, (day, tenor, rate, accepted)


def _domestic_debt() -> Iterator[tuple[date, tuple[Any, ...]]]:
    for months in range(36):
        year, month = divmod(2023 * 12 + 11 + months, 12)
        for holder, base in HOLDERS.items():
            held = Decimal(base * (1 + 0.009 * months)).quantize(Decimal("0.01"))
            yield date(year, month + 1, 1), (date(year, month + 1, 1), holder, held, "USD")


TABLES = (
    _Table(
        "currencies",
        "Currencies",
        "Currencies the Central Bank of Kenya quotes.",
        "all",
        1,
        (
            _Column("code", "Code", "ISO 4217 code.", "string", "TEXT", is_key=True),
            _Column("name", "Name", "What the currency is called.", "string", "TEXT"),
        ),
        _currencies,
    ),
    _Table(
        "exchange_rates",
        "Exchange rates",
        "Daily mean exchange rates, one row per currency and trading day.",
        "all",
        1,
        (
            _Column(
                "currency",
                "Currency",
                "ISO 4217 code.",
                "string",
                "TEXT",
                is_key=True,
                refers_to="currencies",
            ),
            _Column(
                "observation_date", "Date", "Trading day.", "string", "DATE", "date", is_key=True
            ),
            _Column(
                "kes_per_unit",
                "KES per unit",
                "Mean rate in Kenyan shillings.",
                "number",
                "NUMERIC(12,4)",
            ),
        ),
        _exchange_rates,
    ),
    _Table(
        "treasury_bill_auctions",
        "Treasury bill auctions",
        "Weekly auctions of 91, 182 and 364-day bills.",
        "all",
        2,
        (
            _Column(
                "auction_date",
                "Auction date",
                "The day of the auction.",
                "string",
                "DATE",
                "date",
                is_key=True,
            ),
            _Column(
                "tenor_days",
                "Tenor in days",
                "How long the bill runs.",
                "integer",
                "BIGINT",
                is_key=True,
            ),
            _Column(
                "average_rate",
                "Average rate",
                "Weighted average rate, in per cent.",
                "number",
                "NUMERIC(6,3)",
            ),
            _Column(
                "amount_accepted",
                "Amount accepted",
                "In millions of shillings.",
                "number",
                "NUMERIC",
            ),
        ),
        _treasury_bills,
    ),
    _Table(
        "domestic_debt",
        "Domestic debt",
        "What the government owes at home, by who holds it.",
        "granted",
        3,
        (
            _Column(
                "month", "Month", "The month it was owed.", "string", "DATE", "date", is_key=True
            ),
            _Column("holder", "Held by", "Who holds it.", "string", "TEXT", is_key=True),
            _Column(
                "amount_outstanding",
                "Amount outstanding",
                "In millions of shillings.",
                "number",
                "NUMERIC(14,2)",
            ),
            _Column(
                "settled_in",
                "Settled in",
                "The currency it's paid back in.",
                "string",
                "TEXT",
                refers_to="currencies",
            ),
        ),
        _domestic_debt,
    ),
)


# --- Building it ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SeededTable:
    """A table of the seed world."""

    id: UUID
    columns: dict[str, UUID]
    """Its columns' ids by stored name."""
    rows: int


@dataclass(frozen=True)
class World:
    """What was built, by the names people know it by."""

    people: dict[str, UUID]
    """By email."""
    tasks: dict[str, UUID]
    runs: dict[int, UUID]
    """The bulletin's runs by number."""
    tables: dict[str, SeededTable]
    """By stored name."""


SUPERUSER = "amina.wanjiru@example.com"
ADMIN = "brian.otieno@example.com"
GRANTED_EXPLORER = "cynthia.mwangi@example.com"
"""Can see Domestic debt."""
EXPLORER = "daudi.kiptoo@example.com"
"""Can see only what every explorer can."""


def build_world(*, owner_url: str, agent_url: str, files_root: Path, password_hash: str) -> World:
    """Build the seed world in a Fumbo that holds no tasks or extracted tables yet.

    Args:
        owner_url: The database, as the owner of the management tables.
        agent_url: The same database, as the agent, who makes the extracted tables.
        files_root: Where the source's snapshot goes.
        password_hash: Everyone's password, hashed. An existing superuser keeps theirs.

    Raises:
        SeedError: If Fumbo is already in use.
    """
    owner, agent = create_engine(owner_url), create_engine(agent_url)
    try:
        with Session(owner) as session:
            if session.scalar(select(Task.id).limit(1)) or session.scalar(
                select(DataTable.id).limit(1)
            ):
                raise SeedError("The seed world can only be built in an empty Fumbo.")
            people = _add_people(session, password_hash)
            tasks = _add_tasks(session, people[ADMIN])
            runs = _add_runs(session, tasks["CBK weekly bulletin"], files_root)
            session.commit()  # the extracted rows refer to the runs from another connection
            with agent.begin() as connection:
                counts = {table.name: _create_table(connection, table, runs) for table in TABLES}
            described = _describe_tables(session, runs[146], counts)
            session.add(
                TableGrant(
                    user_id=people[GRANTED_EXPLORER],
                    table_id=described["domestic_debt"].id,
                    granted_by=people[ADMIN],
                )
            )
            corrected = _correct_a_rate(agent, runs[147])
            _add_history(session, runs, described, counts, people[ADMIN], corrected)
            session.commit()
    finally:
        owner.dispose()
        agent.dispose()
    return World(people=people, tasks=tasks, runs=runs, tables=described)


def _add_people(session: Session, password_hash: str) -> dict[str, UUID]:
    people = {}
    superuser = session.scalar(select(User).where(User.role == "superuser"))
    if superuser is not None:
        people[SUPERUSER] = superuser.id
    for email, name, role in (
        (SUPERUSER, "Amina Wanjiru", "superuser"),
        (ADMIN, "Brian Otieno", "admin"),
        (GRANTED_EXPLORER, "Cynthia Mwangi", "explorer"),
        (EXPLORER, "Daudi Kiptoo", "explorer"),
    ):
        if email not in people:
            user = User(email=email, name=name, password_hash=password_hash, role=role)
            session.add(user)
            session.flush()
            people[email] = user.id
    session.execute(
        update(SystemSettings).values(
            is_setup_complete=True,
            setup_completed_at=FIRST_BULLETIN,
            new_table_visibility="granted",
        )
    )
    return people


def _add_tasks(session: Session, created_by: UUID) -> dict[str, UUID]:
    bulletin = Task(
        name="CBK weekly bulletin",
        description="Exchange rates, Treasury bill auctions and domestic debt.",
        source="web_page",
        source_url=BULLETIN_URL,
        trigger="recurring",
        cron="30 15 * * 5",
        timezone="Africa/Nairobi",
        next_run_at=SECOND_BULLETIN + timedelta(weeks=1),
        last_run_number=147,
        created_by=created_by,
    )
    release = Task(
        name="KNBS CPI release",
        description="Consumer prices, once a month.",
        source="watched",
        watch_pattern="knbs/*.pdf",
        trigger="file_arrival",
        created_by=created_by,
    )
    session.add_all([bulletin, release])
    session.flush()
    return {task.name: task.id for task in (bulletin, release)}


def _add_runs(session: Session, task_id: UUID, files_root: Path) -> dict[int, UUID]:
    runs = {}
    for number, at in ((146, FIRST_BULLETIN), (147, SECOND_BULLETIN)):
        page = f"<h1>Weekly bulletin</h1><p>{at:%d %B %Y}</p>".encode()
        digest = hashlib.sha256(page).hexdigest()
        snapshot = Path(SNAPSHOTS_FOLDER) / digest
        (files_root / SNAPSHOTS_FOLDER).mkdir(parents=True, exist_ok=True)
        (files_root / snapshot).write_bytes(page)
        converted = [
            section | {"content": f"## {section['title']}\n\nWeek ending {at:%d %B %Y}."}
            for section in SECTIONS
        ]
        (files_root / f"{snapshot}.sections.json").write_text(json.dumps(converted))
        source = Source(
            kind="web_page",
            origin_uri=BULLETIN_URL,
            sha256=digest,
            snapshot_path=str(snapshot),
            mime_type="text/html",
            size_bytes=len(page),
            sections=SECTIONS,
            retrieved_at=at,
        )
        session.add(source)
        session.flush()
        run = Run(
            task_id=task_id,
            number=number,
            trigger="recurring",
            source_id=source.id,
            status="completed",
            queued_at=at,
            dispatched_at=at,
            started_at=at,
            finished_at=at + timedelta(minutes=4),
        )
        session.add(run)
        session.flush()
        runs[number] = run.id
    return runs


def _create_table(connection: Connection, table: _Table, runs: dict[int, UUID]) -> dict[int, int]:
    """Make a table as the agent does (architecture §4.3) and fill it.

    Returns:
        How many rows each run stored, by the run's number.
    """
    name = sql.Identifier("data", table.name)
    keys = [column.name for column in table.columns if column.is_key]
    parts: list[sql.Composable] = [
        sql.SQL("{} {}{}").format(
            sql.Identifier(column.name),
            sql.SQL(column.sql_type),
            sql.SQL(" NOT NULL" if column.is_key else ""),
        )
        for column in table.columns
    ]
    parts += [
        sql.SQL('"_row_id" BIGINT GENERATED ALWAYS AS IDENTITY (SEQUENCE NAME {})').format(
            sql.Identifier("data", f"{table.name}._row_id.seq")
        ),
        sql.SQL('CONSTRAINT {} UNIQUE ("_row_id")').format(
            sql.Identifier(f"{table.name}._row_id.key")
        ),
        sql.SQL('"_run_id" UUID NOT NULL REFERENCES "management"."runs" ("id")'),
        sql.SQL('"_source_section" INTEGER'),
        sql.SQL('"_inserted_at" TIMESTAMPTZ NOT NULL DEFAULT now()'),
        sql.SQL("CONSTRAINT {} PRIMARY KEY ({})").format(
            sql.Identifier(f"{table.name}.pkey"), sql.SQL(", ").join(map(sql.Identifier, keys))
        ),
    ]
    indexed = ["_run_id"]
    for column in table.columns:
        if column.refers_to is not None:
            indexed.append(column.name)
            [key] = [c.name for t in TABLES if t.name == column.refers_to for c in t.columns[:1]]
            parts.append(
                sql.SQL("CONSTRAINT {} FOREIGN KEY ({}) REFERENCES {} ({})").format(
                    sql.Identifier(f"{table.name}.{column.name}.fkey"),
                    sql.Identifier(column.name),
                    sql.Identifier("data", column.refers_to),
                    sql.Identifier(key),
                )
            )
    statements = [sql.SQL("CREATE TABLE {} ({})").format(name, sql.SQL(", ").join(parts))]
    statements += [
        sql.SQL("CREATE INDEX {} ON {} ({})").format(
            sql.Identifier(f"{table.name}.{column_name}.idx"), name, sql.Identifier(column_name)
        )
        for column_name in indexed
    ]
    cursor = connection.connection.cursor()
    for statement in statements:
        cursor.execute(statement)

    written = [*(column.name for column in table.columns), "_run_id", "_source_section"]
    insert = sql.SQL("INSERT INTO {} ({}, _inserted_at) VALUES ({}, %s)").format(
        name,
        sql.SQL(", ").join(map(sql.Identifier, written)),
        sql.SQL(", ").join(sql.Placeholder() * len(written)),
    )
    counts = {146: 0, 147: 0}
    values = []
    for published, row in table.rows():
        number = 146 if published <= FIRST_BULLETIN.date() else 147
        counts[number] += 1
        at = (FIRST_BULLETIN if number == 146 else SECOND_BULLETIN) + STORED_AFTER
        values.append((*row, runs[number], table.section, at))
    cursor.executemany(insert, values)
    return counts


# As the agent indexes a table for the catalogue's search.
_INDEX_FOR_SEARCH = text(
    """
    UPDATE management.data_tables AS t SET search_vector =
        setweight(to_tsvector('english', t.title), 'A')
        || setweight(to_tsvector('english', replace(t.name, '_', ' ')), 'A')
        || setweight(to_tsvector('english', t.description), 'B')
        || setweight(to_tsvector('english', (
            SELECT string_agg(
                c.title || ' ' || replace(c.name, '_', ' ') || ' ' || c.description, ' '
            )
            FROM management.data_columns AS c WHERE c.table_id = t.id
        )), 'C')
    """
)


def _describe_tables(
    session: Session, run_id: UUID, counts: dict[str, dict[int, int]]
) -> dict[str, SeededTable]:
    described: dict[str, SeededTable] = {}
    for table in TABLES:
        stored = DataTable(
            name=table.name,
            title=table.title,
            description=table.description,
            visibility=table.visibility,
            created_by_run_id=run_id,
            created_at=FIRST_BULLETIN,
            updated_at=FIRST_BULLETIN,
        )
        session.add(stored)
        session.flush()
        columns: dict[str, UUID] = {}
        for ordinal, column in enumerate(table.columns, start=1):
            key = None
            if column.refers_to is not None:
                key = next(iter(described[column.refers_to].columns.values()))
            stored_column = DataColumn(
                table_id=stored.id,
                name=column.name,
                title=column.title,
                description=column.description,
                json_type=column.json_type,
                format=column.format,
                sql_type=column.sql_type,
                nullable=not column.is_key,
                is_primary_key=column.is_key,
                references_column_id=key,
                ordinal=ordinal,
                created_by_run_id=run_id,
            )
            session.add(stored_column)
            session.flush()
            columns[column.name] = stored_column.id
        described[table.name] = SeededTable(stored.id, columns, sum(counts[table.name].values()))
    session.execute(_INDEX_FOR_SEARCH)
    return described


# --- What the runs did ---------------------------------------------------------------------


@dataclass(frozen=True)
class _Correction:
    row_id: int
    before: str
    after: str


def _correct_a_rate(agent: Engine, run_id: UUID) -> _Correction:
    """Correct one rate, as the second bulletin asked."""
    with agent.begin() as connection:
        row = connection.execute(
            text(
                "SELECT _row_id, kes_per_unit FROM data.exchange_rates"
                " WHERE currency = :currency AND observation_date = :observation_date"
            ),
            CORRECTED_RATE,
        ).one()
        corrected = row.kes_per_unit + Decimal("0.0800")
        connection.execute(
            text("UPDATE data.exchange_rates SET kes_per_unit = :rate WHERE _row_id = :id"),
            {"rate": corrected, "id": row[0]},
        )
    return _Correction(row[0], str(row.kes_per_unit), str(corrected))


def _add_history(
    session: Session,
    runs: dict[int, UUID],
    tables: dict[str, SeededTable],
    counts: dict[str, dict[int, int]],
    decided_by: UUID,
    corrected: _Correction,
) -> None:
    """Add the operations, journal, log and summary of each run."""
    first = _History(session, runs[146], FIRST_BULLETIN)
    second = _History(session, runs[147], SECOND_BULLETIN)
    for position, table in enumerate(TABLES):
        at = FIRST_BULLETIN + timedelta(seconds=position)  # undone in the opposite order
        operation = first.operation(
            "create_table",
            {"table_id": str(tables[table.name].id)},
            preview=_creation_preview(table),
            decided_by=decided_by,
            applied_at=at,
        )
        first.structure(table, tables[table.name].id, operation, at)
    for history, number in ((first, 146), (second, 147)):
        history.event("status", {"status": "running"})
        history.event("message", {"text": "I'll read the bulletin and store its figures."})
        for table in TABLES:
            if stored := counts[table.name][number]:
                history.stored(table, tables[table.name].id, stored)
    second.correction(tables["exchange_rates"].id, corrected, decided_by)
    for history in (first, second):
        history.finish(created=history is first)


def _creation_preview(table: _Table) -> dict[str, Any]:
    return {
        "table": table.name,
        "table_id": None,
        "table_title": table.title,
        "change": "create_table",
        "ddl": f'CREATE TABLE "data"."{table.name}" (...)',
        "after": _render(table),
        "columns": [column.name for column in table.columns],
        "reason": f"The bulletin has {table.title.lower()}, and there was no table for them.",
        "section": SECTIONS[table.section - 1],
    }


def _render(table: _Table) -> dict[str, Any]:
    properties: dict[str, Any] = {}
    for column in table.columns:
        rendered = {
            "type": column.json_type,
            "title": column.title,
            "description": column.description,
            "x-nullable": not column.is_key,
        }
        if column.format:
            rendered["format"] = column.format
        if column.is_key:
            rendered["x-primary-key"] = True
        if column.refers_to:
            rendered["x-references"] = {"table": column.refers_to, "column": "code"}
        if "(" in column.sql_type:
            rendered["x-sql-type"] = column.sql_type
        properties[column.name] = rendered
    return {
        "name": table.name,
        "title": table.title,
        "description": table.description,
        "type": "array",
        "items": {"type": "object", "properties": properties},
    }


class _History:
    """Writes what one run did, in order."""

    def __init__(self, session: Session, run_id: UUID, at: datetime) -> None:
        self.session, self.run_id, self.at = session, run_id, at
        self.operations = self.events = 0
        self.tables: dict[UUID, dict[str, Any]] = {}
        self.revisions = {"applied": 0, "rejected": 0, "timed_out": 0}

    def event(self, type: Any, payload: dict[str, Any]) -> None:
        self.events += 1
        self.session.add(
            RunEvent(
                run_id=self.run_id,
                seq=self.events,
                type=type,
                payload=payload,
                created_at=self.at + timedelta(seconds=5 * self.events),
            )
        )

    def operation(
        self,
        kind: Any,
        result: dict[str, Any],
        *,
        preview: dict[str, Any] | None = None,
        decided_by: UUID | None = None,
        applied_at: datetime | None = None,
    ) -> UUID:
        self.operations += 1
        operation = Operation(
            run_id=self.run_id,
            seq=self.operations,
            tool_call_id=f"call_{self.operations}",
            kind=kind,
            args={},
            args_digest="",
            preview=preview,
            status="applied",
            decided_by=decided_by,
            decided_at=self.at if decided_by else None,
            result=result,
            created_at=self.at,
            applied_at=applied_at or self.at + STORED_AFTER,
        )
        self.session.add(operation)
        self.session.flush()
        return operation.id

    def _entry(self, table: _Table, table_id: UUID) -> dict[str, Any]:
        return self.tables.setdefault(
            table_id,
            {
                "table_id": str(table_id),
                "title": table.title,
                "change": None,
                "columns": [],
                "inserted": 0,
                "updated": 0,
                "deleted": 0,
                "already_stored": 0,
            },
        )

    def structure(self, table: _Table, table_id: UUID, operation_id: UUID, at: datetime) -> None:
        self._entry(table, table_id)["change"] = "created"
        path = f"/properties/{table.name}"
        self.session.add(
            SchemaChange(
                run_id=self.run_id,
                operation_id=operation_id,
                table_id=table_id,
                change="create_table",
                patch=[{"op": "add", "path": path, "value": _render(table)}],
                inverse_patch=[{"op": "remove", "path": path}],
                ddl=f'CREATE TABLE "data"."{table.name}" (...)',
                inverse_ddl=f'DROP TABLE "data"."{table.name}"',
                applied_at=at,
            )
        )

    def stored(self, table: _Table, table_id: UUID, count: int) -> None:
        self._entry(table, table_id)["inserted"] = count
        result = {"table_id": str(table_id), "inserted": count, "already_stored": 0}
        self.operation("insert_rows", result)
        section = SECTIONS[table.section - 1]
        self.event(
            "values",
            {
                "table": table.name,
                "section": section["index"],
                "section_title": section["title"],
                "pages": section["pages"],
                "new": count,
                "already_stored": 0,
                "revision_candidates": 0,
            },
        )

    def correction(self, table_id: UUID, corrected: _Correction, decided_by: UUID) -> None:
        [table] = [t for t in TABLES if t.name == "exchange_rates"]
        self._entry(table, table_id)["updated"] = 1
        self.revisions["applied"] = 1
        preview = {
            "table": table.name,
            "table_id": str(table_id),
            "table_title": table.title,
            "change": "update_rows",
            "filters": [
                {"column": name, "op": "=", "value": value}
                for name, value in CORRECTED_RATE.items()
            ],
            "values": {"kes_per_unit": corrected.after},
            "revision": True,
            "count": 1,
            "sample": [
                {
                    "row_id": corrected.row_id,
                    "key": CORRECTED_RATE,
                    "before": {"kes_per_unit": corrected.before},
                    "after": {"kes_per_unit": corrected.after},
                }
            ],
            "reason": "The new bulletin corrects the rate of 11 December.",
            "section": SECTIONS[0],
        }
        operation_id = self.operation(
            "update_rows",
            {"table_id": str(table_id), "updated": 1},
            preview=preview,
            decided_by=decided_by,
        )
        self.session.add(
            RowChange(
                run_id=self.run_id,
                operation_id=operation_id,
                table_id=table_id,
                row_id=corrected.row_id,
                kind="update",
                is_revision=True,
                source_section=1,
                before={"kes_per_unit": corrected.before},
                after={"kes_per_unit": corrected.after},
                changed_at=self.at + timedelta(minutes=2),
            )
        )

    def finish(self, *, created: bool) -> None:
        said = "Set up four tables and filled them." if created else "Stored this week's figures."
        self.event("message", {"text": said})
        summary = {
            "source_unchanged": False,
            "tables": sorted(self.tables.values(), key=lambda entry: str(entry["title"])),
            "revisions": self.revisions,
            "declined": [],
        }
        self.event("summary", summary)
        self.event("status", {"status": "completed"})
        run = self.session.get_one(Run, self.run_id)
        run.summary = summary
