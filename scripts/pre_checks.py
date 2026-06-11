"""Pre-flight checks for Complyr before running the demo.

Run: python scripts/pre_checks.py
"""

import os
import sys
from pathlib import Path

# Load .env before anything else
_dotenv_path = Path(__file__).parent.parent / ".env"
if _dotenv_path.exists():
    for line in _dotenv_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

PASS = 0
FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  -- {detail}")


print("Complyr Pre-flight Checks")
print("=" * 60)

# 1. Agent imports
print("\n[1] Agent imports")
try:
    from complyr.agent import root_agent
    check("root_agent exists", root_agent is not None)
    check("agent name", root_agent.name == "complyr_root", root_agent.name)
    check("model set", root_agent.model == "gemini-3.1-pro-preview", root_agent.model)
    check("tools count", len(root_agent.tools) >= 2, f"{len(root_agent.tools)} tools")
    check("has callbacks", root_agent.after_tool_callback is not None)
except Exception as e:
    check("agent import", False, str(e))

# 2. Tool imports
print("\n[2] Tool imports")
try:
    from complyr.tools.pii_scanner import fetch_collection_schema, fetch_database_schema
    from complyr.tools.apply_encryption import apply_field_encryption
    from complyr.tools.generate_report import generate_audit_report
    from complyr.tools.audit_log import write_audit_entry, redact_response
    check("pii_scanner", True)
    check("apply_encryption", True)
    check("generate_report", True)
    check("audit_log", True)
except Exception as e:
    check("tool imports", False, str(e))

# 3. MongoDB connection
print("\n[3] MongoDB connection")
try:
    from pymongo import MongoClient
    c = MongoClient("localhost", 27017)
    c.admin.command("ping")
    check("ping", True)

    db = c["complyr_test"]
    colls = db.list_collection_names()
    check("collections exist", len(colls) >= 10, f"found {len(colls)}")
    total = sum(db[coll].count_documents({}) for coll in colls)
    check("docs exist", total >= 100, f"{total} docs")
    c.close()
except Exception as e:
    check("mongodb connect", False, str(e))

# 4. Schema tool against real DB
print("\n[4] Schema fetch tool")
try:
    schema = fetch_collection_schema("complyr_test", "patients")
    check("schema returned", schema is not None)
    fields = schema.get("fields", [])
    check("fields > 0", len(fields) > 0, f"{len(fields)} fields")
    sample = fields[0]
    has_name = "name" in sample
    has_type = "type" in sample
    check("field has name+type", has_name and has_type, str(list(sample.keys())[:3]))
except Exception as e:
    check("schema fetch", False, str(e))

# 5. Report generation
print("\n[5] Report generation")
try:
    report = generate_audit_report()
    check("report returned", report is not None)
    has_filename = "report_filename" in report
    check("has filename", has_filename, report.get("report_filename", ""))
    has_path = "report_path" in report
    check("has path", has_path)
except Exception as e:
    check("report generation", False, str(e))

# 6. Server starts
print("\n[6] Server endpoints")
try:
    from complyr.server import app
    from fastapi.testclient import TestClient

    client = TestClient(app)
    r = client.get("/health")
    check("GET /health", r.status_code == 200, str(r.status_code))

    r = client.get("/")
    check("GET / returns HTML", r.status_code == 200 and "html" in r.headers.get("content-type", "").lower())

    r = client.get("/reports")
    check("GET /reports", r.status_code == 200)

    r = client.get("/reports/nonexistent.pdf")
    check("GET /reports/404", r.status_code == 404, str(r.status_code))
except Exception as e:
    check("server endpoints", False, str(e))

# 7. PII redaction
print("\n[7] PII redaction")
try:
    resp = redact_response("mongo_find", {"documents": [{"email": "a@b.com", "ssn": "111-22-3333", "name": "John"}]})
    docs = resp.get("documents", [{}])
    first = docs[0] if docs else {}
    check("email redacted", first.get("email") == "[REDACTED]", str(first.get("email")))
    check("ssn redacted", first.get("ssn") == "[REDACTED]", str(first.get("ssn")))
    check("name kept", first.get("name") == "John", str(first.get("name")))
except Exception as e:
    check("pii redaction", False, str(e))

# Summary
print("\n" + "=" * 60)
print(f"Results: {PASS} passed, {FAIL} failed out of {PASS + FAIL} checks")
if FAIL > 0:
    print("SOME CHECKS FAILED — fix above issues before demo")
    sys.exit(1)
else:
    print("ALL CHECKS PASSED — ready for demo!")
    sys.exit(0)
