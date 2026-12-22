"""Changing the structure of the data store."""

from typing import Annotated

from langchain.tools import tool
from pydantic import Field

from schema.operations import AddColumn, RenameTable, ReplaceTableField
from tools.calls import Call, change_structure_once

SourceSectionArg = Annotated[
    int, Field(description="The number of the source section that calls for this.")
]


@tool
def change_table(
    operation: Annotated[ReplaceTableField | RenameTable, Field(discriminator="op")],
    source_section: SourceSectionArg,
    runtime: Call,
) -> str:
    """Rename a table, or change its title or description.

    `operation` is one JSON Patch operation:
    - {"op": "replace", "path": "/properties/<table>/description", "value": "..."}, or
      `/title`, to change the wording;
    - {"op": "move", "from": "/properties/<table>", "path": "/properties/<new_name>"} to
      rename it.
    """
    return change_structure_once(runtime, "change_table", operation)


@tool
def add_column(operation: AddColumn, source_section: SourceSectionArg, runtime: Call) -> str:
    """Add a column to a table.

    `operation` is one JSON Patch operation: {"op": "add", "path":
    "/properties/<table>/items/properties/<column>", "value": {"type": "number",
    "title": "Readable name", "description": "What it holds, with its unit"}}.
    `value` may also have `format` (date, date-time, time, uuid), `x-nullable`,
    `x-references` ({"table", "column"}) and `x-sql-type`, such as NUMERIC(12,4). A
    table that has rows only takes columns that allow nulls.
    """
    return change_structure_once(runtime, "add_column", operation)
