# Complyr — AI-Powered MongoDB Compliance Agent

**Find PII. Encrypt it. Prove compliance.**

Complyr is an AI agent that scans MongoDB databases for sensitive data (PII),
applies field-level encryption, and generates auditor-ready compliance reports.

Built with **Google ADK 2.2.0** + **Gemini 3.1 Pro preview** (via Vertex AI)
and the **MongoDB MCP server** (Docker). Submitted to the
[Google Cloud Rapid Agent Hackathon 2026](https://rapid-agent.devpost.com/)
— MongoDB partner track.

---

## How It Works

### The 5-Step PII Classification Workflow

Unlike regex-based scanners, Complyr uses LLM reasoning to classify sensitive
data. The agent follows a visible step-by-step workflow:

| Step | What happens |
|------|-------------|
| **1. Schema Review** | Agent calls `fetch_schema` to get field names, types, sample values, null percentages |
| **2. Domain Inference** | Agent reasons about the database context ("this is healthcare because field names include mrn, diagnosis_codes...") |
| **3. Per-Field Classification** | Agent examines each field, explains why it is/isn't PII, cites specific regulations |
| **4. Risk Summary** | Agent groups findings by severity (CRITICAL / HIGH / MEDIUM / LOW) |
| **5. Recommendations** | Agent suggests encryption targets and remediation order |

The agent cites specific regulations in every classification (HIPAA Privacy Rule,
PCI-DSS 4.0 Req 3.4, GDPR Art. 32, CCPA §1798.140).

### Tools

| Tool | What it does | Transport |
|------|-------------|-----------|
| **MongoDB MCP tools** (13) | Read-only DB exploration (list databases, collections, schemas, find, aggregate) | `docker run --rm -i` via ADK McpToolset |
| **`fetch_schema`** | Raw schema metadata for one collection (no PII classification) | pymongo (direct) |
| **`fetch_db_schema`** | Schema for all collections in a database | pymongo (direct) |
| **`apply_field_encryption`** | CSFLE field-level encryption (local KMS for dev) | pymongo + AutoEncryptionOpts |
| **`generate_report`** | PDF compliance report from JSONL audit log | reportlab |

### PII Redaction Layer

When MCP tools (`find`, `aggregate`, `export`) return documents with PII fields,
the `after_tool_callback` redacts sensitive values (email, ssn, phone, etc.)
before they enter the LLM context window. The raw read is logged to the audit
trail for compliance evidence.

### Audit Trail

Every action (scan, encryption, report generation, raw read, tool error) is
appended to a JSONL audit log (`audit.jsonl`). This log is the compliance
deliverable — it proves what the agent did and when.

## Quick Start

### Prerequisites

- Python 3.13+, `uv` package manager
- Docker Desktop (for MongoDB Enterprise + MCP server)
- Vertex AI credentials OR a GEMINI_API_KEY

### Setup

```bash
# 1. Install dependencies
uv sync

# 2. Configure environment
cp .env.example .env
# Edit .env — set GOOGLE_CLOUD_PROJECT or GEMINI_API_KEY

# 3. Start MongoDB (Docker Enterprise — CSFLE-capable)
docker run -d --name complyr -p 27017:27017 \
  mongodb/mongodb-enterprise-server:8.3-ubi9-slim

# 4. (Optional) Seed test data
uv run python scripts/seed_llm.py

# 5. Start the web UI
uv run uvicorn complyr.server:app --host 0.0.0.0 --port 8080
```

Open http://localhost:8080 and chat with the agent.

### Example conversation

```
You: scan complyr_test

Agent: STEP 1 — Schema Review
       I found 3 collections in complyr_test:
       - patients (30 docs, 24 fields)
       - clinical_encounters (30 docs, 18 fields)
       - insurance_claims (30 docs, 15 fields)

       STEP 2 — Domain Inference
       This is a HIPAA-regulated healthcare database because:
       - 'mrn' is a Medical Record Number
       - 'diagnosis_codes' stores ICD-10 codes
       - 'insurance_id' indicates insurance/billing
       - 'attending_npi' is a National Provider Identifier

       STEP 3 — Per-Field Classification
       CRITICAL: ssn in patients — PCI-DSS 4.0 Req 3.4
       HIGH:     diagnosis_codes, medications, insurance_id, email, phone
       MEDIUM:   date_of_birth, address, emergency_contact_phone

       STEP 4 — Risk Summary
       CRITICAL (1): ssn
       HIGH (5): diagnosis_codes, medications, insurance_id, email, phone
       MEDIUM (3): date_of_birth, address, emergency_contact_phone

       STEP 5 — Recommendations
       Type 'fix HIGH' to encrypt all high-severity findings.
       Type 'report' to download a compliance report.
```

## Architecture

```
┌─ User ──────────────────────────────────────┐
│  Browser → FastAPI + htmx                    │
│           (POST /chat, SSE streaming)        │
└──────────────────────┬───────────────────────┘
                       │
          ADK 2.2 Runner + InMemorySessionService
                       │
┌──────────────────────▼───────────────────────┐
│  LlmAgent (gemini-3.1-pro-preview, Vertex AI) │
│                                              │
│  ┌────────────┬──────────────┬──────────────┐ │
│  │ MCP Tools  │ FunctionTools│  Callbacks   │ │
│  │ (Docker)   │ (4x)         │              │ │
│  ├────────────┼──────────────┼──────────────┤ │
│  │ list-      │ fetch_schema │ after_tool   │ │
│  │ databases  │ fetch_db_    │   (PII       │ │
│  │ list-      │   schema     │    redact)   │ │
│  │ collections│ apply_field_ │ on_tool_     │ │
│  │ collection-│   encryption │   error      │ │
│  │ schema     │ generate_    │   (graceful  │ │
│  │ find       │   report     │    handling) │ │
│  │ aggregate  │              │              │ │
│  │ count      │              │              │ │
│  └─────┬──────┴──────────────┴──────────────┘ │
└────────┼──────────────────────────────────────┘
         │
┌────────▼──────────────────────────────┐
│  docker run --rm -i                    │
│  mongodb/mongodb-mcp-server:latest     │
│  --readOnly                            │
│  (ephemeral container per session)     │
└────────┬──────────────────────────────┘
         │ host.docker.internal:27017
┌────────▼──────────────────────────────┐
│  MongoDB Enterprise (Docker)           │
│  Container: complyr, port 27017       │
│  CSFLE-capable for local dev          │
└───────────────────────────────────────┘
```

## Docker Container Layout

| Container | Image | Purpose | Ports |
|-----------|-------|---------|-------|
| `complyr` | `mongodb/mongodb-enterprise-server:8.3` | Target MongoDB database | `27017` |
| *(ephemeral)* | `mongodb/mongodb-mcp-server:latest` | MCP server (auto-created by ADK) | none (stdio) |

The MCP server container is ephemeral — ADK spawns it via `docker run --rm -i`
when the agent needs database access, and it auto-removes on disconnect.

```bash
# Start MongoDB
docker run -d --name complyr -p 27017:27017 \
  mongodb/mongodb-enterprise-server:8.3-ubi9-slim

# List running containers
docker ps

# Clean up stale containers (non-complyr)
docker ps -a --format "{{.Names}}" | Where-Object { $_ -ne "complyr" } \
  | ForEach-Object { docker stop $_; docker rm $_ }

# Stop everything
docker stop complyr
```

## Test Data Generator

```bash
# Option A: Faker-based (fast, 900 docs, 3 collections)
uv run python scripts/seed.py

# Option B: LLM-powered (realistic schemas via Gemini, 90 docs)
uv run python scripts/seed_llm.py
```

The LLM-powered generator uses Gemini with `response_schema=DomainSchemas`
(Pydantic) to generate realistic MongoDB schemas per domain, then fills values
with faker. Supports: `healthcare`, `fintech`, `ecommerce`, `hr`, `education`,
`government`.

## Project Structure

```
complyr/
├── pyproject.toml                   # uv-managed, src/ layout
├── .env.example                     # Template for .env
├── .gitignore
├── src/complyr/
│   ├── agent.py                     # LlmAgent (4 FunctionTools + MCP + callbacks)
│   ├── server.py                    # FastAPI + ADK Runner + htmx UI
│   ├── prompts/system.txt           # 5-step reasoning workflow
│   ├── data/
│   │   ├── models.py                # Pydantic models for Gemini response_schema
│   │   └── generator.py             # LLM schema generator + faker values
│   └── tools/
│       ├── pii_scanner.py           # Schema fetcher (no regex)
│       ├── mcp_config.py            # Docker-based MCP connection (StdioConnectionParams)
│       ├── apply_encryption.py      # CSFLE field-level encryption
│       ├── audit_log.py             # JSONL audit trail + PII redaction
│       └── generate_report.py       # PDF reports (reportlab)
├── scripts/
│   ├── seed.py                      # Faker-based seed
│   ├── seed_llm.py                  # LLM-powered seed
│   └── test_agent_e2e.py            # End-to-end agent test
├── tests/                           # 61 tests
│   ├── test_agent.py                # Agent import, callbacks, tool wiring
│   ├── test_data_generator.py       # Pydantic models, faker generation
│   ├── test_server.py               # FastAPI endpoints
│   └── test_tools.py                # Audit log, redaction, schema fetch, reports
├── deploy/
│   ├── Dockerfile                   # Multi-stage, uv + Node.js for MCP
│   └── cloudbuild.yaml              # Cloud Run (global location for Vertex AI)
└── uv.lock
```

## Configuration

| Variable | Purpose | Default |
|----------|---------|---------|
| `GOOGLE_CLOUD_PROJECT` | GCP project (Vertex AI) | — |
| `GOOGLE_CLOUD_LOCATION` | Vertex AI location | `global` |
| `GOOGLE_GENAI_USE_VERTEXAI` | Use Vertex AI auth | `true` |
| `GEMINI_API_KEY` | Fallback Gemini API key | — |
| `MONGODB_URI` | Read-only MongoDB connection | `mongodb://host.docker.internal:27017` |
| `MONGODB_URI_WRITER` | Write-capable connection for encryption | `mongodb://host.docker.internal:27017` |
| `COMPLYR_HOME` | Runtime data directory | `os.getcwd()` |
| `AUDIT_LOG_PATH` | Path to JSONL audit log | `{COMPLYR_HOME}/audit.jsonl` |

**Note:** `MONGODB_URI` uses `host.docker.internal` because the MCP server runs
in a Docker container that needs to reach the host's MongoDB. For direct
pymongo connections (schema fetcher, encryption), the connection string can
use `localhost` since pymongo runs in the Python process.

## Testing

```bash
# Unit tests (no external dependencies)
pytest tests/ -v        # 61 tests

# End-to-end test (requires Docker MongoDB + Vertex AI)
uv run python scripts/test_agent_e2e.py
```

Test layers:
- **Unit** (49) — tool functions in isolation (mock MongoDB), Pydantic validation, faker generation
- **Agent** (12) — import, callback signatures, PII redaction logic, error handling
- **Integration** — FastAPI endpoints with TestClient
- **E2E** — full agent run against Docker MongoDB + MCP server + Vertex AI

## Deployment

```bash
# Build and deploy
gcloud builds submit --config deploy/cloudbuild.yaml
```

The Cloud Run deployment uses Vertex AI (`global` location, not `us-central1`)
and requires Cloud Run, Vertex AI, Secret Manager, and Cloud Build APIs.

The deployed agent connects to MongoDB Atlas (not Docker) — update secrets
for `MONGODB_URI` and `MONGODB_URI_WRITER` accordingly.

## License

MIT — built for the Google Cloud Rapid Agent Hackathon 2026.
