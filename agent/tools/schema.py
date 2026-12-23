"""Changing the structure of the data store."""

from typing import Annotated

from langchain.tools import tool
from pydantic import Field

from schema.operations import (
    AddColumn,
    CreateTable,
    RemoveColumn,
    RemoveTable,
    RenameColumn,
    RenameTable,
    ReplaceColumn,
    ReplaceTableField,
)
from tools.calls import Call, ReasonArg, SourceSectionArg, change_structure_once


@tool
def create_table(
    operation: CreateTable, reason: ReasonArg, source_section: SourceSectionArg, runtime: Call
) -> str:
    """Create a table. An admin must approve it first.

    `operation` is one JSON Patch operation: {"op": "add", "path": "/properties/<table>",
    "value": {"name": "<table>", "title": "Readable name", "description": "What one row
    is", "type": "array", "items": {"type": "object", "properties": {"<column>": {...}}}}}.
    Each column is written as in `add_column`. At least one must have "x-primary-key":
    true. Columns starting with _ are reserved: Fumbo adds its own.
    """
    return change_structure_once(runtime, "create_table", operation)


@tool
def remove_table(
    operation: RemoveTable, reason: ReasonArg, source_section: SourceSectionArg, runtime: Call
) -> str:
    """Remove a table and all its rows. An admin must approve it first.

    `operation` is {"op": "remove", "path": "/properties/<table>"}. A table that others
    refer to can't be removed.
    """
    return change_structure_once(runtime, "remove_table", operation)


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


@tool
def change_column(
    operation: Annotated[ReplaceColumn | RenameColumn, Field(discriminator="op")],
    reason: ReasonArg,
    source_section: SourceSectionArg,
    runtime: Call,
) -> str:
    """Change or rename a column. An admin must approve it first.

    `operation` is one JSON Patch operation:
    - {"op": "replace", "path": "/properties/<table>/items/properties/<column>", "value":
      {...}} to change its type, key, reference or wording. `value` is the whole column, as
      in `add_column`, not only what changes;
    - {"op": "move", "from": "<column path>", "path": "<new column path>"} to rename it.
    """
    return change_structure_once(runtime, "change_column", operation)


@tool
def remove_column(
    operation: RemoveColumn, reason: ReasonArg, source_section: SourceSectionArg, runtime: Call
) -> str:
    """Remove a column and its values. An admin must approve it first.

    `operation` is {"op": "remove", "path":
    "/properties/<table>/items/properties/<column>"}.
    """
    return change_structure_once(runtime, "remove_column", operation)
