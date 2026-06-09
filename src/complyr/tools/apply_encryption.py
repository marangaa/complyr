"""Field-level encryption tool for Complyr.

Applies MongoDB client-side field-level encryption (CSFLE) to a specified
field in a MongoDB collection. This is the "one-click fix" that powers the
demo climax.

The tool uses a separate MongoDB client with a CSFLE schema map configured.
This is separate from the read-only MCP connection — writes go through a
dedicated encrypted client.
"""

import os
from typing import Optional

from pymongo import MongoClient
from pymongo.encryption import AutoEncryptionOpts

from complyr.tools.audit_log import write_audit_entry


def apply_field_encryption(
    database: str,
    collection: str,
    field: str,
    algorithm: str = "AEAD_AES_256_CBC_HMAC_SHA_512-Deterministic",
    kms_provider: str = "local",
) -> dict:
    """Apply field-level encryption to a MongoDB field.

    Encrypts an existing unencrypted field in-place by reading each document
    through a CSFLE-configured client and rewriting it transparently. The
    driver handles the actual encryption and decryption based on the schema
    map provided.

    Args:
        database: Database name (e.g. "sample_analytics").
        collection: Collection name (e.g. "customers").
        field: Field path to encrypt (e.g. "email" or "address.zip").
            Nested paths use dot notation.
        algorithm: CSFLE encryption algorithm. Default is deterministic
            (AEAD_AES_256_CBC_HMAC_SHA_512-Deterministic) which allows
            equality queries on the encrypted field. Alternative:
            AEAD_AES_256_CBC_HMAC_SHA_512-Random (randomized, no queries).
        kms_provider: Key management provider. "local" for local dev,
            "gcp" for GCP Cloud KMS in production.

    Returns:
        dict with:
            encrypted_count (int): Number of documents encrypted.
            sample_doc_id (str | None): _id of one affected document.
            algorithm (str): The algorithm used.
            note (str): Context for the user.
    """
    uri = os.environ.get("MONGODB_URI_WRITER")
    if not uri:
        return {
            "encrypted_count": 0,
            "error": "MONGODB_URI_WRITER not set. Cannot apply encryption.",
        }

    # Build a local KMS provider for the hackathon demo.
    # The key is generated once and stored at ./csfle/key.json.
    # Post-hackathon, use GCP Cloud KMS via the GCP KMS provider.
    kms_providers = _local_kms_provider()
    schema_map = _build_schema_map(database, collection, field, algorithm)

    client = MongoClient(
        uri,
        auto_encryption_opts=AutoEncryptionOpts(
            kms_providers=kms_providers,
            schema_map=schema_map,
        ),
    )
    coll = client[database][collection]

    # Count documents that have this field with a non-null value
    count = coll.count_documents({field: {"$exists": True, "$ne": None}})
    if count == 0:
        client.close()
        return {
            "encrypted_count": 0,
            "sample_doc_id": None,
            "algorithm": algorithm,
            "note": f"No documents found with field '{field}' in "
                    f"'{database}.{collection}'.",
        }

    # Read a sample document for the return value
    sample = coll.find_one(
        {field: {"$exists": True, "$ne": None}},
        {"_id": 1},
    )

    # Rewrite each document through the encrypted client.
    # Because the client has AutoEncryptionOpts configured, reading and
    # writing through it transparently encrypts the specified fields.
    cursor = coll.find(
        {field: {"$exists": True, "$ne": None}},
        {"_id": 1},
    )
    ids = [doc["_id"] for doc in cursor]
    for _id in ids:
        doc = coll.find_one({"_id": _id})
        if doc:
            coll.replace_one({"_id": _id}, doc)

    client.close()

    # Audit the action
    write_audit_entry(
        action="apply_field_encryption",
        target=f"{database}.{collection}.{field}",
        algorithm=algorithm,
        affected_count=len(ids),
        sample_id=str(sample["_id"]) if sample else None,
    )

    return {
        "encrypted_count": len(ids),
        "sample_doc_id": str(sample["_id"]) if sample else None,
        "algorithm": algorithm,
        "note": f"Encrypted {len(ids)} documents in "
                f"'{database}.{collection}.{field}' using {algorithm}.",
    }


def _local_kms_provider() -> dict:
    """Return a local KMS provider with the dev master key.

    The key is stored at complyr/csfle/key.json. If it doesn't exist,
    we generate one. This is for dev/demo only — production uses GCP KMS.
    """
    import json
    from pathlib import Path

    home = Path(os.environ.get("COMPLYR_HOME", os.getcwd()))
    key_path = home / "csfle" / "key.json"

    if not key_path.exists():
        # Generate a 96-byte local master key
        import base64
        local_master_key = os.urandom(96)
        key_path.parent.mkdir(parents=True, exist_ok=True)
        key_path.write_bytes(local_master_key)
        key_base64 = base64.b64encode(local_master_key).decode("utf-8")
    else:
        import base64
        key_bytes = key_path.read_bytes()
        key_base64 = base64.b64encode(key_bytes).decode("utf-8")

    return {"local": {"key": key_base64}}


def _build_schema_map(
    database: str,
    collection: str,
    field: str,
    algorithm: str,
) -> dict:
    """Build a CSFLE schema map for a single field.
    """
    import base64
    from pathlib import Path

    home = Path(os.environ.get("COMPLYR_HOME", os.getcwd()))
    key_path = home / "csfle" / "key.json"
    if not key_path.exists():
        _local_kms_provider()  # generates it

    # Simple schema: encrypt the target field with a local key.
    # For production, this would use keyAltNames from the GCP KMS key vault.
    return {
        f"{database}.{collection}": {
            "bsonType": "object",
            "encryptMetadata": {
                "keyId": "/alt-name/complyr-demo-key",
                "algorithm": algorithm,
            },
            "properties": {
                field: {
                    "encrypt": {
                        "bsonType": "string",
                        "algorithm": algorithm,
                    }
                }
            },
        }
    }
