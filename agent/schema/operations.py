"""The structure operations the model proposes, as JSON Patch against the schema description.

Each tool takes one operation. Paths name a table, `/properties/<table>`, or a
column, `/properties/<table>/items/properties/<column>`, and every name is checked
here so nothing unsafe reaches the DDL translator (architecture §4.3).
"""

import re
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator

MAX_NAME_CHARS = 63  # PostgreSQL truncates longer identifiers
_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_NUMERIC_RE = re.compile(r"^NUMERIC\s*\(\s*(\d{1,4})\s*(?:,\s*(\d{1,4})\s*)?\)$")
_VARCHAR_RE = re.compile(r"^VARCHAR\s*\(\s*(\d{1,5})\s*\)$")
MAX_NUMERIC_PRECISION = 1000  # PostgreSQL's own limit
MAX_VARCHAR_LENGTH = 65535

type JsonType = Literal["string", "number", "integer", "boolean", "object", "array"]

# Which `x-sql-type` families suit which JSON type.
_SQL_TYPE_FAMILIES: dict[str, set[str]] = {
    "string": {"TEXT", "VARCHAR", "DATE", "TIMESTAMPTZ", "TIME", "UUID"},
    "number": {"NUMERIC", "REAL", "DOUBLE PRECISION"},
    "integer": {"SMALLINT", "INTEGER", "BIGINT", "NUMERIC"},
    "boolean": {"BOOLEAN"},
    "object": {"JSONB"},
    "array": {"JSONB"},
}
_PLAIN_SQL_TYPES = {
    "TEXT",
    "DATE",
    "TIMESTAMPTZ",
    "TIME",
    "UUID",
    "NUMERIC",
    "REAL",
    "DOUBLE PRECISION",
    "SMALLINT",
    "INTEGER",
    "BIGINT",
    "BOOLEAN",
    "JSONB",
}


def check_name(name: str, kind: str) -> str:
    """Return `name` if it's a safe table or column name.

    Raises:
        ValueError: If it starts with `_` (reserved for system columns), isn't
            lower-case letters, digits and underscores starting with a letter, or
            is longer than 63 characters.
    """
    if name.startswith("_"):
        raise ValueError(f"The {kind} name {name!r} starts with _, which is reserved.")
    if not _NAME_RE.match(name):
        raise ValueError(
            f"The {kind} name {name!r} must be lower-case letters, digits and underscores, "
            "starting with a letter."
        )
    if len(name) > MAX_NAME_CHARS:
        raise ValueError(f"The {kind} name {name!r} is longer than 63 characters.")
    return name


def normalise_sql_type(value: str) -> str:
    """Return an allowed `x-sql-type` in canonical spelling, such as `NUMERIC(12,4)`.

    Raises:
        ValueError: If the type isn't on the allow-list or its size is out of range.
    """
    upper = " ".join(value.upper().split())
    if upper in _PLAIN_SQL_TYPES:
        return upper
    if numeric := _NUMERIC_RE.match(upper):
        precision, scale = int(numeric[1]), int(numeric[2] or 0)
        if not 1 <= precision <= MAX_NUMERIC_PRECISION or scale > precision:
            raise ValueError(f"x-sql-type {value!r} has a precision or scale out of range.")
        return f"NUMERIC({precision},{scale})" if numeric[2] else f"NUMERIC({precision})"
    if varchar := _VARCHAR_RE.match(upper):
        if not 1 <= int(varchar[1]) <= MAX_VARCHAR_LENGTH:
            raise ValueError(f"x-sql-type {value!r} has a length out of range.")
        return f"VARCHAR({int(varchar[1])})"
    raise ValueError(f"x-sql-type {value!r} isn't one of the allowed PostgreSQL types.")


def sql_type_family(sql_type: str) -> str:
    """Return the family of a canonical SQL type: `NUMERIC(12,4)` is `NUMERIC`."""
    return sql_type.split("(", 1)[0]


# --- Values --------------------------------------------------------------------------------


class ReferenceSpec(BaseModel):
    """A column's reference to another table's key column."""

    model_config = ConfigDict(extra="forbid")

    table: str
    column: str

    @field_validator("table")
    @classmethod
    def _table_name(cls, value: str) -> str:
        return check_name(value, "table")

    @field_validator("column")
    @classmethod
    def _column_name(cls, value: str) -> str:
        return check_name(value, "column")


class ColumnSpec(BaseModel):
    """One column, in JSON Schema with Fumbo's `x-` keywords.

    Only the JSON Schema spellings are accepted (`x-nullable`, not `nullable`), so a
    keyword the model invents is refused rather than quietly read.
    """

    model_config = ConfigDict(extra="forbid")

    type: JsonType
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    format: Literal["date", "date-time", "time", "uuid"] | None = None
    nullable: bool = Field(default=True, alias="x-nullable")
    primary_key: bool = Field(default=False, alias="x-primary-key")
    references: ReferenceSpec | None = Field(default=None, alias="x-references")
    sql_type: str | None = Field(default=None, alias="x-sql-type")

    @field_validator("sql_type")
    @classmethod
    def _allowed_sql_type(cls, value: str | None) -> str | None:
        return None if value is None else normalise_sql_type(value)

    @model_validator(mode="after")
    def _sql_type_suits_json_type(self) -> Self:
        if self.sql_type and sql_type_family(self.sql_type) not in _SQL_TYPE_FAMILIES[self.type]:
            raise ValueError(f"x-sql-type {self.sql_type} doesn't suit JSON type {self.type}.")
        return self

    @model_validator(mode="after")
    def _key_is_a_plain_value(self) -> Self:
        if self.primary_key and self.type in ("object", "array"):
            raise ValueError(f"A column of type {self.type} can't be part of the primary key.")
        return self


class TableItems(BaseModel):
    """The shape of each row: an object whose properties are the columns."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["object"]
    properties: dict[str, ColumnSpec]

    @field_validator("properties")
    @classmethod
    def _column_names(cls, columns: dict[str, ColumnSpec]) -> dict[str, ColumnSpec]:
        if not columns:
            raise ValueError("A table needs at least one column.")
        for name in columns:
            check_name(name, "column")
        return columns


class TableSpec(BaseModel):
    """A whole table, in JSON Schema: an array of rows."""

    model_config = ConfigDict(extra="forbid")

    name: str
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    type: Literal["array"]
    items: TableItems

    @field_validator("name")
    @classmethod
    def _table_name(cls, value: str) -> str:
        return check_name(value, "table")

    @model_validator(mode="after")
    def _has_primary_key(self) -> Self:
        if not any(column.primary_key for column in self.items.properties.values()):
            raise ValueError("A table needs a primary key: mark its key columns x-primary-key.")
        return self


# --- Paths ---------------------------------------------------------------------------------

_TABLE_PATH = "/properties/<table>"
_COLUMN_PATH = "/properties/<table>/items/properties/<column>"


def _segments(path: str) -> list[str]:
    return path.strip("/").split("/") if path.strip("/") else []


def table_of(path: str) -> str:
    """Return the table a path names: `/properties/rates/...` names `rates`."""
    return _segments(path)[1]


def column_of(path: str) -> str:
    """Return the column a column path names."""
    return _segments(path)[4]


def _table_path(path: str) -> str:
    parts = _segments(path)
    if len(parts) != 2 or parts[0] != "properties":
        raise ValueError(f"The path {path!r} must name a table: {_TABLE_PATH}.")
    check_name(parts[1], "table")
    return path


def _column_path(path: str) -> str:
    parts = _segments(path)
    if len(parts) != 5 or parts[0] != "properties" or parts[2:4] != ["items", "properties"]:
        raise ValueError(f"The path {path!r} must name a column: {_COLUMN_PATH}.")
    check_name(parts[1], "table")
    check_name(parts[4], "column")
    return path


def _table_field_path(path: str) -> str:
    parts = _segments(path)
    if len(parts) != 3 or parts[0] != "properties" or parts[2] not in ("title", "description"):
        raise ValueError(
            f"The path {path!r} must name a table's title or description: {_TABLE_PATH}/title."
        )
    check_name(parts[1], "table")
    return path


# --- Operations ----------------------------------------------------------------------------


class _Operation(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    path: str

    @property
    def table(self) -> str:
        """The table the operation changes, by its name before the change."""
        return table_of(getattr(self, "from_", None) or self.path)


class CreateTable(_Operation):
    """`create_table`: add a table at `/properties/<table>`."""

    op: Literal["add"]
    value: TableSpec

    @field_validator("path")
    @classmethod
    def _path(cls, path: str) -> str:
        return _table_path(path)

    @model_validator(mode="after")
    def _name_matches_path(self) -> Self:
        if table_of(self.path) != self.value.name:
            raise ValueError("The table's name must match its path.")
        return self


class ReplaceTableField(_Operation):
    """`change_table`: replace a table's title or description."""

    op: Literal["replace"]
    value: str = Field(min_length=1)

    @field_validator("path")
    @classmethod
    def _path(cls, path: str) -> str:
        return _table_field_path(path)

    @property
    def field(self) -> Literal["title", "description"]:
        """Which of the table's fields is replaced."""
        return "title" if self.path.endswith("/title") else "description"


class RenameTable(_Operation):
    """`change_table`: rename a table, moving it from one path to another."""

    op: Literal["move"]
    from_: str = Field(alias="from")

    @field_validator("path", "from_")
    @classmethod
    def _paths(cls, path: str) -> str:
        return _table_path(path)


class RemoveTable(_Operation):
    """`remove_table`: remove a table; its data moves to the archive."""

    op: Literal["remove"]

    @field_validator("path")
    @classmethod
    def _path(cls, path: str) -> str:
        return _table_path(path)


class AddColumn(_Operation):
    """`add_column`: add a column at its path."""

    op: Literal["add"]
    value: ColumnSpec

    @field_validator("path")
    @classmethod
    def _path(cls, path: str) -> str:
        return _column_path(path)


class ReplaceColumn(_Operation):
    """`change_column`: replace a column's whole spec: type, key, reference, wording."""

    op: Literal["replace"]
    value: ColumnSpec

    @field_validator("path")
    @classmethod
    def _path(cls, path: str) -> str:
        return _column_path(path)


class RenameColumn(_Operation):
    """`change_column`: rename a column within its table."""

    op: Literal["move"]
    from_: str = Field(alias="from")

    @field_validator("path", "from_")
    @classmethod
    def _paths(cls, path: str) -> str:
        return _column_path(path)

    @model_validator(mode="after")
    def _same_table(self) -> Self:
        if table_of(self.path) != table_of(self.from_):
            raise ValueError("A column can only be renamed within the same table.")
        return self


class RemoveColumn(_Operation):
    """`remove_column`: remove a column; its values move to the archive."""

    op: Literal["remove"]

    @field_validator("path")
    @classmethod
    def _path(cls, path: str) -> str:
        return _column_path(path)


ChangeTable = ReplaceTableField | RenameTable
ChangeColumn = ReplaceColumn | RenameColumn
Operation = (
    CreateTable
    | ReplaceTableField
    | RenameTable
    | RemoveTable
    | AddColumn
    | ReplaceColumn
    | RenameColumn
    | RemoveColumn
)

_ADAPTERS: dict[str, TypeAdapter[Any]] = {
    "create_table": TypeAdapter(CreateTable),
    "change_table": TypeAdapter(
        Annotated[ReplaceTableField | RenameTable, Field(discriminator="op")]
    ),
    "remove_table": TypeAdapter(RemoveTable),
    "add_column": TypeAdapter(AddColumn),
    "change_column": TypeAdapter(
        Annotated[ReplaceColumn | RenameColumn, Field(discriminator="op")]
    ),
    "remove_column": TypeAdapter(RemoveColumn),
}

STRUCTURE_TOOLS = tuple(_ADAPTERS)


def parse_operation(tool: str, payload: dict[str, Any]) -> Operation:
    """Validate a structure tool's `operation` argument.

    Args:
        tool: The structure tool's name, such as `create_table`.
        payload: The JSON Patch operation the model sent.

    Returns:
        The validated operation.

    Raises:
        pydantic.ValidationError: If the operation doesn't suit the tool, or a name,
            path, type or key is invalid. The message says what to fix.
        KeyError: If `tool` isn't a structure tool.
    """
    result: Operation = _ADAPTERS[tool].validate_python(payload)
    return result
