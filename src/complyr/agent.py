"""Root agent for Complyr — the main LlmAgent with all tools wired.
"""

import os
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from google.adk.tools.tool_context import ToolContext

from complyr.tools.apply_encryption import apply_field_encryption
from complyr.tools.generate_report import generate_audit_report
from complyr.tools.mcp_config import (
    MONGO_MCP_TOOL_FILTER,
    MONGO_MCP_TOOL_PREFIX,
    get_mcp_connection_params,
)
from complyr.tools.pii_scanner import fetch_collection_schema, fetch_database_schema


def _load_system_prompt() -> str:
    fp = Path(__file__).parent / "prompts" / "system.txt"
    return fp.read_text(encoding="utf-8")


COMPLYR_HOME = Path(os.environ.get("COMPLYR_HOME", os.getcwd()))

def _after_tool_callback(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    tool_response: dict,
) -> dict | None:
    """Redact PII from MCP tool responses before they enter LLM context.
    """
    from complyr.tools.audit_log import redact_response

    tool_name = getattr(tool, "name", "")
    if tool_response and isinstance(tool_response, dict):
        return redact_response(tool_name, tool_response)
    return tool_response


def _on_tool_error_callback(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    error: Exception,
) -> dict | None:
    """Handle tool errors gracefully.

    Logs the error, returns a user-friendly message, and prevents crashes
    from MCP disconnections or MongoDB timeouts.
    """
    from complyr.tools.audit_log import write_audit_entry

    tool_name = getattr(tool, "name", "unknown")
    error_msg = str(error)

    write_audit_entry(
        action="tool_error",
        tool=tool_name,
        error=error_msg,
    )

    guide = ""
    if "mongo_" in tool_name:
        guide = " Check your MongoDB connection string and ensure the server is reachable. You can also try a different database."
    elif "encrypt" in tool_name:
        guide = " Ensure MONGODB_URI_WRITER is set and the collection exists."

    return {
        "error": f"Tool '{tool_name}' failed: {error_msg}.{guide}",
        "tool": tool_name,
    }


# --- Custom tool wrappers ---

def fetch_schema(database: str, collection: str) -> dict[str, Any]:
    """Fetch raw schema information for a MongoDB collection.

    Returns field names, types, sample values, and null percentages.
    The agent uses this data to reason about PII classification.

    Args:
        database: Database name.
        collection: Collection name.

    Returns:
        Dict with schema fields, types, sample values, null percent.
    """
    return fetch_collection_schema(database, collection)


def fetch_db_schema(database: str) -> dict[str, Any]:
    """Fetch schema for all collections in a database.

    Args:
        database: Database name.

    Returns:
        Dict with per-collection schemas.
    """
    return fetch_database_schema(database)


def generate_report() -> dict[str, Any]:
    """Generate a PDF compliance report from the audit log.

    Returns:
        Dict with report_filename, report_path, page_count, etc.
    """
    return generate_audit_report()


# --- Build the agent ---

mcp_toolset = McpToolset(
    connection_params=get_mcp_connection_params(),
    tool_filter=MONGO_MCP_TOOL_FILTER,
    tool_name_prefix=MONGO_MCP_TOOL_PREFIX,
)

root_agent = LlmAgent(
    name="complyr_root",
    model="gemini-3.1-pro-preview",
    instruction=_load_system_prompt(),
    tools=[
        FunctionTool(func=apply_field_encryption),
        FunctionTool(func=fetch_schema),
        FunctionTool(func=fetch_db_schema),
        FunctionTool(func=generate_report),
        mcp_toolset,
    ],
    after_tool_callback=_after_tool_callback,
    on_tool_error_callback=_on_tool_error_callback,
)
