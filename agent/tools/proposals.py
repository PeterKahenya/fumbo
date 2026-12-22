"""Checking a change that needs approval, and working out what it would do."""

from dataclasses import dataclass
from typing import Any

from langchain_core.tools import BaseTool
from pydantic import ValidationError

from crud.previews import preview_structure, render_rows_preview
from crud.rows import RowError, RowsPreview, preview_delete, preview_update
from graph.context import RunContext
from runtime import Work
from tools.calls import source_section
from tools.schema import change_column, create_table, remove_column, remove_table
from tools.write import delete_rows, update_rows

GATED_TOOLS: dict[str, BaseTool] = {
    tool.name: tool
    for tool in (
        create_table,
        remove_table,
        change_column,
        remove_column,
        update_rows,
        delete_rows,
    )
}


@dataclass(frozen=True)
class Proposal:
    """A change ready for an admin to decide on."""

    preview: dict[str, Any]
    target_rows: list[dict[str, Any]] | None
    """The rows an update or delete would touch, frozen by id and hash."""


def prepare_proposal(work: Work, context: RunContext, tool: str, args: dict[str, Any]) -> Proposal:
    """Check a gated call's arguments and preview the change, without making it.

    Args:
        work: The unit of work to look in.
        context: The run proposing the change.
        tool: The gated tool's name.
        args: The arguments as the model wrote them.

    Returns:
        The preview, with the reason and the source section behind the change.

    Raises:
        RowError: If the arguments are wrong, or an update or delete can't be made.
        StructureError: If a structure change can't be made.
    """
    schema: Any = GATED_TOOLS[tool].tool_call_schema
    try:
        given: Any = schema.model_validate(args)
    except ValidationError as e:
        raise RowError(f"The arguments are wrong. {_in_words(e)}") from e
    section = source_section(context, given.source_section)
    target_rows = None
    if tool in ("update_rows", "delete_rows"):
        rows = _preview_rows(work, context, tool, given)
        if not rows.count:
            raise RowError("No rows match these filters, so there is nothing to change.")
        preview, target_rows = render_rows_preview(work, rows), rows.target_rows
    else:
        preview = preview_structure(work, given.operation)
    preview["reason"] = given.reason
    preview["section"] = {
        "index": section.index,
        "title": section.title,
        "pages": list(section.pages),
    }
    return Proposal(preview, target_rows)


def _preview_rows(work: Work, context: RunContext, tool: str, given: Any) -> RowsPreview:
    if tool == "delete_rows":
        return preview_delete(
            work,
            context.run_id,
            given.table,
            given.filters,
            section=given.source_section,
            sections=context.sections,
        )
    return preview_update(
        work,
        context.run_id,
        given.table,
        given.filters,
        given.values,
        revision=given.is_revision,
        section=given.source_section,
        sections=context.sections,
    )


def _in_words(error: ValidationError) -> str:
    return " ".join(
        f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}."
        for problem in error.errors()
    )
