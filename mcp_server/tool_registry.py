"""Tool registry for MCP server."""

from collections.abc import Callable
from typing import Any

from mcp.types import Tool


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, dict] = {}

    def register(
        self,
        name: str,
        description: str,
        input_schema: dict,
        handler: Callable,
        allowed_agents: list[str] | None = None,
    ) -> None:
        """Register a tool with its handler and permissions."""
        self._tools[name] = {
            "name": name,
            "description": description,
            "input_schema": input_schema,
            "handler": handler,
            "allowed_agents": allowed_agents,  # None = all agents
        }

    def list_tools(self) -> list[Tool]:
        """List all registered tools as MCP Tool objects."""
        return [
            Tool(
                name=t["name"],
                description=t["description"],
                inputSchema=t["input_schema"],
            )
            for t in self._tools.values()
        ]

    async def execute_tool(self, name: str, arguments: dict) -> Any:
        """Execute a registered tool."""
        if name not in self._tools:
            raise ValueError(f"Unknown tool: {name}")

        handler = self._tools[name]["handler"]
        if callable(handler):
            import asyncio
            if asyncio.iscoroutinefunction(handler):
                return await handler(**arguments)
            return handler(**arguments)
        raise TypeError(f"Tool handler for {name} is not callable")

    def get_allowed_agents(self, tool_name: str) -> list[str] | None:
        """Get list of agents allowed to use a tool."""
        tool = self._tools.get(tool_name)
        return tool["allowed_agents"] if tool else None
