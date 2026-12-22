"""Reading and writing the schema description, rendering it, and checking it for drift (§4.4).

`management.data_tables` and `data_columns` are the schema description. The agent
sees it rendered as JSON Schema with Fumbo's `x-` keywords, or, once it outgrows
the context budget, as a list of tables it can describe one at a time.
"""

import json
from collections.abc import Mapping
from typing import Any
from uuid import UUID

import jsonpatch
from sqlalchemy import Connection, func, insert, select, text, update

from crud.ddl import default_sql_type
from database import ManagementTables
from runtime import Work
from schema.description import ColumnSchema, Reference, Schema, TableSchema
from schema.operations import ColumnSpec

SYSTEM_COLUMNS = ("_row_id", "_run_id", "_source_section", "_inserted_at")

_POSTGRES_SPELLINGS = {
    "TEXT": "text",
    "DATE": "date",
    "TIMESTAMPTZ": "timestamp with time zone",
    "TIME": "time without time zone",
    "UUID": "uuid",
    "NUMERIC": "numeric",
    "REAL": "real",
    "DOUBLE PRECISION": "double precision",
    "SMALLINT": "smallint",
    "INTEGER": "integer",
    "BIGINT": "bigint",
    "BOOLEAN": "boolean",
    "JSONB": "jsonb",
}

COMPACT_NOTE = (
    "The schema is too large to show in full. Call describe_table with a table's name "
    "to see its columns."
)


# --- Reading -------------------------------------------------------------------------------


def load_schema(connection: Connection, tables: ManagementTables) -> dict[str, TableSchema]:
    """Read every live data table and its live columns, in column order.

    Args:
        connection: A connection as `fumbo_agent`, ideally inside the transaction
            that will act on what it reads.
        tables: The reflected management tables.

    Returns:
        The live tables by name.
    """
    data_tables, data_columns = tables.data_tables, tables.data_columns
    target_column = data_columns.alias("target_column")
    target_table = data_tables.alias("target_table")
    table_rows = connection.execute(
        select(
            data_tables.c.id, data_tables.c.name, data_tables.c.title, data_tables.c.description
        ).where(data_tables.c.removed_at.is_(None))
    ).all()
    column_rows = connection.execute(
        select(
            data_columns,
            target_table.c.name.label("ref_table"),
            target_column.c.name.label("ref_column"),
        )
        .outerjoin(target_column, target_column.c.id == data_columns.c.references_column_id)
        .outerjoin(target_table, target_table.c.id == target_column.c.table_id)
        .where(data_columns.c.removed_at.is_(None))
        .order_by(data_columns.c.ordinal)
    ).all()
    columns: dict[UUID, list[ColumnSchema]] = {}
    for row in column_rows:
        columns.setdefault(row.table_id, []).append(
            ColumnSchema(
                id=row.id,
                name=row.name,
                title=row.title,
                description=row.description,
                json_type=row.json_type,
                format=row.format,
                sql_type=row.sql_type,
                nullable=row.nullable,
                is_primary_key=row.is_primary_key,
                references=Reference(row.ref_table, row.ref_column) if row.ref_table else None,
            )
        )
    return {
        row.name: TableSchema(
            id=row.id,
            name=row.name,
            title=row.title,
            description=row.description,
            columns=tuple(columns.get(row.id, [])),
        )
        for row in table_rows
    }


# --- Rendering -----------------------------------------------------------------------------


def render_table(table: TableSchema) -> dict[str, Any]:
    """Render one table as JSON Schema: an array of row objects, with `x-` keywords."""
    properties: dict[str, Any] = {}
    for column in table.columns:
        rendered: dict[str, Any] = {"type": column.json_type}
        if column.format:
            rendered["format"] = column.format
        rendered |= {
            "title": column.title,
            "description": column.description,
            "x-nullable": column.nullable,
        }
        if column.is_primary_key:
            rendered["x-primary-key"] = True
        if column.references is not None:
            rendered["x-references"] = {
                "table": column.references.table,
                "column": column.references.column,
            }
        if column.sql_type != default_sql_type(column.json_type, column.format):
            rendered["x-sql-type"] = column.sql_type
        properties[column.name] = rendered
    return {
        "name": table.name,
        "title": table.title,
        "description": table.description,
        "type": "array",
        "items": {"type": "object", "properties": properties},
    }


def render_json_schema(schema: Schema) -> dict[str, Any]:
    """Render the whole schema description as JSON Schema, tables in name order."""
    return {"properties": {name: render_table(schema[name]) for name in sorted(schema)}}


def describe_table(schema: Schema, name: str) -> dict[str, Any]:
    """Render one table, for the `describe_table` tool.

    Raises:
        LookupError: If there's no live table called `name`.
    """
    if name not in schema:
        raise LookupError(f"There's no table {name}.")
    return render_table(schema[name])


def schema_view(schema: Schema, *, budget_chars: int) -> dict[str, Any]:
    """Return what the agent is shown of the schema: all of it, or a list past the budget.

    Args:
        schema: The live schema description.
        budget_chars: The most characters of JSON the full schema may take.

    Returns:
        `{"mode": "full", "schema": ...}`, or `{"mode": "compact", "tables": [...],
        "note": ...}` listing each table's name, title and description.
    """
    full = render_json_schema(schema)
    if len(json.dumps(full)) <= budget_chars:
        return {"mode": "full", "schema": full}
    return {
        "mode": "compact",
        "tables": [
            {"name": t.name, "title": t.title, "description": t.description}
            for t in sorted(schema.values(), key=lambda t: t.name)
        ],
        "note": COMPACT_NOTE,
    }


# --- Writing -------------------------------------------------------------------------------


def save_table(
    work: Work, run_id: UUID, before: TableSchema | None, after: TableSchema | None
) -> tuple[UUID, dict[str, UUID]]:
    """Write one table's change to the schema description and refresh its search vector.

    Columns are matched by id, so a rename updates the column rather than replacing
    it, and references (stored by column id) follow renames on their own.

    Args:
        work: The unit of work the structure change runs in.
        run_id: The run making the change.
        before: The table before the change, or `None` if it's new.
        after: The table after the change, or `None` if it's removed.

    Returns:
        The table's id, and the ids of its live columns by name.
    """
    data_tables, data_columns = work.tables.data_tables, work.tables.data_columns
    connection = work.connection
    if before is None:
        assert after is not None  # noqa: S101 - a change always has a side
        visibility = connection.scalar(select(work.tables.system_settings.c.new_table_visibility))
        table_id: UUID = connection.scalar(
            insert(data_tables)
            .values(
                name=after.name,
                title=after.title,
                description=after.description,
                visibility=visibility,
                created_by_run_id=run_id,
            )
            .returning(data_tables.c.id)
        )
    else:
        assert before.id is not None  # noqa: S101 - loaded tables have ids
        table_id = before.id
    if after is None:
        connection.execute(
            update(data_tables)
            .where(data_tables.c.id == table_id)
            .values(removed_at=work.changed_at)
        )
        connection.execute(
            update(data_columns)
            .where(data_columns.c.table_id == table_id, data_columns.c.removed_at.is_(None))
            .values(removed_at=work.changed_at)
        )
        return table_id, {}
    if before is not None:
        connection.execute(
            update(data_tables)
            .where(data_tables.c.id == table_id)
            .values(
                name=after.name,
                title=after.title,
                description=after.description,
                updated_at=func.now(),
            )
        )
    kept = {c.id for c in after.columns if c.id is not None}
    for column in before.columns if before else ():
        if column.id not in kept:
            connection.execute(
                update(data_columns)
                .where(data_columns.c.id == column.id)
                .values(removed_at=work.changed_at)
            )
    next_ordinal = (
        connection.scalar(
            select(func.coalesce(func.max(data_columns.c.ordinal), 0)).where(
                data_columns.c.table_id == table_id
            )
        )
        or 0
    ) + 1
    ids: dict[str, UUID] = {}
    for column in after.columns:
        values = {
            "name": column.name,
            "title": column.title,
            "description": column.description,
            "json_type": column.json_type,
            "format": column.format,
            "sql_type": column.sql_type,
            "nullable": column.nullable,
            "is_primary_key": column.is_primary_key,
            "references_column_id": _column_id(work, column.references),
        }
        if column.id is None:
            ids[column.name] = connection.scalar(
                insert(data_columns)
                .values(
                    table_id=table_id,
                    ordinal=next_ordinal,
                    created_by_run_id=run_id,
                    **values,
                )
                .returning(data_columns.c.id)
            )
            next_ordinal += 1
        else:
            connection.execute(
                update(data_columns).where(data_columns.c.id == column.id).values(**values)
            )
            ids[column.name] = column.id
    _refresh_search_vector(work, table_id)
    return table_id, ids


def restore_description(
    work: Work,
    change: str,
    table_id: UUID,
    column_id: UUID | None,
    inverse_patch: list[dict[str, Any]],
) -> None:
    """Put the schema description back as it was before one structure change.

    Tables and columns keep their ids, so whatever refers to them, such as a
    dashboard, finds them again.

    Args:
        work: The unit of work that undoes the change.
        change: The change undone: `create_table`, `change_column` and so on.
        table_id: The table it changed.
        column_id: The column it changed, if it was a change to one column.
        inverse_patch: The journaled patch from the description after the change to
            the one before.
    """
    data_tables, data_columns = work.tables.data_tables, work.tables.data_columns
    connection = work.connection
    the_table, the_column = data_tables.c.id == table_id, data_columns.c.id == column_id
    match change:
        case "create_table":
            connection.execute(
                update(data_tables).where(the_table).values(removed_at=work.changed_at)
            )
            connection.execute(
                update(data_columns)
                .where(data_columns.c.table_id == table_id, data_columns.c.removed_at.is_(None))
                .values(removed_at=work.changed_at)
            )
        case "remove_table":
            # Its last columns were removed at the same moment as the table itself.
            removed_at = connection.scalar(select(data_tables.c.removed_at).where(the_table))
            connection.execute(
                update(data_columns)
                .where(data_columns.c.table_id == table_id, data_columns.c.removed_at == removed_at)
                .values(removed_at=None)
            )
            connection.execute(update(data_tables).where(the_table).values(removed_at=None))
        case "add_column":
            connection.execute(
                update(data_columns).where(the_column).values(removed_at=work.changed_at)
            )
        case "remove_column":
            connection.execute(update(data_columns).where(the_column).values(removed_at=None))
        case "change_table" | "change_column":
            _restore_wording(work, table_id, column_id, inverse_patch)
    _refresh_search_vector(work, table_id)


def _restore_wording(
    work: Work, table_id: UUID, column_id: UUID | None, inverse_patch: list[dict[str, Any]]
) -> None:
    """Restore a changed table or column from the description the inverse patch gives.

    A rename's patch also changes the references of other tables. Those are stored by
    id and need nothing, and the other tables may be gone, so only the part about the
    changed table or column itself is applied.
    """
    schema = load_schema(work.connection, work.tables)
    now = next(t for t in schema.values() if t.id == table_id)
    data_tables, data_columns = work.tables.data_tables, work.tables.data_columns
    tables = {now.name: render_table(now)}
    if column_id is None:
        name, table = _before(tables, now.name, inverse_patch, "/properties/")
        work.connection.execute(
            update(data_tables)
            .where(data_tables.c.id == table_id)
            .values(
                name=name,
                title=table["title"],
                description=table["description"],
                updated_at=func.now(),
            )
        )
        return
    column = next(c.name for c in now.columns if c.id == column_id)
    columns = tables[now.name]["items"]["properties"]
    name, rendered = _before(
        columns, column, inverse_patch, f"/properties/{now.name}/items/properties/"
    )
    spec = ColumnSpec.model_validate(rendered)
    named = spec.references
    reference = Reference(named.table, named.column) if named is not None else None
    work.connection.execute(
        update(data_columns)
        .where(data_columns.c.id == column_id)
        .values(
            name=name,
            title=spec.title,
            description=spec.description,
            json_type=spec.type,
            format=spec.format,
            sql_type=spec.sql_type or default_sql_type(spec.type, spec.format),
            nullable=spec.nullable and not spec.primary_key,
            is_primary_key=spec.primary_key,
            references_column_id=_column_id(work, reference),
        )
    )


def _before(
    things: Mapping[str, Any], name: str, inverse_patch: list[dict[str, Any]], under: str
) -> tuple[str, dict[str, Any]]:
    """Return a table's or column's name and description before a change.

    Args:
        things: The tables, or a table's columns, as they are now.
        name: The changed one's name now.
        inverse_patch: The journaled patch.
        under: The path in the patch that the things are at.
    """
    given = {
        step[end].removeprefix(under).split("/")[0]
        for step in inverse_patch
        for end in ("path", "from")
        if step.get(end, "").startswith(under)
        and (step["op"] in ("add", "move") and "/" not in step[end].removeprefix(under))
    }
    before = next(iter(given - {name}), name)  # another name only if the change renamed it
    own = [
        {
            end: step[end].removeprefix(under.rstrip("/")) if end in ("path", "from") else step[end]
            for end in step
        }
        for step in inverse_patch
        if step["path"].startswith(under)
        and step["path"].removeprefix(under).split("/")[0] in (name, before)
    ]
    result = jsonpatch.apply_patch({name: things[name]}, own)
    return before, result[before]


def _column_id(work: Work, reference: Reference | None) -> UUID | None:
    if reference is None:
        return None
    data_tables, data_columns = work.tables.data_tables, work.tables.data_columns
    column_id: UUID | None = work.connection.scalar(
        select(data_columns.c.id)
        .join(data_tables, data_tables.c.id == data_columns.c.table_id)
        .where(
            data_tables.c.name == reference.table,
            data_tables.c.removed_at.is_(None),
            data_columns.c.name == reference.column,
            data_columns.c.removed_at.is_(None),
        )
    )
    return column_id


_SEARCH_VECTOR_SQL = text(
    """
    UPDATE management.data_tables AS t SET search_vector =
        setweight(to_tsvector('english', t.title), 'A')
        || setweight(to_tsvector('english', replace(t.name, '_', ' ')), 'A')
        || setweight(to_tsvector('english', t.description), 'B')
        || setweight(to_tsvector('english', coalesce((
            SELECT string_agg(
                c.title || ' ' || replace(c.name, '_', ' ') || ' ' || c.description, ' '
            )
            FROM management.data_columns AS c
            WHERE c.table_id = t.id AND c.removed_at IS NULL
        ), '')), 'C')
    WHERE t.id = :table_id
    """
)


def _refresh_search_vector(work: Work, table_id: UUID) -> None:
    """Index the table's title, name and description, and its columns', for catalogue search."""
    work.connection.execute(_SEARCH_VECTOR_SQL, {"table_id": table_id})


# --- Drift ---------------------------------------------------------------------------------

_LIVE_COLUMNS_SQL = text(
    """
    SELECT c.relname AS table_name, a.attname AS column_name,
           format_type(a.atttypid, a.atttypmod) AS sql_type, a.attnotnull AS not_null
    FROM pg_catalog.pg_attribute AS a
    JOIN pg_catalog.pg_class AS c ON c.oid = a.attrelid
    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
    WHERE n.nspname = 'data' AND c.relkind IN ('r', 'p') AND a.attnum > 0 AND NOT a.attisdropped
    """
)


def postgres_spelling(sql_type: str) -> str:
    """Return how PostgreSQL's `format_type` spells a canonical type: `TIMESTAMPTZ` → ..."""
    family, _, size = sql_type.partition("(")
    if family == "NUMERIC" and size:
        precision, _, scale = size.rstrip(")").partition(",")
        return f"numeric({precision},{scale or 0})"
    if family == "VARCHAR":
        return f"character varying({size.rstrip(')')})"
    return _POSTGRES_SPELLINGS[sql_type]


def find_drift(connection: Connection, tables: ManagementTables) -> list[str]:
    """Compare the `data` schema in the database with the schema description.

    Returns:
        One sentence per difference, sorted; empty when they agree. Differences are
        tables or columns on one side only, types, nullability, and missing system
        columns.
    """
    described = load_schema(connection, tables)
    live: dict[str, dict[str, tuple[str, bool]]] = {}
    for row in connection.execute(_LIVE_COLUMNS_SQL):
        live.setdefault(row.table_name, {})[row.column_name] = (row.sql_type, row.not_null)
    differences: list[str] = []
    for name in live.keys() - described.keys():
        differences.append(f"data.{name} is in the database but not in the schema description.")
    for name in described.keys() - live.keys():
        differences.append(f"data.{name} is in the schema description but not in the database.")
    for name in live.keys() & described.keys():
        differences += _table_drift(name, live[name], described[name])
    return sorted(differences)


def _table_drift(name: str, live: dict[str, tuple[str, bool]], described: TableSchema) -> list[str]:
    differences = [
        f"data.{name} is missing its system column {column}."
        for column in SYSTEM_COLUMNS
        if column not in live
    ]
    data_columns = {c: v for c, v in live.items() if c not in SYSTEM_COLUMNS}
    expected = {c.name: c for c in described.columns}
    for column in data_columns.keys() - expected.keys():
        differences.append(
            f"data.{name}.{column} is in the database but not in the schema description."
        )
    for column in expected.keys() - data_columns.keys():
        differences.append(
            f"data.{name}.{column} is in the schema description but not in the database."
        )
    for column in data_columns.keys() & expected.keys():
        live_type, not_null = data_columns[column]
        wanted = expected[column]
        wanted_type = postgres_spelling(wanted.sql_type)
        if live_type != wanted_type:
            differences.append(
                f"data.{name}.{column} is {live_type} in the database "
                f"but {wanted_type} in the schema description."
            )
        if not_null == wanted.nullable:
            live_rule = "doesn't allow" if not_null else "allows"
            differences.append(
                f"data.{name}.{column} {live_rule} nulls in the database, "
                "unlike the schema description."
            )
    return differences
