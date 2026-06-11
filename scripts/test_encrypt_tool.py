"""Quick test of the encryption tool."""
import os
from pathlib import Path

# Load .env
_dotenv = Path(__file__).parent.parent / ".env"
if _dotenv.exists():
    for line in _dotenv.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))

os.environ["COMPLYR_HOME"] = str(Path(__file__).parent.parent)

from complyr.tools.apply_encryption import apply_field_encryption

print("=== Encrypt patients.phone ===")
result = apply_field_encryption("complyr_test", "patients", "phone")
print(f"Result: {result}")

# Verify
from pymongo import MongoClient
c = MongoClient(os.environ.get("MONGODB_URI_WRITER", "mongodb://localhost:27017"))
coll = c["complyr_test"]["patients"]
doc = coll.find_one({"phone": {"$exists": True}})
if doc:
    from bson.binary import Binary
    print(f"\nVerify phone field: type={type(doc['phone']).__name__}")
    if isinstance(doc["phone"], Binary):
        print(f"  SUCCESS: Encrypted (subtype={doc['phone'].subtype})")
    else:
        print(f"  Value: {doc['phone']}")
c.close()
