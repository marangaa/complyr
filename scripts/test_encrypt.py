"""Test CSFLE explicit encryption — verify the flow works without mongocryptd."""
import base64
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# Load .env
_dotenv = Path(__file__).parent.parent / ".env"
if _dotenv.exists():
    for line in _dotenv.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))

print("=== CSFLE Explicit Encryption Test ===\n")

# Step 1: Master key
key_path = Path("csfle/key.json")
if not key_path.exists():
    key_path.parent.mkdir(parents=True, exist_ok=True)
    master_key = os.urandom(96)
    key_path.write_bytes(master_key)
    print(f"Created master key at {key_path}")
else:
    master_key = key_path.read_bytes()
    print(f"Using existing master key ({len(master_key)} bytes)")

key_base64 = base64.b64encode(master_key).decode()
kms_providers = {"local": {"key": key_base64}}

# Step 2: Create DEK
from pymongo import MongoClient
from pymongo.encryption import ClientEncryption
from bson.codec_options import CodecOptions
from bson.binary import Binary

URI = os.environ.get("MONGODB_URI_WRITER", "mongodb://localhost:27017")
KEY_VAULT_NS = "encryption.__keyVault"
ALGO = "AEAD_AES_256_CBC_HMAC_SHA_512-Deterministic"
ALT_NAME = "complyr-demo-key"

client = MongoClient(URI)

# Check for existing DEK
key_vault_db, key_vault_coll = KEY_VAULT_NS.split(".")
key_vault = client[key_vault_db][key_vault_coll]
existing = key_vault.find_one({"keyAltNames": ALT_NAME})

if existing:
    dek_id = existing["_id"]
    print(f"Reusing DEK: {dek_id}")
else:
    print("Creating new DEK...")
    ce = ClientEncryption(
        kms_providers=kms_providers,
        key_vault_namespace=KEY_VAULT_NS,
        key_vault_client=client,
        codec_options=CodecOptions(),
    )
    dek_id = ce.create_data_key("local", key_alt_names=[ALT_NAME])
    ce.close()
    print(f"Created DEK: {dek_id}")

# Step 3: Explicitly encrypt a field value
ce = ClientEncryption(
    kms_providers=kms_providers,
    key_vault_namespace=KEY_VAULT_NS,
    key_vault_client=client,
    codec_options=CodecOptions(),
)

print("\n--- Before Encryption ---")
db = client["complyr_test"]
coll = db["patients"]
doc = coll.find_one({"ssn": {"$exists": True, "$ne": None}})
if not doc:
    print("No doc found")
    client.close()
    sys.exit(1)

plain_ssn = doc["ssn"]
print(f"  _id: {doc['_id']}")
print(f"  ssn: {plain_ssn}")
print(f"  ssn type: {type(plain_ssn).__name__}")

# Don't double-encrypt
if isinstance(plain_ssn, Binary):
    print("  Already binary — skip")
    ce.close()
    client.close()
    sys.exit(0)

# Encrypt the value explicitly
print("\nEncrypting ssn field...")
encrypted_ssn = ce.encrypt(
    plain_ssn,
    algorithm=ALGO,
    key_id=dek_id,
)
print(f"  Encrypted type: {type(encrypted_ssn).__name__}")

# Store it back
result = coll.update_one(
    {"_id": doc["_id"]},
    {"$set": {"ssn": encrypted_ssn}},
)
print(f"  Update result: matched={result.matched_count}, modified={result.modified_count}")

# Step 4: Verify
print("\n--- After Encryption (read with plain client) ---")
plain_doc = coll.find_one({"_id": doc["_id"]})
stored_ssn = plain_doc["ssn"]
print(f"  ssn: {stored_ssn}")
print(f"  ssn type: {type(stored_ssn).__name__}")

if isinstance(stored_ssn, Binary):
    # Try explicit decryption
    decrypted = ce.decrypt(stored_ssn)
    print(f"  Decrypted: {decrypted}")
    print(f"\nSUCCESS: Field is encrypted (Binary subtype={stored_ssn.subtype})")
    print(f"         Decrypted value matches original: {decrypted == plain_ssn}")
else:
    print("\nFAILED: Field not encrypted")

ce.close()
client.close()
print("\nDone.")
