"""Tests for complyr tools — audit_log, schema_fetcher, redact, report generation."""

import json
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from complyr.tools.audit_log import write_audit_entry, redact_response, PII_FIELDS
from complyr.tools.pii_scanner import fetch_collection_schema, fetch_database_schema


class TestAuditLog:
    def test_write_and_read_entry(self, tmp_path: Path):
        log_path = tmp_path / "audit.jsonl"
        with patch.dict(os.environ, {"AUDIT_LOG_PATH": str(log_path)}):
            write_audit_entry(action="test", target="db.coll", count=42)
            write_audit_entry(action="scan", target="db.coll2", severity="HIGH")

        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 2
        e1 = json.loads(lines[0])
        assert e1["action"] == "test"
        assert e1["target"] == "db.coll"
        assert e1["count"] == 42
        assert "ts" in e1

        e2 = json.loads(lines[1])
        assert e2["action"] == "scan"
        assert e2["severity"] == "HIGH"

    def test_creates_directory(self, tmp_path: Path):
        log_path = tmp_path / "subdir" / "audit.jsonl"
        with patch.dict(os.environ, {"AUDIT_LOG_PATH": str(log_path)}):
            write_audit_entry(action="create_dir")
        assert log_path.exists()

    def test_pii_fields_are_lowercase(self):
        assert all(f == f.lower() for f in PII_FIELDS)
        assert "email" in PII_FIELDS
        assert "ssn" in PII_FIELDS
        assert "credit_card_number" in PII_FIELDS

    def test_empty_audit_log(self, tmp_path: Path):
        log_path = tmp_path / "empty.jsonl"
        log_path.write_text("")
        with patch.dict(os.environ, {"AUDIT_LOG_PATH": str(log_path)}):
            from complyr.tools.generate_report import generate_audit_report
            result = generate_audit_report()
        assert result["finding_count"] == 0
        assert result["action_count"] == 0


class TestRedactResponse:
    def test_redacts_pii_in_find(self):
        response = {
            "documents": [
                {"_id": "1", "email": "user@example.com", "name": "Alice"},
                {"_id": "2", "email": "bob@example.com", "ssn": "123-45-6789"},
            ]
        }
        result = redact_response("mongo_find", response)
        for doc in result["documents"]:
            assert doc["email"] == "[REDACTED]"
        assert result["documents"][0]["name"] == "Alice"
        assert result["documents"][1]["ssn"] == "[REDACTED]"

    def test_skips_non_mongo_tools(self):
        response = {"documents": [{"email": "test@test.com"}]}
        result = redact_response("apply_field_encryption", response)
        assert result["documents"][0]["email"] == "test@test.com"

    def test_skips_non_read_tools(self):
        response = {"documents": [{"email": "test@test.com"}]}
        result = redact_response("mongo_count", response)
        assert result["documents"][0]["email"] == "test@test.com"

    def test_empty_documents(self):
        result = redact_response("mongo_find", {"documents": []})
        assert result["documents"] == []

    def test_non_dict_documents(self):
        result = redact_response("mongo_find", {"documents": ["string", 42]})
        assert result["documents"] == ["string", 42]


class TestSchemaFetcher:
    @patch("complyr.tools.pii_scanner.MongoClient")
    def test_fetch_schema_returns_fields(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_coll = mock_client.__getitem__.return_value.__getitem__.return_value
        mock_coll.aggregate.return_value = [
            {"_id": "1", "email": "user@example.com", "age": 30, "address": {"city": "NYC"}},
            {"_id": "2", "email": "bob@test.com", "age": 25},
            {"_id": "3", "email": None, "age": 40, "tags": ["a", "b"]},
        ]
        mock_coll.estimated_document_count.return_value = 100

        with patch.dict(os.environ, {"MONGODB_URI": "mongodb://test:27017"}):
            result = fetch_collection_schema("test_db", "test_coll")

        assert result["database"] == "test_db"
        assert result["total_docs"] == 100
        assert len(result["fields"]) >= 4  # _id, email, age, address + nested city, tags

        field_names = {f["name"] for f in result["fields"]}
        assert "_id" in field_names
        assert "email" in field_names
        assert "age" in field_names
        assert "address" in field_names
        assert "address.city" in field_names
        assert "tags" in field_names

        # Check sample values
        email_field = next(f for f in result["fields"] if f["name"] == "email")
        assert len(email_field["sample_values"]) > 0

    @patch("complyr.tools.pii_scanner.MongoClient")
    def test_fetch_schema_empty_collection(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_coll = mock_client.__getitem__.return_value.__getitem__.return_value
        mock_coll.aggregate.return_value = []

        with patch.dict(os.environ, {"MONGODB_URI": "mongodb://test:27017"}):
            result = fetch_collection_schema("test_db", "empty_coll")
        assert "Collection is empty" in result.get("note", "")

    @patch("complyr.tools.pii_scanner.MongoClient")
    def test_fetch_database_schema(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_db = mock_client.__getitem__.return_value
        mock_db.list_collection_names.return_value = ["users", "orders"]

        with patch.dict(os.environ, {"MONGODB_URI": "mongodb://test:27017"}):
            result = fetch_database_schema("test_db")
        assert result["collection_count"] == 2

    def test_no_mongo_uri(self):
        with patch.dict(os.environ, {}, clear=True):
            result = fetch_collection_schema("db", "coll")
        assert "error" in result

    @patch("complyr.tools.pii_scanner.MongoClient")
    def test_schema_includes_null_percent(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_coll = mock_client.__getitem__.return_value.__getitem__.return_value
        mock_coll.aggregate.return_value = [
            {"_id": "1", "email": "a@b.com"},
            {"_id": "2", "email": None},
            {"_id": "3", "email": "c@d.com"},
        ]
        mock_coll.estimated_document_count.return_value = 10

        with patch.dict(os.environ, {"MONGODB_URI": "mongodb://test:27017"}):
            result = fetch_collection_schema("db", "coll")

        email_field = next(f for f in result["fields"] if f["name"] == "email")
        assert email_field["null_percent"] == pytest.approx(33.3, rel=0.1)
        assert email_field["is_nested"] is False
        assert email_field["is_array"] is False


class TestReportGeneration:
    def test_generates_pdf_from_log(self, tmp_path: Path):
        log_path = tmp_path / "audit.jsonl"
        entries = [
            {"ts": "2026-06-08T12:00:00Z", "action": "scan", "finding_type": "Email",
             "severity": "HIGH", "target": "db.users.email", "doc_count": 100,
             "regulation": "GDPR Art. 4(1)"},
            {"ts": "2026-06-08T12:01:00Z", "action": "apply_field_encryption",
             "target": "db.users.email", "affected_count": 100,
             "algorithm": "AEAD_AES_256_CBC_HMAC_SHA_512-Deterministic"},
        ]
        log_path.write_text("\n".join(json.dumps(e) for e in entries))

        with patch.dict(os.environ, {"AUDIT_LOG_PATH": str(log_path), "COMPLYR_HOME": str(tmp_path)}):
            from complyr.tools.generate_report import generate_audit_report
            result = generate_audit_report()

        assert result["finding_count"] == 1
        assert result["action_count"] == 1
        assert result["page_count"] > 0
        assert Path(result["report_path"]).exists()

    def test_empty_log_generates_report(self, tmp_path: Path):
        log_path = tmp_path / "empty.jsonl"
        log_path.write_text("")

        with patch.dict(os.environ, {"AUDIT_LOG_PATH": str(log_path), "COMPLYR_HOME": str(tmp_path)}):
            from complyr.tools.generate_report import generate_audit_report
            result = generate_audit_report()
        assert result["finding_count"] == 0
        assert Path(result["report_path"]).exists()
