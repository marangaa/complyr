"""End-to-end test for the Complyr agent.

Requires:
- Docker MongoDB container (port 27017)
- mongodb/mongodb-mcp-server:latest image cached
- Vertex AI credentials (ADC or GEMINI_API_KEY)
"""

import asyncio
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root
load_dotenv()

from google.adk.runners import Runner
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.genai import types

from complyr.agent import root_agent


async def test_minimal():
    """Test agent responds without using any tools."""
    svc = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name="complyr", session_service=svc)
    session = await svc.create_session(app_name="complyr", user_id="e2e")

    msg = types.Content(
        role="user",
        parts=[types.Part(text="Say hello — do not use any tools.")],
    )
    full = ""
    async for event in runner.run_async(
        session_id=session.id, user_id="e2e", new_message=msg
    ):
        if event.content and event.content.parts:
            for p in event.content.parts:
                if p.text:
                    print(p.text, end="")
                    full += p.text
    print()
    assert len(full) > 0, "Agent should return a response"
    print(f"[PASS] minimal — {len(full)} chars")
    return True


async def test_list_databases():
    """Test agent uses MongoDB MCP tool to list databases."""
    svc = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name="complyr", session_service=svc)
    session = await svc.create_session(app_name="complyr", user_id="e2e-db")

    msg = types.Content(
        role="user",
        parts=[types.Part(text="List all databases in MongoDB and their collections.")],
    )
    full = ""
    tool_calls = 0
    async for event in runner.run_async(
        session_id=session.id, user_id="e2e-db", new_message=msg
    ):
        if event.content and event.content.parts:
            for p in event.content.parts:
                if p.text:
                    full += p.text
                if hasattr(p, "function_call") and p.function_call:
                    tool_calls += 1
    print(full)
    assert len(full) > 0, "Agent should return a response"
    assert tool_calls > 0, "Agent should use MCP tools"
    print(f"[PASS] list-databases — {tool_calls} tool calls, {len(full)} chars")
    return True


async def main():
    tests = [test_minimal, test_list_databases]
    passed = 0
    failed = 0

    for test_fn in tests:
        name = test_fn.__name__
        print(f"\n=== {name} ===")
        try:
            start = time.time()
            result = await test_fn()
            elapsed = time.time() - start
            if result:
                passed += 1
                print(f"[OK] {name} ({elapsed:.1f}s)")
        except Exception as e:
            failed += 1
            print(f"[FAIL] {name}: {e}")
            import traceback
            traceback.print_exc()

    print(f"\n{'='*40}")
    print(f"Results: {passed} passed, {failed} failed out of {len(tests)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
