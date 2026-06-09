"""MongoDB MCP server configuration for Complyr.

We connect to the official mongodb-mcp-server via stdio transport and expose
only the tools we need. Write operations (drop-collection, delete-many, etc.)
are deliberately excluded.
"""

import os

from google.adk.tools.mcp_tool.mcp_toolset import StdioConnectionParams
from mcp import StdioServerParameters

# Explicit tool whitelist — only these tools appear in the agent's tool list.
MONGO_MCP_TOOL_FILTER = [
    "list_databases",
    "list_collections",
    "collection_schema",
    "collection_indexes",
    "collection_storage_size",
    "db_stats",
    "find",
    "aggregate",
    "aggregate_db",
    "count",
    "export",
    "explain",
    "mongodb_logs",
    "atlas_list_clusters",
    "atlas_inspect_cluster",
    "atlas_list_alerts",
    "atlas_get_performance_advisor",
]

MONGO_MCP_TOOL_PREFIX = "mongo_"

# Timeout for MCP server startup (seconds)
MCP_CONNECT_TIMEOUT = 15.0


def get_mcp_connection_params() -> StdioConnectionParams:
    """Build StdioConnectionParams from env vars.

    Uses the ADK-preferred StdioConnectionParams (with timeout support)
    instead of raw StdioServerParameters.

    Called at runtime, not import time.
    """
    uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
    server_params = StdioServerParameters(
        command="npx",
        args=["-y", "mongodb-mcp-server@latest", "--readOnly"],
        env={
            "MDB_MCP_CONNECTION_STRING": uri,
        },
    )
    return StdioConnectionParams(
        server_params=server_params,
        timeout=MCP_CONNECT_TIMEOUT,
    )
