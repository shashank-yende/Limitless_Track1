"""Standalone MCP server exposing the same GitHub / Google Drive / Slack tools.

Tokens still come from Descope Outbound Apps for one Descope user, so you can plug
these tools into any MCP client (Claude Desktop, Cursor, ...):

    SAHAKARYA_USER_ID=<descope user id> python mcp_server.py

Write tools are exposed too; MCP clients ask the user before each tool call.
"""
import json
import os
import sys

from mcp.server.fastmcp import FastMCP

from app.connectors import TOOLS, run_tool

USER_ID = os.getenv("SAHAKARYA_USER_ID")
if not USER_ID:
    sys.exit("Set SAHAKARYA_USER_ID to the Descope user id whose outbound tokens should be used.")

mcp = FastMCP("sahakarya")


def _register(t):
    def handler(arguments_json: str = "{}") -> str:
        args = json.loads(arguments_json or "{}")
        return json.dumps(run_tool(t.name, USER_ID, args), default=str)
    handler.__name__ = t.name
    handler.__doc__ = (f"{t.description}\nPass arguments as a JSON object string matching schema: "
                       f"{json.dumps(t.parameters)}")
    mcp.tool(name=t.name)(handler)


for _t in TOOLS.values():
    _register(_t)

if __name__ == "__main__":
    mcp.run()
