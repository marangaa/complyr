"""MongoDB MCP server configuration for Complyr.

Connects via the official mongodb/mongodb-mcp-server Docker image using stdio
transport (the standard pattern from MongoDB docs). The container is ephemeral
— ADK spawns it via `docker run --rm -i`, communicates over stdio, and the
container auto-removes on disconnect.

Only read/metadata tools are exposed; write operations are excluded.
"""

import os

from google.adk.tools.mcp_tool.mcp_toolset import StdioConnectionParams
from mcp import StdioServerParameters

# Explicit tool whitelist — only these tools appear in the agent's tool list.
MONGO_MCP_TOOL_FILTER = [
    "list-databases",
    "list-collections",
    "collection-schema",
    "collection-indexes",
    "collection-storage-size",
    "db-stats",
    "find",
    "aggregate",
    "aggregate-db",
    "count",
    "export",
    "explain",
    "mongodb-logs",
]

MONGO_MCP_TOOL_PREFIX = "mongo_"

# Timeout for MCP server startup (seconds)
MCP_CONNECT_TIMEOUT = 15.0


def get_mcp_connection_params() -> StdioConnectionParams:
    """Build StdioConnectionParams that spawn an ephemeral Docker container.

    Pattern matches the official MongoDB MCP Server docs:
    https://hub.docker.com/r/mongodb/mongodb-mcp-server#option-b-with-mongodb-connection-string

    The container runs in read-only mode so no create/update/delete tools
    are registered.
    """
    uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
    server_params = StdioServerParameters(
        command="docker",
        args=[
            "run", "--rm", "-i",
            "-e", f"MDB_MCP_CONNECTION_STRING={uri}",
            "-e", "MDB_MCP_TELEMETRY=disabled",
            "mongodb/mongodb-mcp-server:latest",
            "--readOnly",
        ],
    )
    return StdioConnectionParams(
        server_params=server_params,
        timeout=MCP_CONNECT_TIMEOUT,
    )
