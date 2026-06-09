"""Tests for the FastAPI server endpoints."""
import warnings
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)

from complyr.server import app

client = TestClient(app)


class TestServerHealth:
    def test_health_endpoint(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"

    def test_index_returns_html(self):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "Complyr" in resp.text

    def test_chat_empty_message(self):
        resp = client.post("/chat", data={"message": ""})
        assert resp.status_code == 200

    def test_chat_returns_html(self):
        resp = client.post("/chat", data={"message": "hello"})
        assert resp.status_code == 200
        assert "msg agent" in resp.text

    def test_reports_list(self):
        resp = client.get("/reports")
        assert resp.status_code == 200

    def test_report_not_found(self):
        resp = client.get("/reports/nonexistent.pdf")
        assert resp.status_code == 404


class TestFormatter:
    def test_code_block_formatting(self):
        from complyr.server import _format_response
        text = "Here is some `inline code` and a block:\n```python\nx = 1\n```"
        result = _format_response(text)
        assert "<code>inline code</code>" in result
        assert "<pre>" in result

    def test_simple_text(self):
        from complyr.server import _format_response
        result = _format_response("Hello\nWorld")
        assert "<br>" in result
