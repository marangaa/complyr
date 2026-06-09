# Complyr — AI-Powered MongoDB Compliance Agent

**Find PII. Encrypt it. Prove compliance.**

Complyr is an AI agent that scans MongoDB databases for sensitive data (PII), applies field-level encryption, and generates auditor-ready compliance reports. Built with Google ADK 2.0, Gemini 2.0 Flash, and the MongoDB MCP server.

## Quick Start

```bash
uv sync
cp .env.example .env
# Edit .env with your MongoDB URI
uv run uvicorn complyr.server:app --host 0.0.0.0 --port 8080
```

Open http://localhost:8080 and chat with the agent.

### Example workflow

```
You: scan my database
Agent: Found 3 collections with PII:
         HIGH: email in users (150 docs) — GDPR Art. 4(1)
         CRITICAL: ssn in employees (42 docs) — PCI-DSS 4.0 Req 3.4

You: fix HIGH
Agent: Encrypted 150 documents in users.email

You: report
Agent: Generated compliance report → /reports/compliance-report-20260608.pdf
```

## Architecture

```
User → FastAPI + htmx ← ADK Runner → LlmAgent
                                       ├── McpToolset (MongoDB MCP — read-only)
                                       ├── FunctionTool (PII scan — deterministic)
                                       ├── FunctionTool (FLE encrypt — CSFLE)
                                       └── FunctionTool (PDF report — reportlab)
```

- **LlmAgent** — orchestrates tool selection with Gemini 2.0 Flash
- **McpToolset** — connects to `mongodb-mcp-server` over stdio, exposes 17 read-only tools
- **PII scanner** — deterministic field-name matching (17 pattern types), runs via pymongo
- **CSFLE tool** — applies MongoDB field-level encryption via pymongo AutoEncryptionOpts
- **Audit log** — every action logged to JSONL; PII redacted from LLM context via `after_tool_callback`
- **PDF reports** — reportlab-generated compliance summaries with timeline and findings

## Project Structure

```
complyr/
├── pyproject.toml         # uv-managed, src/ layout
├── src/complyr/           # installable Python package
│   ├── root_agent.py      # LlmAgent definition (5 tools + callbacks)
│   ├── server.py          # FastAPI + ADK Runner + htmx UI
│   ├── tools/
│   │   ├── audit_log.py       # JSONL audit trail + PII redaction
│   │   ├── mcp_config.py      # MongoDB MCP server configuration
│   │   ├── pii_scanner.py     # Deterministic PII detection (17 patterns)
│   │   ├── apply_encryption.py # CSFLE field-level encryption
│   │   └── generate_report.py # PDF compliance reports (reportlab)
│   └── prompts/
│       └── system.txt     # Agent system prompt
├── tests/
│   └── test_*.py          # 24 tests (unit + integration)
└── deploy/
    ├── Dockerfile         # Multi-stage, uv-based
    └── cloudbuild.yaml    # Cloud Run deployment
```

## Configuration

| Variable | Purpose | Default |
|----------|---------|---------|
| `MONGODB_URI` | Read-only MongoDB connection for scanning | `mongodb://localhost:27017` |
| `MONGODB_URI_WRITER` | Write-capable connection for encryption | — |
| `COMPLYR_HOME` | Runtime data directory (reports, keys) | `os.getcwd()` |
| `AUDIT_LOG_PATH` | Path to JSONL audit log | `{COMPLYR_HOME}/audit.jsonl` |
| `GOOGLE_GENAI_USE_VERTEXAI` | Set `"true"` for Vertex AI (Cloud Run) | — |

Gemini auth: set `GEMINI_API_KEY` (dev) or `GOOGLE_CLOUD_PROJECT` + Vertex AI (production).

## Testing

```bash
pytest tests/ -v        # 24 tests, no external deps
pytest tests/ --cov     # coverage report (install pytest-cov)
```

Test layers:
- **Unit** — tool functions in isolation (mock MongoDB, isolate audit log)
- **Integration** — FastAPI endpoints with TestClient (real ADK Runner, mocked MCP)
- **E2E** — full agent workflow (planned: requires Gemini + MongoDB)

## Deployment

```bash
# Cloud Run
gcloud builds submit --config deploy/cloudbuild.yaml

# Or local Docker
docker build -f deploy/Dockerfile -t complyr .
docker run -p 8080:8080 complyr
```

Requires a Google Cloud project with Vertex AI and Cloud Run enabled, plus a MongoDB Atlas cluster.

## License

MIT — built for the Google Cloud Rapid Agent Hackathon 2026.
