"""Server smoke test.

Confirms the tool is actually registered with the schema an MCP client will
see. Cheap to write, and it catches the class of bug where the server starts
fine but exposes zero tools.
"""

from __future__ import annotations

from src.api.server import mcp


async def test_get_diff_tool_is_registered():
    tools = await mcp.list_tools()
    names = {tool.name for tool in tools}
    assert "get_diff" in names


async def test_get_diff_tool_exposes_expected_schema():
    tools = await mcp.list_tools()
    tool = next(t for t in tools if t.name == "get_diff")

    # Assert against to_mcp_tool(), which is the wire format a client actually
    # receives — not FastMCP's internal FunctionTool representation.
    schema = tool.to_mcp_tool().inputSchema

    assert set(schema["properties"]) == {"repo", "base", "head"}
    assert set(schema["required"]) == {"repo", "base", "head"}

    # The docstring reaches the client — it's what the model reads to decide
    # whether to call this tool at all.
    assert tool.description and "unified diff" in tool.description.lower()


async def test_docstring_args_become_parameter_descriptions():
    """FastMCP parses the Google-style Args: block into the JSON schema. This
    means the docstring IS the tool contract, so it's worth writing carefully."""
    tools = await mcp.list_tools()
    tool = next(t for t in tools if t.name == "get_diff")
    schema = tool.to_mcp_tool().inputSchema

    assert "owner/name" in schema["properties"]["repo"]["description"]
