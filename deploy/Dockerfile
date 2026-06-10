FROM python:3.13-slim

WORKDIR /app

# Install Node.js for MCP server runtime (npx, used on Cloud Run where Docker is unavailable)
RUN apt-get update -qq && apt-get install -y -qq nodejs npm && rm -rf /var/lib/apt/lists/*

# Install uv for package management
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy dependency files
COPY pyproject.toml ./

# Install dependencies (no dev group)
RUN uv sync --no-dev --no-install-project

# Copy source code
COPY src/ src/

# Install the package
RUN uv sync --no-dev

# Runtime environment
ENV COMPLYR_HOME=/app
ENV PORT=8080

EXPOSE 8080

CMD ["uv", "run", "uvicorn", "complyr.server:app", "--host", "0.0.0.0", "--port", "8080"]
