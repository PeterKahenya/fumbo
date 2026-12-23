"""SQL that a widget or an answer keeps (architecture §6.5).

It's kept with the IDs of its tables and columns in place of their names, so that it survives
renames. Each time it's shown it gets the names of the day, and passes every check again with
the tables its reader may see.
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import traverse_scope

from errors import ApiError, not_found
from models import DataColumn, DataTable
from schema.base import MAX_LINE_CHARS
from schema.catalogue import ColumnOut
from schema.widgets import MAX_SQL_CHARS, MAX_SQL_COLUMNS, ResultColumn, SqlQuery
from sql_guard import DATA_SCHEMA, SqlCheckError, check_sql

type DescribedTables = Mapping[UUID, tuple[DataTable, Sequence[DataColumn]]]
"""The tables someone may read, by ID, with their columns."""

MAX_STARS = 8  # each can double the columns of the one inside it, so their number is kept low

_UNNAMED_RE = re.compile(r"_col_\d+|\d+")  # what sqlglot calls a column without a name


@dataclass(frozen=True)
class PreparedSql:
    """SQL that may run now, for one reader."""

    sql: str
    names: list[str]
    """What the SQL itself calls each column of its result."""
    columns: list[ResultColumn]
    """What people call them. The types are only known once it has run."""


def keep_sql(sql: str, described: DescribedTables) -> SqlQuery:
    """Check SQL that a model wrote, and return it as it's kept.

    Args:
        sql: The SQL, which names tables and columns as they're stored.
        described: The tables the asker may read.

    Raises:
        ApiError: 422 if it isn't one SELECT over those tables and the columns people see.
    """
    tree, table_ids = _checked(sql, described)
    titles = [_own_title(selected) for selected in tree.selects]
    ids = {table.name: (table.id, {c.name: c.id for c in cs}) for table, cs in described.values()}
    for column, table in list(_stored_columns(tree)):
        column.set("this", exp.to_identifier(str(ids[table.name][1][column.name]), quoted=True))
    for table in _data_tables(tree):
        table.set("this", exp.to_identifier(str(ids[table.name][0]), quoted=True))
    return SqlQuery(sql=tree.sql(dialect="postgres"), table_ids=sorted(table_ids), titles=titles)


def prepare_sql(kept: SqlQuery, described: DescribedTables) -> PreparedSql:
    """Return kept SQL with the names of today, checked again.

    Args:
        kept: The SQL.
        described: The tables its reader may read.

    Raises:
        ApiError: 404 if it reads another table, or 422 if a column it needs is gone or it
            wasn't made by `keep_sql`.
    """
    if any(table_id not in described for table_id in kept.table_ids):
        raise not_found("That table")
    columns = {column.id: column for _, columns in described.values() for column in columns}
    try:
        tree = sqlglot.parse_one(kept.sql, read="postgres")
        for table in _data_tables(tree):
            table_id = UUID(table.name)
            if table_id not in kept.table_ids:
                raise _bad("It reads a table it doesn't say it reads.")
            table.set("this", exp.to_identifier(described[table_id][0].name, quoted=True))
        for node in tree.find_all(exp.Column):
            column_id = _as_id(node.name)
            if column_id is None:
                continue
            if column_id not in columns:
                raise ApiError(422, "column_gone", "A column this uses doesn't exist any more.")
            node.set("this", exp.to_identifier(columns[column_id].name, quoted=True))
        renamed = tree.sql(dialect="postgres")
    except (SqlglotError, RecursionError, ValueError) as e:
        raise _bad("It can't be read.") from e
    checked, table_ids = _checked(renamed, described)
    if table_ids != set(kept.table_ids) or len(checked.selects) != len(kept.titles):
        raise _bad("It doesn't match what it says about itself.")
    stored = {id(node): (node.name, table.name) for node, table in _stored_columns(checked)}
    by_name = {(c.name, table.name): c for table, cs in described.values() for c in cs}
    shown = []
    for selected, title in zip(checked.selects, kept.titles, strict=True):
        key = stored.get(id(selected.unalias()))
        shown.append(_describe(by_name[key] if key else None, title))
    return PreparedSql(
        sql=checked.sql(dialect="postgres"),
        names=[selected.alias_or_name for selected in checked.selects],
        columns=shown,
    )


def _bad(reason: str) -> ApiError:
    return ApiError(422, "bad_query", f"The query can't run. {reason}")


def _as_id(name: str) -> UUID | None:
    try:
        return UUID(name)
    except ValueError:
        return None


# --- What it reads -------------------------------------------------------------------------


def _checked(sql: str, described: DescribedTables) -> tuple[exp.Query, set[UUID]]:
    """Return SQL with every column traced to where it comes from, and the tables it reads.

    The SQL check allows only the tables. This also allows only the columns people see, so
    not those that hold which run stored a row.
    """
    if len(sql) > MAX_SQL_CHARS:
        raise _bad(f"Keep it under {MAX_SQL_CHARS} characters.")
    names = {table.name: table.id for table, _ in described.values()}
    schema = {
        table.name: {column.name: column.sql_type for column in columns}
        for table, columns in described.values()
    }
    try:
        checked = check_sql(sql, set(names))
        tree = sqlglot.parse_one(checked.sql, read="postgres")
        _refuse_what_cannot_be_traced(tree)
        _group_by_position(tree, {column for name in checked.tables for column in schema[name]})
        tree = qualify(
            tree,
            schema={DATA_SCHEMA: {name: schema[name] for name in checked.tables}},
            dialect="postgres",
            # A name can stand for an expression that has others in it, and so on: written out,
            # a short query could fill the memory. PostgreSQL doesn't allow it anyway.
            expand_alias_refs=False,
        )
        _refuse_unknown_columns(tree)
    except SqlCheckError as e:
        raise _bad(str(e)) from e
    except (SqlglotError, RecursionError) as e:
        raise _bad(f"Something in it isn't there or can't be read: {str(e)[:200]}") from e
    if not isinstance(tree, exp.Query) or len(tree.selects) > MAX_SQL_COLUMNS:
        raise _bad(f"Select at most {MAX_SQL_COLUMNS} columns.")
    return tree, {names[name] for name in checked.tables}


def _refuse_what_cannot_be_traced(tree: exp.Expr) -> None:
    if sum(not isinstance(star.parent, exp.Count) for star in tree.find_all(exp.Star)) > MAX_STARS:
        raise SqlCheckError("Name the columns; there can't be this many stars.")
    if any(join.args.get("method") for join in tree.find_all(exp.Join)):
        raise SqlCheckError("NATURAL joins can't be used. Name the columns to join on.")
    for table in tree.find_all(exp.Table):
        alias = table.args.get("alias")
        if alias is not None and alias.columns:
            raise SqlCheckError("A table's columns can't be renamed in FROM.")


def _group_by_position(tree: exp.Expr, columns: set[str]) -> None:
    """Write `GROUP BY month` as `GROUP BY 1`, where month is only the name of a result."""
    for select in tree.find_all(exp.Select):
        group = select.args.get("group")
        if group is None:
            continue
        positions = {s.alias: n for n, s in enumerate(select.selects, 1) if s.alias}
        for node in group.expressions:
            if isinstance(node, exp.Column) and not node.table and node.name not in columns:
                position = positions.get(node.name)
                if position is not None:
                    node.replace(exp.Literal.number(position))


def _refuse_unknown_columns(tree: exp.Expr) -> None:
    """Check that each column comes from a table's description or from a part of the query."""
    if tree.find(exp.Dot, exp.TableColumn):
        raise SqlCheckError("A whole row can't be used as a value. Name its columns.")
    traced = {
        id(column)
        for scope in traverse_scope(tree)
        for column in scope.columns
        if column.table in scope.sources
    }
    for column in tree.find_all(exp.Column):
        if id(column) not in traced and not _names_a_result(column):
            raise SqlCheckError(f"There isn't a column {column.name} here.")


def _names_a_result(column: exp.Column) -> bool:
    """Tell whether this is the name of a result column, as ORDER BY and DISTINCT ON allow."""
    parent = column.parent
    if isinstance(parent, exp.Tuple):
        parent = parent.parent
    if column.table or not isinstance(parent, exp.Ordered | exp.Distinct):
        return False
    query = column.find_ancestor(exp.Query)
    return query is not None and column.name in query.named_selects


def _data_tables(tree: exp.Expr) -> list[exp.Table]:
    return [table for table in tree.find_all(exp.Table) if table.db == DATA_SCHEMA]


def _stored_columns(tree: exp.Expr) -> Iterator[tuple[exp.Column, exp.Table]]:
    """Yield each column that is read straight from a data table, with that table."""
    seen = set()
    for scope in traverse_scope(tree):
        for column in scope.columns:
            source = scope.sources.get(column.table)
            if (
                isinstance(source, exp.Table)
                and source.db == DATA_SCHEMA
                and id(column) not in seen
            ):
                seen.add(id(column))
                yield column, source


# --- What its columns are called -----------------------------------------------------------


def _own_title(selected: exp.Expr) -> str | None:
    """Return the title the query gives a column, or None to use the stored column's own."""
    name = selected.alias_or_name
    expression = selected.unalias()
    if isinstance(expression, exp.Column) and expression.name == name:
        return None
    if not name or _UNNAMED_RE.fullmatch(name):
        return "Value"
    return _in_words(name)


def _in_words(name: str) -> str:
    return " ".join(name.replace("_", " ").split()).capitalize()[:MAX_LINE_CHARS] or "Value"


def _describe(stored: DataColumn | None, title: str | None) -> ResultColumn:
    if stored is None:
        return ResultColumn(title=title or "Value", type="string", format=None, decimals=None)
    shown = ColumnOut.of(stored)
    return ResultColumn(
        title=title or shown.title, type=shown.type, format=shown.format, decimals=shown.decimals
    )
