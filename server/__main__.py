"""python -m server : start the MCP server over stdio."""
from server.app import mcp

mcp.run(transport="stdio")
