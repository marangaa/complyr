# Complyr

**You don't know what sensitive data is sitting in your MongoDB database right now.** A forgotten email field, an unencrypted SSN, years of IP addresses in a logs collection — each one is a compliance violation waiting to happen.

Complyr finds it, shows you the risk, fixes it with one command, and generates a report your auditor will accept.

**Live Demo:** `https://complyr-69378957722.us-central1.run.app`

Built with Gemini 3 (Vertex AI), Google Cloud Agent Builder, and MongoDB MCP.  
[Google Cloud Rapid Agent Hackathon 2026](https://rapid-agent.devpost.com/) — MongoDB Partner Track.

---

## The Problem

Companies store sensitive data in MongoDB without knowing it:
- Customer emails in a `users` collection, never encrypted
- SSNs and credit card numbers saved by mistake
- Medical records without proper protections

The fines are real:
- GDPR: up to 4% of revenue or EUR 20 million
- HIPAA: up to $1.9 million per year
- PCI-DSS: $5K to $100K per month

Today most companies either hire a compliance auditor ($100K+/year) or hope nobody notices. Neither works well.

## What Complyr Does

1. **Connects** to your MongoDB database
2. **Scans** every collection to find sensitive fields
3. **Explains** the risk with specific regulations and why each field matters
4. **Encrypts** sensitive fields with one command
5. **Generates** a PDF report your auditor can review

It works continuously, not once a year. And it works from your terminal — no dashboard, no configuration wizard, no training needed.

---

## Quick Start

### You'll Need

- Python 3.13+
- Docker Desktop
- A Google Cloud account with Vertex AI enabled

### Setup

```bash
# Install dependencies
pip install -e .

# Set up your credentials
cp .env.example .env
# Add your GOOGLE_CLOUD_PROJECT to .env

# Start MongoDB
docker run -d --name complyr -p 27017:27017 \
  mongodb/mongodb-enterprise-server:8.3-ubi9-slim

# Seed test data (115 healthcare documents across 10 collections)
python scripts/seed_llm.py --patients 10

# Run a scan
python scripts/chat.py "scan the database"
```

### Terminal Chat

```bash
python scripts/chat.py
```

Type commands at the `>>>` prompt:

```
>>> scan the database
>>> fix CRITICAL
>>> generate report
>>> exit
```

See `scripts/chat.py --help` for one-shot mode.

---

## How It Works

When you ask Complyr to scan a database, it works through 5 steps — each visible to you:

1. **Lists what's there** — fetches field names, types, and real sample values from your collections
2. **Figures out the context** — determines what kind of data this is (healthcare records, financial data, customer lists)
3. **Classifies each field** — explains why it's sensitive and what regulation applies
4. **Summarizes the risk** — groups findings by how serious they are
5. **Recommends what to do** — tells you exactly what to encrypt and in what order

Each classification names the specific regulation (HIPAA Privacy Rule, PCI-DSS 4.0 Req 3.4, GDPR Art. 32, CCPA §1798.140).

### Example Output

```
>>> scan the database

CRITICAL: ssn (in patients) — PCI-DSS 4.0 Req 3.4, GDPR Art. 87
HIGH:     mrn, email, phone, diagnosis_codes, icd_code — HIPAA Privacy Rule
MEDIUM:   first_name, last_name, address, date_of_birth — GDPR Art. 4

Type 'fix CRITICAL' to encrypt the ssn field now.
Type 'fix HIGH' to encrypt all high-severity findings.
Type 'report' to generate a compliance report.
```

---

## Architecture

```
You (terminal) → chat.py
                   │
          ADK Runner (orchestration)
                   │
        ┌──────────┼──────────┐
        │          │          │
    Gemini      MCP Tools   Custom Tools
  (Vertex AI)   (Docker)    (pymongo)
        │          │          │
        │     MongoDB MCP   Schema fetch
        │     read-only     Encryption
        │          │       Report generation
        │          │          │
        └──────────┴──────────┘
                   │
          MongoDB Enterprise
          (Docker, port 27017)
```

- **Gemini (Vertex AI)**: Reasons about what data is sensitive and why
- **MCP server** (Docker container): Gives the agent read access to MongoDB
- **pymongo** (direct): Handles schema fetching and field encryption
- **Reports**: Generated as PDF files from the audit log

---

## Test Data

The database comes pre-seeded with realistic healthcare documents across 10 collections:

`patients`, `providers`, `encounters`, `conditions`, `medications`, `observations`, `immunizations`, `allergies`, `imaging_studies`, `claims`

To seed with a different number of patients (others scale automatically):

```bash
python scripts/seed_llm.py --patients 10    # ~115 docs
python scripts/seed_llm.py --patients 200   # ~2300 docs
```

---

## Project Files

```
complyr/
├── src/complyr/
│   ├── agent.py              # Agent definition and tool wiring
│   ├── server.py             # FastAPI server with SSE streaming
│   ├── prompts/system.txt    # 5-step classification procedure
│   ├── data/
│   │   ├── models.py         # Pydantic document models
│   │   └── generator.py      # Gemini-powered test data generator
│   └── tools/
│       ├── pii_scanner.py    # Schema metadata fetcher
│       ├── mcp_config.py     # Docker-based MCP connection
│       ├── apply_encryption.py  # CSFLE field encryption
│       ├── audit_log.py      # JSONL audit trail and PII redaction
│       └── generate_report.py   # PDF compliance reports
├── scripts/
│   ├── chat.py               # Terminal chat client
│   ├── seed_llm.py           # Database seed tool
│   ├── pre_checks.py         # System readiness checks
│   └── test_chat.py          # SSE endpoint tester
├── tests/                    # 68 passing tests
│   ├── test_agent.py         # Agent callbacks and wiring
│   ├── test_data_generator.py  # Models and prompt building
│   ├── test_server.py        # FastAPI endpoints
│   └── test_tools.py         # Schema, audit, encryption, reports
└── deploy/
    ├── Dockerfile
    └── cloudbuild.yaml       # Cloud Run deployment
```

---

## Configuration

| Variable | What it does |
|----------|-------------|
| `GOOGLE_CLOUD_PROJECT` | Your GCP project ID |
| `GOOGLE_GENAI_USE_VERTEXAI` | Use Vertex AI (set to `true`) |
| `MONGODB_URI` | MongoDB connection string |
| `AUDIT_LOG_PATH` | Where to save the audit log |

Copy `.env.example` to `.env` and set your values.

---

## Testing

```bash
python scripts/pre_checks.py    # 25 system readiness checks
pytest tests/ -v                # 68 tests
python scripts/test_chat.py "list collections"   # Test SSE chat
```

---

## Deployment

```bash
# Reads .env and deploys to Cloud Run
.\scripts\deploy.ps1
```

The deployed agent connects to MongoDB Atlas via the URI in `.env`. MCP transport switches to `npx` mode (no Docker needed on Cloud Run).

Demo URL: `https://complyr-69378957722.us-central1.run.app`

## Demo Databases

Two company profiles are pre-seeded on Atlas for the demo:

| Company | Domain | Database | Collections | Docs |
|---------|--------|----------|-------------|------|
| HealthFirst Medical | Healthcare (HIPAA) | `complyr_healthfirst` | 10 | 115 |
| PayStream | Fintech (PCI-DSS) | `complyr_paystream` | 4 | 89 |

To reseed: `python scripts/seed_llm.py --company all --patients 10 --customers 10`

## License

MIT — Google Cloud Rapid Agent Hackathon 2026
