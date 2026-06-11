"""MongoDB MCP server configuration for Complyr.

Two transports:
  - Docker (default, local dev): `docker run --rm -i mongodb/mongodb-mcp-server`
  - npx (Cloud Run):        `npx -y mongodb-mcp-server`
    Set MCP_TRANSPORT=npx to use npx mode.

Read-only mode is always enabled — only list/read/metadata tools are exposed.
"""

import os

from google.adk.tools.mcp_tool.mcp_toolset import StdioConnectionParams
from mcp import StdioServerParameters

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
MCP_CONNECT_TIMEOUT = 15.0


def get_mcp_connection_params() -> StdioConnectionParams:
    """Build StdioConnectionParams for the MongoDB MCP server.

    Uses Docker by default. Set MCP_TRANSPORT=npx for Cloud Run
    (where containers can't spawn Docker subprocesses).
    """
    uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
    transport = os.environ.get("MCP_TRANSPORT", "docker")

    if transport == "npx":
        server_params = StdioServerParameters(
            command="npx",
            args=["-y", "mongodb-mcp-server", "--readOnly"],
            env={
                "MDB_MCP_CONNECTION_STRING": uri,
                "MDB_MCP_TELEMETRY": "disabled",
            },
        )
    else:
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
