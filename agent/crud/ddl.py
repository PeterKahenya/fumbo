"""Structure operations → DDL, its inverse, and the schema description after it (§4.3).

Pure: nothing here touches a database. `plan_change` checks an operation against the
schema description as it is *before* the change, then returns the statements to
run, the statements that undo them, and the description afterwards. Every
identifier goes through `psycopg.sql.Identifier` and every text through
`sql.Literal`; types come from a fixed map or the `x-sql-type` allow-list.
"""

import hashlib
from dataclasses import dataclass, replace

from psycopg import sql

from schema.description import ColumnSchema, Reference, Schema, TableSchema
from schema.operations import (
    AddColumn,
    ColumnSpec,
    CreateTable,
    Operation,
    RemoveColumn,
    RemoveTable,
    RenameColumn,
    RenameTable,
    ReplaceColumn,
    ReplaceTableField,
    column_of,
    table_of,
)

DATA = "data"
ARCHIVE = "data_archive"
MAX_IDENTIFIER_CHARS = 63  # PostgreSQL truncates longer names, which could collide

_TYPE_MAP: dict[tuple[str, str | None], str] = {
    ("string", None): "TEXT",
    ("string", "date"): "DATE",
    ("string", "date-time"): "TIMESTAMPTZ",
    ("string", "time"): "TIME",
    ("string", "uuid"): "UUID",
    ("number", None): "NUMERIC",
    ("integer", None): "BIGINT",
    ("boolean", None): "BOOLEAN",
    ("object", None): "JSONB",
    ("array", None): "JSONB",
}

_SYSTEM_COLUMNS = sql.SQL(
    '"_row_id" BIGINT GENERATED ALWAYS AS IDENTITY (SEQUENCE NAME {}), '
    'CONSTRAINT {} UNIQUE ("_row_id"), '
    '"_run_id" UUID NOT NULL REFERENCES "management"."runs" ("id"), '
    '"_source_section" INTEGER, '
    '"_inserted_at" TIMESTAMPTZ NOT NULL DEFAULT now()'
)


class StructureError(ValueError):
    """A structure change can't be made. The message, in plain words, goes to the model."""


@dataclass(frozen=True)
class PlannedChange:
    """What a structure operation will do, and how to undo it."""

    change: str
    """The tool: `create_table`, `change_table`, `remove_table`, `add_column`, ..."""
    table: str
    """The table changed, by its name after the change (or before, if removed)."""
    column: str | None
    """The column changed, by its name after the change, if the change is to one column."""
    after: Schema
    statements: list[sql.Composed]
    inverse: list[sql.Composed]
    """Undoes `statements` when run in order, using the archive copy if there is one."""
    archive_ref: str | None
    """The `data_archive` table holding removed or converted data, as `data_archive.name`."""


def default_sql_type(json_type: str, format_: str | None) -> str:
    """Return the PostgreSQL type for a JSON type and format: `string` + `date` is `DATE`."""
    return _TYPE_MAP.get((json_type, format_)) or _TYPE_MAP[(json_type, None)]


def object_name(*parts: str) -> str:
    """Name a constraint, index or sequence from its parts, such as `rates.currency.idx`.

    Tables and columns can't have a dot in their name, so different parts never give the
    same name. One over 63 characters is shortened, and ends in a hash.
    """
    name = ".".join(parts)
    if len(name) <= MAX_IDENTIFIER_CHARS:
        return name
    digest = hashlib.sha256(name.encode()).hexdigest()[:8]
    return f"{name[: MAX_IDENTIFIER_CHARS - 9]}_{digest}"


def plan_change(before: Schema, operation: Operation, *, archive_name: str) -> PlannedChange:
    """Check an operation against the live schema description and plan its DDL.

    Args:
        before: The schema description before the change, read inside the same
            transaction that will run the change.
        operation: The validated operation.
        archive_name: A fresh table name in `data_archive`, used if the change
            archives data.

    Returns:
        The DDL, its inverse and the schema description afterwards.

    Raises:
        StructureError: If the operation conflicts with the schema: a table that
            already exists or doesn't, a reference to a column that isn't another
            table's whole primary key, or a change that would leave a table without one.
    """
    match operation:
        case CreateTable():
            return _create_table(before, operation)
        case ReplaceTableField():
            return _replace_table_field(before, operation)
        case RenameTable():
            return _rename_table(before, operation)
        case RemoveTable():
            return _remove_table(before, operation, archive_name)
        case AddColumn():
            return _add_column(before, operation)
        case ReplaceColumn():
            return _replace_column(before, operation, archive_name)
        case RenameColumn():
            return _rename_column(before, operation)
        case RemoveColumn():
            return _remove_column(before, operation, archive_name)


# --- Shared pieces -------------------------------------------------------------------------


def _table(schema: Schema, name: str) -> TableSchema:
    table = schema.get(name)
    if table is None:
        raise StructureError(f"There's no table {name}.")
    return table


def _column(table: TableSchema, name: str) -> ColumnSchema:
    column = table.column(name)
    if column is None:
        raise StructureError(f"The table {table.name} has no column {name}.")
    return column


def _ident(*names: str) -> sql.Identifier:
    return sql.Identifier(*names)


def _data(table: str) -> sql.Identifier:
    return sql.Identifier(DATA, table)


def _column_from_spec(name: str, spec: ColumnSpec, schema: Schema) -> ColumnSchema:
    reference = None
    if spec.references is not None:
        reference = Reference(spec.references.table, spec.references.column)
    column = ColumnSchema(
        name=name,
        title=spec.title,
        description=spec.description,
        json_type=spec.type,
        format=spec.format,
        sql_type=spec.sql_type or default_sql_type(spec.type, spec.format),
        nullable=spec.nullable and not spec.primary_key,
        is_primary_key=spec.primary_key,
        references=reference,
    )
    _check_reference(column, schema)
    return column


def _check_reference(column: ColumnSchema, schema: Schema) -> None:
    """Refuse a reference unless it names another table's one-column key, of the same type."""
    if column.references is None:
        return
    target = schema.get(column.references.table)
    if target is None:
        raise StructureError(f"The reference names no table {column.references.table}.")
    if target.primary_key != [column.references.column]:
        raise StructureError(
            f"A reference must name a table's whole primary key: "
            f"{target.name}'s primary key is {', '.join(target.primary_key)}."
        )
    target_column = _column(target, column.references.column)
    if target_column.sql_type != column.sql_type:
        raise StructureError(
            f"{column.name} is {column.sql_type} but {target.name}.{target_column.name} "
            f"is {target_column.sql_type}; a reference needs the same type."
        )


def _referrers(schema: Schema, table: str, column: str | None = None) -> list[str]:
    """Return the other tables with a column referring to `table` (or to one of its columns)."""
    return sorted(
        other.name
        for other in schema.values()
        if other.name != table
        and any(
            c.references is not None
            and c.references.table == table
            and (column is None or c.references.column == column)
            for c in other.columns
        )
    )


def _column_type(column: ColumnSchema) -> sql.Composable:
    return sql.SQL(column.sql_type)


def _column_definition(column: ColumnSchema) -> sql.Composed:
    not_null = sql.SQL(" NOT NULL") if not column.nullable else sql.SQL("")
    return sql.SQL("{} {}{}").format(_ident(column.name), _column_type(column), not_null)


def _comment_table(table: str, text: str) -> sql.Composed:
    return sql.SQL("COMMENT ON TABLE {} IS {}").format(_data(table), sql.Literal(text))


def _comment_column(table: str, column: str, text: str) -> sql.Composed:
    return sql.SQL("COMMENT ON COLUMN {} IS {}").format(
        sql.Identifier(DATA, table, column), sql.Literal(text)
    )


def _add_primary_key(table: str, columns: list[str]) -> sql.Composed:
    return sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} PRIMARY KEY ({})").format(
        _data(table),
        _ident(object_name(table, "pkey")),
        sql.SQL(", ").join(map(_ident, columns)),
    )


def _drop_primary_key(table: str) -> sql.Composed:
    return sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
        _data(table), _ident(object_name(table, "pkey"))
    )


def _add_reference(table: str, column: ColumnSchema) -> list[sql.Composed]:
    assert column.references is not None  # noqa: S101 - callers check
    return [
        sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} FOREIGN KEY ({}) REFERENCES {} ({})").format(
            _data(table),
            _ident(object_name(table, column.name, "fkey")),
            _ident(column.name),
            _data(column.references.table),
            _ident(column.references.column),
        ),
        _reference_index(table, column.name),
    ]


def _reference_index(table: str, column: str) -> sql.Composed:
    return sql.SQL("CREATE INDEX {} ON {} ({})").format(
        _ident(object_name(table, column, "idx")), _data(table), _ident(column)
    )


def _drop_reference(table: str, column: str) -> list[sql.Composed]:
    return [
        sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
            _data(table), _ident(object_name(table, column, "fkey"))
        ),
        sql.SQL("DROP INDEX {}").format(sql.Identifier(DATA, object_name(table, column, "idx"))),
    ]


def _archive_column(table: str, column: str, archive_name: str) -> sql.Composed:
    return sql.SQL('CREATE TABLE {} AS SELECT "_row_id", {} FROM {}').format(
        sql.Identifier(ARCHIVE, archive_name), _ident(column), _data(table)
    )


def _restore_column(table: str, column: str, archive_name: str) -> sql.Composed:
    return sql.SQL(
        'UPDATE {} SET {} = "a".{} FROM {} AS "a" WHERE {}."_row_id" = "a"."_row_id"'
    ).format(
        _data(table),
        _ident(column),
        _ident(column),
        sql.Identifier(ARCHIVE, archive_name),
        _data(table),
    )


def _with_table(schema: Schema, table: TableSchema, *, old_name: str | None = None) -> Schema:
    after = {name: t for name, t in schema.items() if name != (old_name or table.name)}
    after[table.name] = table
    return after


# --- Tables --------------------------------------------------------------------------------


def _create_table(before: Schema, operation: CreateTable) -> PlannedChange:
    spec = operation.value
    if spec.name in before:
        raise StructureError(f"The table {spec.name} already exists; change it instead.")
    columns = tuple(
        _column_from_spec(name, column, before) for name, column in spec.items.properties.items()
    )
    table = TableSchema(
        name=spec.name, title=spec.title, description=spec.description, columns=columns
    )
    parts: list[sql.Composable] = [_column_definition(c) for c in columns]
    parts.append(
        _SYSTEM_COLUMNS.format(
            sql.Identifier(DATA, object_name(table.name, "_row_id", "seq")),
            _ident(object_name(table.name, "_row_id", "key")),
        )
    )
    parts.append(
        sql.SQL("CONSTRAINT {} PRIMARY KEY ({})").format(
            _ident(object_name(table.name, "pkey")),
            sql.SQL(", ").join(map(_ident, table.primary_key)),
        )
    )
    for column in columns:
        if column.references is not None:
            parts.append(
                sql.SQL("CONSTRAINT {} FOREIGN KEY ({}) REFERENCES {} ({})").format(
                    _ident(object_name(table.name, column.name, "fkey")),
                    _ident(column.name),
                    _data(column.references.table),
                    _ident(column.references.column),
                )
            )
    statements = [
        sql.SQL("CREATE TABLE {} ({})").format(_data(table.name), sql.SQL(", ").join(parts)),
        sql.SQL('CREATE INDEX {} ON {} ("_run_id")').format(
            _ident(object_name(table.name, "_run_id", "idx")), _data(table.name)
        ),
    ]
    statements += [
        _reference_index(table.name, c.name) for c in columns if c.references is not None
    ]
    statements.append(_comment_table(table.name, table.description))
    statements += [_comment_column(table.name, c.name, c.description) for c in columns]
    return PlannedChange(
        change="create_table",
        table=table.name,
        column=None,
        after=_with_table(before, table),
        statements=statements,
        inverse=[sql.SQL("DROP TABLE {}").format(_data(table.name))],
        archive_ref=None,
    )


def _replace_table_field(before: Schema, operation: ReplaceTableField) -> PlannedChange:
    table = _table(before, operation.table)
    if operation.field == "title":
        after_table = replace(table, title=operation.value)
        statements: list[sql.Composed] = []
        inverse: list[sql.Composed] = []
    else:
        after_table = replace(table, description=operation.value)
        statements = [_comment_table(table.name, operation.value)]
        inverse = [_comment_table(table.name, table.description)]
    return PlannedChange(
        change="change_table",
        table=table.name,
        column=None,
        after=_with_table(before, after_table),
        statements=statements,
        inverse=inverse,
        archive_ref=None,
    )


def _rename_statements(table: TableSchema, old: str, new: str) -> list[sql.Composed]:
    """Rename a table and everything named after it, so another table can have the name."""
    statements = [sql.SQL("ALTER TABLE {} RENAME TO {}").format(_data(old), _ident(new))]
    statements += [
        sql.SQL("ALTER TABLE {} RENAME CONSTRAINT {} TO {}").format(
            _data(new), _ident(object_name(old, *parts)), _ident(object_name(new, *parts))
        )
        for parts in (("pkey",), ("_row_id", "key"))
    ]
    statements.append(
        sql.SQL("ALTER SEQUENCE {} RENAME TO {}").format(
            sql.Identifier(DATA, object_name(old, "_row_id", "seq")),
            _ident(object_name(new, "_row_id", "seq")),
        )
    )
    for column in table.columns:
        if column.references is not None:
            statements.append(
                sql.SQL("ALTER TABLE {} RENAME CONSTRAINT {} TO {}").format(
                    _data(new),
                    _ident(object_name(old, column.name, "fkey")),
                    _ident(object_name(new, column.name, "fkey")),
                )
            )
    statements.append(
        sql.SQL("ALTER INDEX {} RENAME TO {}").format(
            sql.Identifier(DATA, object_name(old, "_run_id", "idx")),
            _ident(object_name(new, "_run_id", "idx")),
        )
    )
    for column in table.columns:
        if column.references is not None:
            statements.append(
                sql.SQL("ALTER INDEX {} RENAME TO {}").format(
                    sql.Identifier(DATA, object_name(old, column.name, "idx")),
                    _ident(object_name(new, column.name, "idx")),
                )
            )
    return statements


def _rename_table(before: Schema, operation: RenameTable) -> PlannedChange:
    old, new = table_of(operation.from_), table_of(operation.path)
    table = _table(before, old)
    if new in before:
        raise StructureError(f"The table {new} already exists.")
    renamed = replace(table, name=new)
    after = dict(_with_table(before, renamed, old_name=old))
    for name, other in after.items():
        if any(c.references is not None and c.references.table == old for c in other.columns):
            after[name] = replace(
                other,
                columns=tuple(
                    replace(c, references=Reference(new, c.references.column))
                    if c.references is not None and c.references.table == old
                    else c
                    for c in other.columns
                ),
            )
    return PlannedChange(
        change="change_table",
        table=new,
        column=None,
        after=after,
        statements=_rename_statements(table, old, new),
        inverse=_rename_statements(renamed, new, old),
        archive_ref=None,
    )


def _remove_table(before: Schema, operation: RemoveTable, archive_name: str) -> PlannedChange:
    table = _table(before, operation.table)
    if referrers := _referrers(before, table.name):
        raise StructureError(
            f"The table {table.name} can't be removed while {', '.join(referrers)} refers to it."
        )
    return PlannedChange(
        change="remove_table",
        table=table.name,
        column=None,
        after={name: t for name, t in before.items() if name != table.name},
        statements=[
            *_rename_statements(table, table.name, archive_name),
            sql.SQL("ALTER TABLE {} SET SCHEMA {}").format(_data(archive_name), _ident(ARCHIVE)),
        ],
        inverse=[
            sql.SQL("ALTER TABLE {} SET SCHEMA {}").format(
                sql.Identifier(ARCHIVE, archive_name), _ident(DATA)
            ),
            *_rename_statements(table, archive_name, table.name),
        ],
        archive_ref=f"{ARCHIVE}.{archive_name}",
    )


# --- Columns -------------------------------------------------------------------------------


def _replace_column_in(table: TableSchema, old: str, new: ColumnSchema) -> TableSchema:
    return replace(table, columns=tuple(new if c.name == old else c for c in table.columns))


def _add_column(before: Schema, operation: AddColumn) -> PlannedChange:
    table = _table(before, operation.table)
    name = column_of(operation.path)
    if table.column(name) is not None:
        raise StructureError(f"The table {table.name} already has a column {name}.")
    column = _column_from_spec(name, operation.value, before)
    after_table = replace(table, columns=(*table.columns, column))
    statements = [
        sql.SQL("ALTER TABLE {} ADD COLUMN {}").format(
            _data(table.name), _column_definition(column)
        )
    ]
    inverse: list[sql.Composed] = []
    if column.is_primary_key:
        statements += [
            _drop_primary_key(table.name),
            _add_primary_key(table.name, after_table.primary_key),
        ]
    if column.references is not None:
        statements += _add_reference(table.name, column)
    statements.append(_comment_column(table.name, name, column.description))
    inverse.append(sql.SQL("ALTER TABLE {} DROP COLUMN {}").format(_data(table.name), _ident(name)))
    if column.is_primary_key:
        inverse.append(_add_primary_key(table.name, table.primary_key))
    return PlannedChange(
        change="add_column",
        table=table.name,
        column=name,
        after=_with_table(before, after_table),
        statements=statements,
        inverse=inverse,
        archive_ref=None,
    )


def _replace_column(before: Schema, operation: ReplaceColumn, archive_name: str) -> PlannedChange:
    table = _table(before, operation.table)
    name = column_of(operation.path)
    old = _column(table, name)
    new = replace(_column_from_spec(name, operation.value, before), id=old.id)
    after_table = _replace_column_in(table, name, new)
    if not after_table.primary_key:
        raise StructureError(
            f"The table {table.name} must keep a primary key; {name} is its only key column."
        )
    if old.sql_type != new.sql_type and _referrers(before, table.name, name):
        raise StructureError(
            f"{table.name}.{name} can't change type while other tables refer to it."
        )

    forward: list[sql.Composed] = []
    backward: list[sql.Composed] = []
    archive_ref = None
    target = _data(table.name)
    references_change = old.references != new.references
    key_changes = table.primary_key != after_table.primary_key

    if references_change and old.references is not None:
        forward += _drop_reference(table.name, name)
    if key_changes:
        forward.append(_drop_primary_key(table.name))
    if old.sql_type != new.sql_type:
        forward.append(_archive_column(table.name, name, archive_name))
        forward.append(
            sql.SQL("ALTER TABLE {} ALTER COLUMN {} TYPE {} USING {}::{}").format(
                target, _ident(name), _column_type(new), _ident(name), _column_type(new)
            )
        )
        archive_ref = f"{ARCHIVE}.{archive_name}"
    if old.nullable != new.nullable and not (new.is_primary_key or old.is_primary_key):
        action = "DROP NOT NULL" if new.nullable else "SET NOT NULL"
        forward.append(
            sql.SQL("ALTER TABLE {} ALTER COLUMN {} " + action).format(target, _ident(name))
        )
    if key_changes:
        forward.append(_add_primary_key(table.name, after_table.primary_key))
    if references_change and new.references is not None:
        forward += _add_reference(table.name, new)
    if old.description != new.description:
        forward.append(_comment_column(table.name, name, new.description))

    if references_change and new.references is not None:
        backward += _drop_reference(table.name, name)
    if key_changes:
        backward.append(_drop_primary_key(table.name))
    if old.nullable != new.nullable and not (new.is_primary_key or old.is_primary_key):
        action = "DROP NOT NULL" if old.nullable else "SET NOT NULL"
        backward.append(
            sql.SQL("ALTER TABLE {} ALTER COLUMN {} " + action).format(target, _ident(name))
        )
    if old.sql_type != new.sql_type:
        backward.append(
            sql.SQL("ALTER TABLE {} ALTER COLUMN {} TYPE {} USING {}::TEXT::{}").format(
                target, _ident(name), _column_type(old), _ident(name), _column_type(old)
            )
        )
        backward.append(_restore_column(table.name, name, archive_name))
    if key_changes:
        backward.append(_add_primary_key(table.name, table.primary_key))
    if references_change and old.references is not None:
        backward += _add_reference(table.name, old)
    if old.description != new.description:
        backward.append(_comment_column(table.name, name, old.description))

    return PlannedChange(
        change="change_column",
        table=table.name,
        column=name,
        after=_with_table(before, after_table),
        statements=forward,
        inverse=backward,
        archive_ref=archive_ref,
    )


def _rename_column_statements(table: str, column: ColumnSchema, new: str) -> list[sql.Composed]:
    statements = [
        sql.SQL("ALTER TABLE {} RENAME COLUMN {} TO {}").format(
            _data(table), _ident(column.name), _ident(new)
        )
    ]
    if column.references is not None:
        statements += [
            sql.SQL("ALTER TABLE {} RENAME CONSTRAINT {} TO {}").format(
                _data(table),
                _ident(object_name(table, column.name, "fkey")),
                _ident(object_name(table, new, "fkey")),
            ),
            sql.SQL("ALTER INDEX {} RENAME TO {}").format(
                sql.Identifier(DATA, object_name(table, column.name, "idx")),
                _ident(object_name(table, new, "idx")),
            ),
        ]
    return statements


def _rename_column(before: Schema, operation: RenameColumn) -> PlannedChange:
    table = _table(before, operation.table)
    old_name, new_name = column_of(operation.from_), column_of(operation.path)
    column = _column(table, old_name)
    if table.column(new_name) is not None:
        raise StructureError(f"The table {table.name} already has a column {new_name}.")
    renamed = replace(column, name=new_name)
    after = dict(_with_table(before, _replace_column_in(table, old_name, renamed)))
    for name, other in after.items():
        if any(c.references == Reference(table.name, old_name) for c in other.columns):
            after[name] = replace(
                other,
                columns=tuple(
                    replace(c, references=Reference(table.name, new_name))
                    if c.references == Reference(table.name, old_name)
                    else c
                    for c in other.columns
                ),
            )
    return PlannedChange(
        change="change_column",
        table=table.name,
        column=new_name,
        after=after,
        statements=_rename_column_statements(table.name, column, new_name),
        inverse=_rename_column_statements(table.name, renamed, old_name),
        archive_ref=None,
    )


def _remove_column(before: Schema, operation: RemoveColumn, archive_name: str) -> PlannedChange:
    table = _table(before, operation.table)
    name = column_of(operation.path)
    column = _column(table, name)
    if referrers := _referrers(before, table.name, name):
        raise StructureError(
            f"{table.name}.{name} can't be removed while {', '.join(referrers)} refers to it."
        )
    after_table = replace(table, columns=tuple(c for c in table.columns if c.name != name))
    if column.is_primary_key and not after_table.primary_key:
        raise StructureError(
            f"The table {table.name} must keep a primary key; {name} is its only key column."
        )
    statements = [_archive_column(table.name, name, archive_name)]
    statements.append(
        sql.SQL("ALTER TABLE {} DROP COLUMN {}").format(_data(table.name), _ident(name))
    )
    if column.is_primary_key:
        statements.append(_add_primary_key(table.name, after_table.primary_key))

    restored = replace(column, nullable=True)
    inverse = [
        sql.SQL("ALTER TABLE {} ADD COLUMN {}").format(
            _data(table.name), _column_definition(restored)
        ),
        _restore_column(table.name, name, archive_name),
    ]
    if not column.nullable and not column.is_primary_key:
        inverse.append(
            sql.SQL("ALTER TABLE {} ALTER COLUMN {} SET NOT NULL").format(
                _data(table.name), _ident(name)
            )
        )
    if column.is_primary_key:
        inverse += [_drop_primary_key(table.name), _add_primary_key(table.name, table.primary_key)]
    if column.references is not None:
        inverse += _add_reference(table.name, column)
    inverse.append(_comment_column(table.name, name, column.description))
    return PlannedChange(
        change="remove_column",
        table=table.name,
        column=name,
        after=_with_table(before, after_table),
        statements=statements,
        inverse=inverse,
        archive_ref=f"{ARCHIVE}.{archive_name}",
    )
