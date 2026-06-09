"""Schema fetcher for Complyr.

This is NOT a PII scanner. It connects to MongoDB, samples documents,
and returns raw schema information to the agent. The agent uses its own
LLM reasoning to classify PII fields (see system prompt for the
step-by-step reasoning workflow).

No regex patterns, no hardcoded PII types, no confidence scoring.
"""

import os
import time
from typing import Any

from pymongo import MongoClient


def _get_client() -> MongoClient | None:
    """Get a read-only MongoDB client from env vars."""
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        return None
    return MongoClient(uri, serverSelectionTimeoutMS=5000)


def fetch_collection_schema(
    database: str,
    collection: str,
    sample_size: int = 20,
) -> dict[str, Any]:
    """Fetch schema information for a MongoDB collection.

    Samples documents to discover field names, types, sample values,
    and null percentages. Returns raw data for the agent to reason over.

    Args:
        database: Database name.
        collection: Collection name.
        sample_size: Number of documents to sample (default 20).

    Returns:
        dict with:
            database (str): Database name.
            collection (str): Collection name.
            total_docs (int): Estimated document count.
            fields (list[dict]): Schema fields with:
                name (str): Field path (dot notation for nested).
                type (str): BSON type name.
                sample_values (list): Up to 5 example values.
                null_percent (float): Percentage of sampled docs with null.
                is_nested (bool): Whether this is a sub-document field.
                is_array (bool): Whether this is an array field.
            scan_duration_ms (float): Time taken for the fetch.
            error (str): Error message if any.
    """
    t0 = time.time()
    client = _get_client()
    if not client:
        return {
            "database": database,
            "collection": collection,
            "total_docs": 0,
            "fields": [],
            "scan_duration_ms": 0,
            "error": "MONGODB_URI not set",
        }

    db = client[database]
    coll = db[collection]
    total_docs = coll.estimated_document_count()

    # Sample documents
    cursor = coll.aggregate([{"$sample": {"size": sample_size}}])
    samples = list(cursor)
    if not samples:
        client.close()
        return {
            "database": database,
            "collection": collection,
            "total_docs": total_docs,
            "fields": [],
            "scan_duration_ms": 0,
            "note": "Collection is empty.",
        }

    # Build schema from samples
    field_stats: dict[str, dict] = {}

    def _process_doc(obj, prefix=""):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else key
            if path not in field_stats:
                field_stats[path] = {
                    "name": path,
                    "type": type(value).__name__,
                    "values": [],
                    "null_count": 0,
                    "is_nested": isinstance(value, dict),
                    "is_array": isinstance(value, list),
                }
            if value is None:
                field_stats[path]["null_count"] += 1
            else:
                if len(field_stats[path]["values"]) < 5:
                    val = _sample_value(value)
                    if val is not None:
                        field_stats[path]["values"].append(val)
            if isinstance(value, dict):
                _process_doc(value, path)

    for doc in samples:
        _process_doc(doc)

    total_samples = len(samples)
    fields = []
    for info in field_stats.values():
        fields.append({
            "name": info["name"],
            "type": info["type"],
            "sample_values": info["values"],
            "null_percent": round((info["null_count"] / total_samples) * 100, 1),
            "is_nested": info["is_nested"],
            "is_array": info["is_array"],
        })

    # Sort fields: top-level first, then nested
    fields.sort(key=lambda f: (f["name"].count("."), f["name"]))

    client.close()
    duration_ms = (time.time() - t0) * 1000

    return {
        "database": database,
        "collection": collection,
        "total_docs": total_docs,
        "fields": fields,
        "scan_duration_ms": round(duration_ms, 1),
    }


def _sample_value(value: Any) -> Any:
    """Extract a sample value for schema reporting."""
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        if value and isinstance(value[0], (str, int, float, bool)):
            return value[:3]
        return f"array[{len(value)} items]"
    if isinstance(value, dict):
        return f"object{{{', '.join(list(value.keys())[:5])}}}"
    return str(value)[:100]


def fetch_database_schema(database: str) -> dict[str, Any]:
    """Fetch schema for all collections in a database.

    Args:
        database: Database name.

    Returns:
        dict with database-level schema overview.
    """
    client = _get_client()
    if not client:
        return {"database": database, "error": "MONGODB_URI not set", "collections": []}

    coll_names = client[database].list_collection_names()
    client.close()

    results = []
    for coll_name in sorted(coll_names):
        results.append(fetch_collection_schema(database, coll_name))

    return {
        "database": database,
        "collection_count": len(results),
        "collections": results,
    }
