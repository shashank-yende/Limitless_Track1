"""MCP-style tool registry.

Every connector exposes tools with a name, description and JSON-schema input
(the same shape an MCP server advertises). The AI agent, the REST API and the
standalone MCP server (mcp_server.py) all share this one registry.
"""
from dataclasses import dataclass, field
from typing import Any, Callable

from ..descope_outbound import get_access_token


@dataclass
class Tool:
    name: str
    provider: str  # github | gdrive | slack
    description: str
    parameters: dict
    handler: Callable[..., Any]
    write: bool = False  # write tools need human approval
    tags: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        from ..messages import tool_label
        return tool_label(self.name)

    def openai_schema(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.parameters}}


TOOLS: dict[str, Tool] = {}


def tool(name: str, provider: str, description: str, properties: dict | None = None,
         required: list[str] | None = None, write: bool = False):
    def deco(fn):
        TOOLS[name] = Tool(name, provider, description, {
            "type": "object", "properties": properties or {}, "required": required or []},
            fn, write)
        return fn
    return deco


def run_tool(name: str, user_id: str, args: dict) -> Any:
    t = TOOLS[name]
    token = get_access_token(t.provider, user_id)
    return t.handler(token, **(args or {}))


def S(desc: str, typ: str = "string", **extra) -> dict:
    return {"type": typ, "description": desc, **extra}


def truncate(text: str | None, n: int = 4000) -> str:
    text = text or ""
    return text if len(text) <= n else text[:n] + f"\n...[truncated {len(text) - n} chars]"
