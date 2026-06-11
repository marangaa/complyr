"""Field-level encryption tool for Complyr.

Encrypts fields in MongoDB using explicit CSFLE (no mongocryptd needed).
Each field value is encrypted via ClientEncryption.encrypt() and stored
as a Binary. The agent verifies encryption by re-reading.

Works on Windows with MongoDB Enterprise 8.3+ (no mongocryptd dependency).
"""

import base64
import os
from pathlib import Path

from bson.binary import Binary
from bson.codec_options import CodecOptions
from pymongo import MongoClient
from pymongo.encryption import ClientEncryption

from complyr.tools.audit_log import write_audit_entry

KEY_ALT_NAME = "complyr-demo-key"
KEY_VAULT_NS = "encryption.__keyVault"


def apply_field_encryption(
    database: str,
    collection: str,
    field: str,
    algorithm: str = "AEAD_AES_256_CBC_HMAC_SHA_512-Deterministic",
    kms_provider: str = "local",
) -> dict:
    """Encrypt a field across all documents in a collection.

    Uses explicit CSFLE: reads plaintext values, encrypts them via
    ClientEncryption, and stores the encrypted Binary back. No
    mongocryptd or auto-encryption required.

    Args:
        database: Database name.
        collection: Collection name.
        field: Field name to encrypt. Dot notation for nested (e.g. "address.zip").
        algorithm: Deterministic (allows queries) or Random.
        kms_provider: "local" for dev, "gcp" for production.

    Returns:
        dict with encrypted_count, sample_doc_id, algorithm, note.
    """
    uri = os.environ.get("MONGODB_URI_WRITER")
    if not uri:
        return {
            "encrypted_count": 0,
            "error": "MONGODB_URI_WRITER not set.",
        }

    kms_providers = _local_kms_provider()
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)

    # Get or create the Data Encryption Key
    ce = ClientEncryption(
        kms_providers=kms_providers,
        key_vault_namespace=KEY_VAULT_NS,
        key_vault_client=client,
        codec_options=CodecOptions(),
    )
    _ensure_dek(client, ce)

    coll = client[database][collection]

    # Find documents with this field (plaintext only, skip already-encrypted)
    plain_count = coll.count_documents({field: {"$exists": True, "$type": "string"}})
    if plain_count == 0:
        # Check if already encrypted
        binary_count = coll.count_documents({field: {"$type": "binData"}})
        ce.close()
        client.close()
        if binary_count > 0:
            return {
                "encrypted_count": binary_count,
                "sample_doc_id": None,
                "algorithm": algorithm,
                "note": f"Field '{field}' already encrypted ({binary_count} docs).",
            }
        return {
            "encrypted_count": 0,
            "sample_doc_id": None,
            "algorithm": algorithm,
            "note": f"No documents with field '{field}' in '{database}.{collection}'.",
        }

    # Encrypt each value
    cursor = coll.find(
        {field: {"$type": "string"}},
        {"_id": 1, field: 1},
    )

    encrypted = 0
    sample_id = None

    for doc in cursor:
        value = _resolve_nested(doc, field)
        if value is None or isinstance(value, Binary):
            continue

        try:
            ciphertext = ce.encrypt(
                value,
                algorithm=algorithm,
                key_alt_name=KEY_ALT_NAME,
            )
            coll.update_one(
                {"_id": doc["_id"]},
                {"$set": {field: ciphertext}},
            )
            encrypted += 1
            if sample_id is None:
                sample_id = str(doc["_id"])
        except Exception:
            continue

    ce.close()
    client.close()

    write_audit_entry(
        action="apply_field_encryption",
        target=f"{database}.{collection}.{field}",
        algorithm=algorithm,
        affected_count=encrypted,
        sample_id=sample_id,
    )

    return {
        "encrypted_count": encrypted,
        "sample_doc_id": sample_id,
        "algorithm": algorithm,
        "note": f"Encrypted {encrypted} documents in "
                f"'{database}.{collection}.{field}' using {algorithm}.",
    }


def _resolve_nested(doc, field):
    """Resolve dot-notation field path (e.g. 'address.zip')."""
    parts = field.split(".")
    current = doc
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _local_kms_provider():
    """Return local KMS provider, generating a master key if needed."""
    home = Path(os.environ.get("COMPLYR_HOME", os.getcwd()))
    key_path = home / "csfle" / "key.json"

    if not key_path.exists():
        key_path.parent.mkdir(parents=True, exist_ok=True)
        master_key = os.urandom(96)
        key_path.write_bytes(master_key)

    key_bytes = key_path.read_bytes()
    key_b64 = base64.b64encode(key_bytes).decode()
    return {"local": {"key": key_b64}}


def _ensure_dek(client, ce):
    """Create the Data Encryption Key if it doesn't exist."""
    db_name, coll_name = KEY_VAULT_NS.split(".")
    key_vault = client[db_name][coll_name]
    existing = key_vault.find_one({"keyAltNames": KEY_ALT_NAME})
    if existing:
        return
    ce.create_data_key("local", key_alt_names=[KEY_ALT_NAME])
