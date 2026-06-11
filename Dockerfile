FROM python:3.13-slim

WORKDIR /app

# Node.js for the MongoDB MCP server (runs via npx on Cloud Run)
RUN apt-get update -qq \
    && apt-get install -y -qq nodejs npm \
    && rm -rf /var/lib/apt/lists/*

# Install MongoDB MCP server globally (pre-warmed, no npx download at runtime)
RUN npm install -g mongodb-mcp-server

# Install uv for package management
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy dependency files
COPY pyproject.toml ./

# Install Python dependencies
RUN uv sync --no-dev --no-install-project

# Copy source code
COPY src/ src/

# Install the package
RUN uv sync --no-dev

# Runtime environment
ENV COMPLYR_HOME=/app
ENV PORT=8080
ENV MCP_TRANSPORT=npx

EXPOSE 8080

CMD ["uv", "run", "uvicorn", "complyr.server:app", "--host", "0.0.0.0", "--port", "8080"]
