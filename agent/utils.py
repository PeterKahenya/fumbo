"""Checks on what comes from a model or a document before it is run or stored.

The SQL check is what every SQL statement written by a model passes first (§6.3).

sqlglot parses the statement as PostgreSQL. It must be one read-only query over
live tables in the `data` schema, calling only functions on the allow-list. What
runs is the SQL regenerated from the parsed tree, with every table written as
`data.<table>`, so comments, case and quoting can't hide anything from the check.
"""

import re
from dataclasses import dataclass
from typing import Any, cast

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

_UNSTORABLE_RE = re.compile("[\0\ud800-\udfff]")

DATA_SCHEMA = "data"

# Aggregates, window functions, and date, number, text and conditional functions,
# as sqlglot names them. Nothing that runs SQL given as text, reads files, sleeps,
# changes settings or reaches other databases.
ALLOWED_FUNCTIONS = frozenset(
    {
        # aggregates
        "COUNT", "SUM", "AVG", "MIN", "MAX", "STDDEV", "STDDEV_POP", "STDDEV_SAMP",
        "VARIANCE", "VARIANCE_POP", "GROUP_CONCAT", "ARRAY_AGG", "LOGICAL_AND", "LOGICAL_OR",
        "PERCENTILE_CONT", "PERCENTILE_DISC", "CORR", "COVAR_POP", "COVAR_SAMP", "MODE",
        # window functions
        "ROW_NUMBER", "RANK", "DENSE_RANK", "PERCENT_RANK", "CUME_DIST", "NTILE", "LAG",
        "LEAD", "FIRST_VALUE", "LAST_VALUE", "NTH_VALUE",
        # dates and times
        "TIMESTAMP_TRUNC", "DATE_TRUNC", "EXTRACT", "AGE", "CURRENT_DATE", "CURRENT_TIMESTAMP",
        "CURRENT_TIME", "TIME_TO_STR", "STR_TO_DATE", "STR_TO_TIME", "DATE_FROM_PARTS",
        "DATE_PART", "TO_CHAR", "TO_DATE", "TO_TIMESTAMP", "DATE_ADD", "DATE_SUB", "DATE_DIFF",
        # numbers
        "ABS", "ROUND", "CEIL", "FLOOR", "TRUNC", "POWER", "SQRT", "EXP", "LN", "LOG", "MOD",
        "SIGN", "GREATEST", "LEAST",
        # text
        "LOWER", "UPPER", "LENGTH", "SUBSTRING", "TRIM", "REPLACE", "CONCAT", "CONCAT_WS",
        "LEFT", "RIGHT", "STR_POSITION", "SPLIT_PART", "INITCAP", "PAD", "LPAD", "RPAD",
        # conditionals and casts
        "COALESCE", "NULLIF", "CAST", "TRY_CAST", "IF",
    }
)  # fmt: skip

_WRITES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Copy,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.Command,
    exp.TruncateTable,
)


class SqlCheckError(ValueError):
    """The statement fails the SQL check. The message says why, in plain words."""


@dataclass(frozen=True)
class CheckedSql:
    """A statement that passed the check."""

    sql: str
    """The SQL to run, regenerated from the parsed tree."""
    tables: list[str]
    """The data tables it reads, sorted."""


def storable[T](value: T) -> T:
    """Return JSON-like data without the characters that PostgreSQL can't store in text.

    Those are NUL and halves of surrogate pairs. Neither means anything, but text taken
    from a damaged document can hold them, also in what a language model copies from it.
    """
    cleaned: Any = value
    if isinstance(value, str):
        cleaned = _UNSTORABLE_RE.sub("", value)
    elif isinstance(value, list):
        cleaned = [storable(item) for item in value]
    elif isinstance(value, dict):
        cleaned = {storable(key): storable(item) for key, item in value.items()}
    return cast("T", cleaned)


def check_sql(query: str, allowed_tables: set[str]) -> CheckedSql:
    """Check a model's SQL and return what may run.

    Args:
        query: The SQL the model wrote.
        allowed_tables: The live `data` tables the caller may read, by name.

    Returns:
        The regenerated SQL, with every table written `data.<table>`, and the tables read.

    Raises:
        SqlCheckError: If it isn't exactly one read-only query, reads anything
            but the allowed data tables, or calls a function off the allow-list.
    """
    try:
        statements = [s for s in sqlglot.parse(query, read="postgres") if s is not None]
    except SqlglotError as e:
        raise SqlCheckError("The query isn't valid SQL.") from e
    if len(statements) != 1:
        raise SqlCheckError("Write exactly one statement: one SELECT.")
    tree = statements[0]
    if not isinstance(tree, exp.Query) or any(tree.find_all(*_WRITES)):
        raise SqlCheckError("Write only SELECT queries; nothing may change data.")
    if tree.find(exp.Into):
        raise SqlCheckError("SELECT ... INTO isn't allowed; it creates a table.")
    if tree.find(exp.Lock):
        raise SqlCheckError("Row locking clauses (FOR UPDATE, FOR SHARE) aren't allowed.")
    _check_functions(tree)
    tables = _qualify_tables(tree, allowed_tables)
    return CheckedSql(sql=tree.sql(dialect="postgres"), tables=sorted(tables))


def _function_name(node: exp.Func) -> str:
    return node.name.upper() if isinstance(node, exp.Anonymous) else node.sql_name()


def _check_functions(tree: exp.Expr) -> None:
    for node in tree.find_all(exp.Func):
        if isinstance(node, exp.Binary):  # sqlglot models AND, OR and the like as functions
            continue
        name = _function_name(node)
        if name not in ALLOWED_FUNCTIONS:
            raise SqlCheckError(f"The function {name.lower()} isn't allowed in queries.")


def _identifier(node: exp.Expr | None) -> str:
    """Return an identifier as PostgreSQL reads it: unquoted names fold to lower case."""
    if not isinstance(node, exp.Identifier):
        return node.name if node is not None else ""
    name = str(node.this)
    return name if node.quoted else name.lower()


def _is_cte(table: exp.Table, name: str) -> bool:
    """Tell whether PostgreSQL would read this unqualified name as a CTE in scope.

    A CTE is visible in the query its WITH belongs to and in the CTEs after it, and
    in itself and the CTEs before it only under RECURSIVE. Anywhere else the name is
    a real table, and PostgreSQL would look for it in `pg_catalog`.
    """
    inside: exp.Expr | None = None  # the CTE the table sits in, while climbing out of its WITH
    node: exp.Expr | None = table
    while node is not None:
        if isinstance(node, exp.CTE):
            inside = node
        elif isinstance(node, exp.With):
            for cte in node.expressions:
                if cte is inside and not node.recursive:
                    break
                if _cte_name(cte) == name:
                    return True
        elif (
            (clause := node.args.get("with_")) is not None
            and (inside is None or inside.parent is not clause)
            and any(_cte_name(cte) == name for cte in clause.expressions)
        ):
            return True
        node = node.parent
    return False


def _cte_name(cte: exp.CTE) -> str:
    return _identifier(cte.args["alias"].this)


def _qualify_tables(tree: exp.Expr, allowed_tables: set[str]) -> set[str]:
    """Check every table read and write it as `data.<table>`; return the tables read."""
    read: set[str] = set()
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise SqlCheckError("Only tables in the data schema can be read.")
        name = _identifier(table.this)
        schema = _identifier(table.args.get("db"))
        if table.args.get("catalog") is not None:
            raise SqlCheckError("Tables in other databases can't be read.")
        if not schema and _is_cte(table, name):
            continue
        if schema and schema != DATA_SCHEMA:
            raise SqlCheckError(f"Only tables in the data schema can be read, not schema {schema}.")
        if name not in allowed_tables:
            raise SqlCheckError(f"{name} isn't a data table this query may read.")
        table.set("db", exp.to_identifier(DATA_SCHEMA))
        table.set("this", exp.to_identifier(name))
        read.add(name)
    return read
