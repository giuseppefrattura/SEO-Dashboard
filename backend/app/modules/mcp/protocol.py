import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.mcp.tools import MCP_TOOLS, MCPToolError, call_mcp_tool

MCP_PROTOCOL_VERSION = "2025-03-26"


def _error_response(msg_id: object, code: int, message: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": code, "message": message},
    }


async def handle_jsonrpc_message(db: AsyncSession, payload: dict) -> dict | None:
    """Process a single MCP JSON-RPC 2.0 request or notification."""
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return _error_response(
            payload.get("id") if isinstance(payload, dict) else None,
            -32600,
            "Invalid JSON-RPC 2.0 request",
        )

    method = payload.get("method")
    msg_id = payload.get("id")
    params = payload.get("params") or {}

    if not isinstance(method, str):
        return _error_response(msg_id, -32600, "Missing JSON-RPC method")

    # Notifications have no id or begin with notifications/
    if method == "notifications/initialized" or msg_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "seo-dashboard-mcp", "version": "1.1.0"},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": MCP_TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(tool_name, str):
            return _error_response(msg_id, -32602, "Missing tool name")
        if not isinstance(arguments, dict):
            return _error_response(msg_id, -32602, "Tool arguments must be an object")

        try:
            result = await call_mcp_tool(db, tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except MCPToolError as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }

    return _error_response(msg_id, -32601, f"Method not found: {method}")
