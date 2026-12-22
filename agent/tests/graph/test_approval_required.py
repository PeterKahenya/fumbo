"""The operations that need approval are exactly those the spec's Appendix A marks "Yes"."""

from langchain_core.utils.function_calling import convert_to_openai_tool

import graph.agent
from crud.operations import APPROVAL_REQUIRED


def test_the_operations_needing_approval_are_appendix_a_s() -> None:
    assert (
        frozenset(
            {
                "create_table",
                "remove_table",
                "change_column",
                "remove_column",
                "update_rows",
                "delete_rows",
            }
        )
        == APPROVAL_REQUIRED
    )


def test_the_agent_has_every_appendix_a_operation_and_no_other_way_to_write() -> None:
    assert {tool.name for tool in graph.agent.TOOLS} == APPROVAL_REQUIRED | {
        "read_source",
        "describe_table",
        "search_rows",
        "query_data",
        "change_table",
        "add_column",
        "insert_row",
        "insert_rows",
    }


def test_every_gated_tool_requires_a_reason_for_the_admin() -> None:
    for tool in graph.agent.TOOLS:
        if tool.name in APPROVAL_REQUIRED:
            parameters = convert_to_openai_tool(tool)["function"]["parameters"]
            assert "reason" in parameters["required"]
