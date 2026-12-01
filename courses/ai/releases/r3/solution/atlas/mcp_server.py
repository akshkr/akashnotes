# atlas/mcp_server.py (Day 40): a read-only MCP server with one tool, search_docs.
# Install: uv add "mcp>=2.3" · Run: python -m atlas.mcp_server (stdio) · Env: ORBIT_DATA · No key.
# atlas/tools.py starts it over stdio for every search_docs call. stdout is the protocol channel,
# so nothing here may print(); the SDK logs to stderr.
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from atlas.docs import keyword_search, keywords

mcp = MCPServer("atlas-docs", version="1.0.0", log_level="WARNING")


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def search_docs(
    query: Annotated[str, Field(min_length=2, max_length=200)],
    k: Annotated[int, Field(ge=1, le=8)] = 3,
) -> list[dict]:
    """Find Orbit doc pages by keyword, best first: doc_id, title, applies_to."""
    if not keywords(query):
        raise ToolError(f"Query {query!r} has no keywords of 3 or more letters. "
                        "Try words from the issue, like 'lease heartbeat expiry'.")
    return keyword_search(query, k)


if __name__ == "__main__":
    mcp.run()  # stdio
