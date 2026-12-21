"""The schema description in memory: the data tables and columns as the agent designed them.

`management.data_tables` and `data_columns` hold it (architecture §4.4); these
frozen values are what the DDL translator reads and produces.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Reference:
    """A column's reference to another table's key column."""

    table: str
    column: str


@dataclass(frozen=True)
class ColumnSchema:
    """One data column. `id` is `None` until the column is stored."""

    name: str
    title: str
    description: str
    json_type: str
    format: str | None
    sql_type: str
    """The resolved PostgreSQL type, in canonical spelling, such as `NUMERIC(12,4)`."""
    nullable: bool
    is_primary_key: bool
    references: Reference | None
    id: UUID | None = None


@dataclass(frozen=True)
class TableSchema:
    """One data table and its data columns, in order. `id` is `None` until it's stored."""

    name: str
    title: str
    description: str
    columns: tuple[ColumnSchema, ...]
    id: UUID | None = None

    def column(self, name: str) -> ColumnSchema | None:
        """Return the column called `name`, or `None`."""
        return next((c for c in self.columns if c.name == name), None)

    @property
    def primary_key(self) -> list[str]:
        """The primary key's columns, in column order."""
        return [c.name for c in self.columns if c.is_primary_key]


type Schema = Mapping[str, TableSchema]
"""Every live data table, by name."""
