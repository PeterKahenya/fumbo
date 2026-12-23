"""The check that every SQL statement written by a model passes before it runs (§6.3).

The agent and the service each have a copy of this file, and a test keeps them the same.

sqlglot parses the statement as PostgreSQL. It must be one read-only query over
live tables in the `data` schema, calling only functions on the allow-list. What
runs is the SQL regenerated from the parsed tree, with every table written as
`data.<table>`, so comments, case and quoting can't hide anything from the check.

That is only true if PostgreSQL reads the regenerated SQL as sqlglot read the original. So
the tree may hold only kinds of syntax known to be written back faithfully, and text that
sqlglot would write back without quotes must be plain words.
"""

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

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
        # conditionals, casts and lists
        "COALESCE", "NULLIF", "CAST", "TRY_CAST", "IF", "CASE", "ARRAY",
    }
)  # fmt: skip

# Every other kind of syntax a query may use. What isn't here is refused, however harmless:
# `OPERATOR("...")`, for one, is written back without its quotes, so its name could hold SQL.
_ALLOWED_SYNTAX = frozenset(
    {
        # the parts of a query
        exp.Select, exp.Union, exp.Except, exp.Intersect, exp.Subquery, exp.With, exp.CTE,
        exp.From, exp.Join, exp.Lateral, exp.Table, exp.TableAlias, exp.Values, exp.Where,
        exp.Group, exp.GroupingSets, exp.Rollup, exp.Cube, exp.Having, exp.Order, exp.Ordered,
        exp.Limit, exp.Offset, exp.Fetch, exp.LimitOptions, exp.Distinct, exp.Alias, exp.Star,
        exp.Window, exp.WindowSpec, exp.Filter, exp.WithinGroup,
        # names and values
        exp.Column, exp.Identifier, exp.Literal, exp.Boolean, exp.Null, exp.Var, exp.Tuple,
        exp.Paren, exp.Interval, exp.DataType, exp.DataTypeParam, exp.Bracket, exp.Slice,
        exp.JSONPath, exp.JSONPathRoot, exp.JSONPathKey, exp.JSONPathSubscript,
        # comparisons and conditions
        exp.And, exp.Or, exp.Not, exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Is,
        exp.NullSafeEQ, exp.NullSafeNEQ, exp.Between, exp.In, exp.Any, exp.All, exp.Exists,
        exp.Like, exp.ILike, exp.SimilarTo, exp.RegexpLike, exp.RegexpILike, exp.Escape,
        # calculations
        exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod, exp.Neg, exp.DPipe, exp.AtTimeZone,
        # lists and JSON
        exp.ArrayContainsAll, exp.ArrayContainedBy, exp.ArrayOverlaps, exp.JSONExtract,
        exp.JSONExtractScalar, exp.JSONBExtract, exp.JSONBExtractScalar,
        exp.JSONBContainsTopKey,
    }
)  # fmt: skip

# Not the likes of `regclass` and `oid`, which turn numbers into the names of any table.
_ALLOWED_TYPES = frozenset(
    {
        exp.DType.TEXT, exp.DType.VARCHAR, exp.DType.CHAR, exp.DType.BPCHAR, exp.DType.BOOLEAN,
        exp.DType.SMALLINT, exp.DType.INT, exp.DType.BIGINT, exp.DType.DECIMAL,
        exp.DType.FLOAT, exp.DType.DOUBLE, exp.DType.DATE, exp.DType.TIME, exp.DType.TIMETZ,
        exp.DType.TIMESTAMP, exp.DType.TIMESTAMPTZ, exp.DType.INTERVAL, exp.DType.UUID,
        exp.DType.JSON, exp.DType.JSONB, exp.DType.ARRAY,
    }
)  # fmt: skip

_NAME_RE = re.compile(r"[^\W\d][\w$]*")  # what PostgreSQL reads as a name without quotes
_WORDS_RE = re.compile(r"(\w+( \w+)*)?")
_NUMBER_RE = re.compile(r"[\d.]+([eE][+-]?\d+)?")

MAX_RESULT_BYTES = 5 * 1024 * 1024  # one value can be 1 GB, and a few would fill the memory
_TOO_BIG = "result too big"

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
    for node in tree.walk():
        _check_syntax(node)
    return CheckedSql(sql=tree.sql(dialect="postgres", comments=False), tables=sorted(tables))


def limit_size(sql: str) -> str:
    """Wrap checked SQL so that PostgreSQL stops before it sends more than fits in memory.

    The result has one more column at the end, which is always null. Read it through a
    cursor on the server: only rows that are fetched count. `is_too_big` recognises the
    error that stops it.
    """
    # A sum over the rows so far neither waits for the last row nor changes their order.
    # The cast fails, which is the only way to raise an error in a query. `r.*` and not `r`,
    # which a column could also be called.
    size = "sum(octet_length((r.*)::text)) OVER (ROWS UNBOUNDED PRECEDING)"
    return (
        f"SELECT r.*, CASE WHEN {size} > {MAX_RESULT_BYTES}"  # noqa: S608 - checked SQL
        f" THEN ('{_TOO_BIG}: ' || {size})::integer END FROM ({sql}) AS r"
    )


def is_too_big(message: str) -> bool:
    """Tell whether PostgreSQL's error is the one that `limit_size` raises."""
    return _TOO_BIG in message


def _check_syntax(node: exp.Expr) -> None:
    """Refuse syntax that isn't known to be written back just as it was read."""
    is_allowed_function = isinstance(node, exp.Func) and _function_name(node) in ALLOWED_FUNCTIONS
    if type(node) not in _ALLOWED_SYNTAX and not is_allowed_function:
        kind = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", type(node).__name__).lower()
        raise SqlCheckError(f"This can't be used in queries: {kind}.")
    if isinstance(node, exp.DataType) and node.this not in _ALLOWED_TYPES:
        raise SqlCheckError("Values can't be turned into that type.")
    if isinstance(node, exp.Identifier | exp.Var):
        if node.args.get("quoted"):
            return
        plain_re = _NAME_RE  # `AS E'...'` also gives a name, and drops its quotes
    elif isinstance(node, exp.Literal):
        if node.is_string:
            return
        plain_re = _NUMBER_RE
    elif isinstance(node, exp.JSONPathKey):
        return  # always written back as a string
    else:
        plain_re = _WORDS_RE
    for value in node.args.values():
        if isinstance(value, str) and not plain_re.fullmatch(value):
            raise SqlCheckError("Something in it can't be read safely. Write it more simply.")


def _function_name(node: exp.Func) -> str:
    return node.name.upper() if isinstance(node, exp.Anonymous) else node.sql_name()


def _check_functions(tree: exp.Expr) -> None:
    for node in tree.find_all(exp.Func):
        # sqlglot models AND, OR, EXISTS and the like as functions.
        if isinstance(node, exp.Binary | exp.Exists):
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
