"""Audit logging for Complyr.

Every tool action is logged to a JSONL file with timestamp, action type,
target, and metadata. This is the compliance deliverable — the audit log
proves what the agent did and when.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

def _get_audit_path() -> Path:
    return Path(os.environ.get("AUDIT_LOG_PATH", "./audit.jsonl"))


def write_audit_entry(**fields) -> None:
    """Append a JSONL audit entry.

    Args:
        **fields: Arbitrary key-value pairs. Common fields:
            action (str): The action performed (scan, encrypt, report, etc.)
            target (str): The target database/collection/field
            affected_count (int): Number of documents affected
            tool (str): The tool that performed the action
            severity (str): HIGH|MEDIUM|LOW severity level
            finding_type (str): Type of PII found
            regulation (str): Applicable regulation
    """
    path = _get_audit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        **fields,
    }
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")


# Fields considered PII — matched by name (case-insensitive prefix).
# When an MCP tool returns documents containing these fields, the response
# should be redacted before it reaches the LLM context.
PII_FIELDS = frozenset({
    "email",
    "phone",
    "phone_number",
    "ssn",
    "social_security",
    "social_security_number",
    "credit_card",
    "credit_card_number",
    "cc_number",
    "card_number",
    "address",
    "ip",
    "ip_address",
    "first_name",
    "last_name",
    "full_name",
    "dob",
    "date_of_birth",
    "passport",
    "passport_number",
    "driver_license",
    "driver_license_number",
    "bank_account",
    "bank_account_number",
    "routing_number",
    "tax_id",
    "ein",
    "national_id",
})


def redact_response(tool_name: str, response: dict) -> dict:
    """Redact PII fields from an MCP tool response before it reaches the LLM.

    MCP tool responses are appended verbatim to the LLM prompt window.
    If a find/aggregate returns documents with PII fields, those values
    enter the model context. We redact them here and log the raw read
    to the audit trail.

    Args:
        tool_name: The name of the tool that produced this response.
        response: The raw tool response dict.

    Returns:
        The response dict with PII field values replaced by "[REDACTED]".
    """
    # Only redact read-like MCP tools
    if not tool_name.startswith("mongo_"):
        return response
    if tool_name not in ("mongo_find", "mongo_aggregate", "mongo_export"):
        return response

    documents = response.get("documents", [])
    if not documents:
        return response

    # Log the raw read for audit
    doc_count = len(documents)
    write_audit_entry(
        action="raw_read",
        tool=tool_name,
        doc_count=doc_count,
    )

    # Redact PII fields in each document
    redacted_docs = []
    for doc in documents:
        if isinstance(doc, dict):
            redacted_docs.append({
                k: "[REDACTED]"
                if k.lower().replace(" ", "_") in PII_FIELDS
                else v
                for k, v in doc.items()
            })
        else:
            redacted_docs.append(doc)

    return {**response, "documents": redacted_docs}
