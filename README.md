# Complyr — AI-Powered MongoDB Compliance Agent

**Find PII. Encrypt it. Prove compliance.**

Complyr is an AI agent that scans MongoDB databases for sensitive data (PII), applies field-level encryption, and generates auditor-ready compliance reports. Built with Google ADK 2.2.0, Gemini 2.0 Flash, and the MongoDB MCP server.

Built for the [Google Cloud Rapid Agent Hackathon](https://rapid-agent.devpost.com/) — MongoDB partner track.

## Quick Start

```bash
uv sync
cp .env.example .env
# Edit .env — set GEMINI_API_KEY and MONGODB_URI
uv run uvicorn complyr.server:app --host 0.0.0.0 --port 8080
```

Open http://localhost:8080 and chat with the agent.

### Example workflow

```
You: fetch schema for mydb.patients
Agent: Found 24 fields in patients collection:
         - mrn (string) — Medical Record Number
         - ssn (string) — Social Security Number
         - diagnosis_codes (array) — ICD-10 codes
         - insurance_id (string) — Insurance member ID
         - email (string) — Email address
         ...
       Domain inference: This is a HIPAA-regulated healthcare database
       because field names include mrn, diagnosis_codes, insurance_id.

       CRITICAL (1): ssn — PCI-DSS 4.0 Req 3.4
       HIGH (5): diagnosis_codes, medications, insurance_id, email, phone
       MEDIUM (3): date_of_birth, address, emergency_contact

You: fix HIGH
Agent: Encrypting 5 fields across patients collection...
       diagnosis_codes → AEAD_AES_256_CBC_HMAC_SHA_512-Deterministic ✓
       medications → AEAD_AES_256_CBC_HMAC_SHA_512-Deterministic ✓
       ...

You: report
Agent: Generated compliance report → /reports/compliance-report-20260609.pdf
```

## Architecture

```
User → FastAPI + htmx ← ADK 2.2 Runner → LlmAgent (Gemini 2.0 Flash)
                                               │
                     ┌─────────────────────────┼─────────────────────────┐
                     │                         │                         │
              McpToolset (MongoDB)      FunctionTools (4x)       Callbacks
              ────────────────────     ────────────────────     ───────────
              17 read-only tools       • fetch_schema          • after_tool
              via mongodb-mcp-server   • fetch_db_schema          (PII redact)
              (npx, stdio)             • apply_field_encryption • on_tool_error
                 ▲                         (CSFLE)                (graceful)
                 │                         • generate_report
              MongoDB Atlas                   (reportlab)
              (target database)
```

### Key design decisions

| Decision | Why |
|----------|-----|
| **No hardcoded PII patterns** | The agent classifies PII using LLM reasoning, not regex — it understands domain context (HIPAA, PCI-DSS, GDPR) |
| **Schema fetcher + agent reasoning** | Tool returns raw field metadata; the agent does classification with visible step-by-step reasoning |
| **MCP for reads, custom tools for writes** | MongoDB MCP is read-only; CSFLE encryption uses pymongo directly |
| **Pydantic + response_schema** | Test data generator uses Gemini structured outputs — realistic schemas with guaranteed JSON format |

## PII Detection Flow

Instead of regex pattern matching, the agent follows a visible reasoning workflow:

1. **Schema Review** — Calls `fetch_schema` to get field names, types, sample values
2. **Domain Inference** — Reasons about what the database contains ("this is healthcare because...")
3. **Per-Field Classification** — For each field, shows why it is or isn't PII, cites regulations
4. **Risk Summary** — Groups findings by severity (CRITICAL / HIGH / MEDIUM / LOW)
5. **Recommendations** — Suggests encryption targets and remediation order

## Test Data Generator

```bash
export GEMINI_API_KEY="your-key"
uv run python -c "
from complyr.data.generator import generate_dataset
data = generate_dataset('healthcare', num_docs=50, output_dir='sample_data')
print(f'Generated {len(data)} collections')
"
```

Uses Gemini with `response_schema=DomainSchemas` (Pydantic) to generate realistic MongoDB schemas per domain, then fills values with faker. Supports: `healthcare`, `fintech`, `ecommerce`, `hr`, `education`, `government`.

## Project Structure

```
complyr/
├── pyproject.toml              # uv-managed, src/ layout
├── src/complyr/
│   ├── agent.py                # LlmAgent definition (4 tools + MCP + callbacks)
│   ├── server.py               # FastAPI + ADK Runner + htmx UI
│   ├── prompts/system.txt      # Agent system prompt with reasoning workflow
│   ├── data/
│   │   ├── models.py           # Pydantic models for Gemini response_schema
│   │   └── generator.py        # LLM-powered schema generator + faker values
│   └── tools/
│       ├── pii_scanner.py      # Schema fetcher (no regex patterns)
│       ├── mcp_config.py       # MongoDB MCP connection (StdioConnectionParams)
│       ├── apply_encryption.py # CSFLE field-level encryption
│       ├── audit_log.py        # JSONL audit trail + PII redaction
│       └── generate_report.py  # PDF compliance reports (reportlab)
├── tests/                      # 49 tests (no external deps)
├── deploy/
│   ├── Dockerfile              # Multi-stage, uv + Node.js for MCP
│   └── cloudbuild.yaml         # Cloud Run deployment
└── uv.lock
```

## Configuration

| Variable | Purpose | Default |
|----------|---------|---------|
| `GEMINI_API_KEY` | Gemini API key (dev) | — |
| `GOOGLE_CLOUD_PROJECT` | GCP project (Vertex AI, prod) | — |
| `MONGODB_URI` | Read-only MongoDB connection | `mongodb://localhost:27017` |
| `MONGODB_URI_WRITER` | Write-capable connection for encryption | — |
| `COMPLYR_HOME` | Runtime data directory | `os.getcwd()` |
| `AUDIT_LOG_PATH` | Path to JSONL audit log | `{COMPLYR_HOME}/audit.jsonl` |

## Testing

```bash
pytest tests/ -v        # 49 tests, no external deps
```

Test layers:
- **Unit** — tool functions in isolation (mock MongoDB)
- **Schema** — Pydantic model validation, faker value generation
- **Integration** — FastAPI endpoints with TestClient

## Deployment

```bash
# Set required secrets
gcloud secrets create mongodb-uri --replication-policy automatic
echo -n "mongodb+srv://..." | gcloud secrets versions add mongodb-uri --data-file=-

gcloud secrets create mongodb-uri-writer --replication-policy automatic
echo -n "mongodb+srv://..." | gcloud secrets versions add mongodb-uri-writer --data-file=-

# Build and deploy
gcloud builds submit --config deploy/cloudbuild.yaml
```

Requires: Google Cloud project with Cloud Run, Vertex AI, and Secret Manager APIs enabled, plus a MongoDB Atlas cluster.

## License

MIT — built for the Google Cloud Rapid Agent Hackathon 2026.
