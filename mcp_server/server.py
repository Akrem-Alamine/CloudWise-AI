"""MCP Server for CloudWise AI agent tools."""

import structlog
from mcp.server import Server
from mcp.types import TextContent, Tool

from mcp_server.permission_enforcer import PermissionEnforcer
from mcp_server.tool_registry import ToolRegistry

logger = structlog.get_logger()

# Initialize
app = Server("cloudwise-mcp")
registry = ToolRegistry()
enforcer = PermissionEnforcer()


@app.list_tools()
async def list_tools() -> list[Tool]:
    """List all available MCP tools."""
    return registry.list_tools()


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """Execute a tool with permission enforcement."""
    agent = arguments.pop("_agent", "unknown")

    # Check permissions
    if not enforcer.check_permission(agent, name):
        logger.warning("mcp.permission_denied", agent=agent, tool=name)
        return [TextContent(type="text", text=f"Permission denied: {agent} cannot use {name}")]

    try:
        result = await registry.execute_tool(name, arguments)
        logger.info("mcp.tool_executed", agent=agent, tool=name)
        return [TextContent(type="text", text=str(result))]
    except Exception as e:
        logger.error("mcp.tool_error", tool=name, error=str(e))
        return [TextContent(type="text", text=f"Tool error: {e}")]
