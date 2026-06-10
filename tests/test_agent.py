"""Tests for the root agent — import, callbacks, and tool wiring."""

from unittest.mock import MagicMock

import pytest
from google.adk.tools.base_tool import BaseTool


def _mock_tool_ctx(**kwargs) -> MagicMock:
    """Create a minimal mock ToolContext for callback tests."""
    ctx = MagicMock()
    for k, v in kwargs.items():
        setattr(ctx, k, v)
    return ctx


class TestAgentImports:
    def test_agent_imports(self):
        from complyr.agent import root_agent
        assert root_agent is not None
        assert root_agent.name == "complyr_root"
        assert len(root_agent.tools) == 5

    def test_agent_model(self):
        from complyr.agent import root_agent
        assert root_agent.model == "gemini-3.1-pro-preview"

    def test_agent_has_callbacks(self):
        from complyr.agent import root_agent, _after_tool_callback, _on_tool_error_callback
        assert root_agent.after_tool_callback is _after_tool_callback
        assert root_agent.on_tool_error_callback is _on_tool_error_callback


class TestToolFunctions:
    def test_fetch_schema(self):
        from complyr.agent import fetch_schema
        import inspect
        sig = inspect.signature(fetch_schema)
        params = list(sig.parameters.keys())
        assert "database" in params
        assert "collection" in params

    def test_fetch_db_schema(self):
        from complyr.agent import fetch_db_schema
        import inspect
        sig = inspect.signature(fetch_db_schema)
        assert "database" in sig.parameters

    def test_generate_report(self):
        from complyr.agent import generate_report
        import inspect
        sig = inspect.signature(generate_report)
        assert len(sig.parameters) == 0


def _make_mock_tool(name: str) -> BaseTool:
    return BaseTool(name=name, description="test tool")


class TestAfterToolCallback:
    def test_skips_non_mongo_tools(self):
        from complyr.agent import _after_tool_callback
        tool = _make_mock_tool("fetch_schema")
        result = _after_tool_callback(tool, {}, _mock_tool_ctx(), {"data": "test"})
        assert result == {"data": "test"}

    def test_redacts_mongo_tool_response(self):
        from complyr.agent import _after_tool_callback
        tool = _make_mock_tool("mongo_find")
        response = {"documents": [{"email": "a@b.com", "ssn": "123-45-6789", "name": "Alice"}]}
        result = _after_tool_callback(tool, {}, _mock_tool_ctx(), response)
        assert result["documents"][0]["email"] == "[REDACTED]"
        assert result["documents"][0]["ssn"] == "[REDACTED]"
        assert result["documents"][0]["name"] == "Alice"

    def test_none_response_passthrough(self):
        from complyr.agent import _after_tool_callback
        tool = _make_mock_tool("mongo_find")
        result = _after_tool_callback(tool, {}, _mock_tool_ctx(), None)
        assert result is None


class TestOnToolErrorCallback:
    def test_returns_error_dict(self):
        from complyr.agent import _on_tool_error_callback
        tool = _make_mock_tool("mongo_list-databases")
        result = _on_tool_error_callback(tool, {}, _mock_tool_ctx(), Exception("connection refused"))
        assert "error" in result
        assert "connection refused" in result["error"]
        assert result["tool"] == "mongo_list-databases"

    def test_includes_mongo_guide(self):
        from complyr.agent import _on_tool_error_callback
        tool = _make_mock_tool("mongo_find")
        result = _on_tool_error_callback(tool, {}, _mock_tool_ctx(), Exception("timeout"))
        assert "MongoDB connection" in result["error"]

    def test_includes_encrypt_guide(self):
        from complyr.agent import _on_tool_error_callback
        tool = _make_mock_tool("apply_field_encryption")
        result = _on_tool_error_callback(tool, {}, _mock_tool_ctx(), Exception("key error"))
        assert "MONGODB_URI_WRITER" in result["error"]
