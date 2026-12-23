"""Tables, as models are told about them."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from models import DataColumn, DataTable


@dataclass(frozen=True)
class TableFacts:
    """What the schema description says about a table, and how much it holds."""

    table: DataTable
    columns: Sequence[DataColumn]
    row_count: int


def describe_table(facts: TableFacts, others: Mapping[UUID, TableFacts]) -> str:
    """Describe a table and its columns by their stored names.

    Args:
        facts: The table.
        others: Tables that may be named as what a column refers to.
    """
    names = {
        c.id: f"{other.table.name}.{c.name}" for other in others.values() for c in other.columns
    }
    lines = [
        f"{facts.table.name}: {facts.table.title}. {facts.table.description}"
        f" {facts.row_count} rows."
    ]
    for column in facts.columns:
        notes = [column.format or column.json_type]
        if column.is_primary_key:
            notes.append("key")
        if column.references_column_id in names:
            notes.append(f"refers to {names[column.references_column_id]}")
        lines.append(f"- {column.name} ({', '.join(notes)}): {column.title}. {column.description}")
    return "\n".join(lines)
