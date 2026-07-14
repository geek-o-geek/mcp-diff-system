"""FastMCP server entrypoint — Phase 1.

No middleware yet. Auth, rate limiting and the payload guard arrive in Phase 5,
and they are class-based (subclassing fastmcp.server.middleware.Middleware and
overriding on_call_tool), not plain functions.

Run it:
    python -m src.api.server              # HTTP transport on :8000
    fastmcp dev src/api/server.py         # MCP Inspector, for poking at tools
"""

from __future__ import annotations

from fastmcp import FastMCP

from src.api.tools.diff_tools import get_diff

mcp = FastMCP(
    name="mcp-diff-system",
    instructions=(
        "Fetches code diffs from GitHub. Use get_diff to retrieve the unified "
        "diff between two refs in a repository."
    ),
)

mcp.tool(get_diff)

# The ASGI app, for running behind uvicorn / an ALB.
app = mcp.http_app()


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000)
