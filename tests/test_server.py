"""Tests for the FastAPI server endpoints."""
import json
import warnings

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
        assert "chat/stream" in resp.text

    def test_status_endpoint(self):
        resp = client.get("/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "status" in data
        assert "mongo" in data

    def test_reports_list(self):
        resp = client.get("/reports")
        assert resp.status_code == 200

    def test_report_not_found(self):
        resp = client.get("/reports/nonexistent.pdf")
        assert resp.status_code == 404


class TestChatStream:
    def test_chat_stream_missing_message(self):
        resp = client.get("/chat/stream")
        assert resp.status_code == 422  # validation error

    def test_chat_stream_empty_message(self):
        resp = client.get("/chat/stream", params={"message": ""})
        assert resp.status_code == 200
