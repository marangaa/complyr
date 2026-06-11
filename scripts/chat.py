"""Terminal chat client for Complyr.

Runs the agent directly via ADK Runner (no web server).
Color-coded streaming output with tool call visibility.

Usage:
    python scripts/chat.py                              # interactive REPL
    python scripts/chat.py "list collections in complyr_test"   # one-shot
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

# Load .env
_dotenv = Path(__file__).parent.parent / ".env"
if _dotenv.exists():
    for line in _dotenv.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))

from google.adk import Runner
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.genai import types

# ANSI colors (ASCII-safe, no unicode)
C = {"cyan": "\033[96m", "green": "\033[92m", "yellow": "\033[93m",
     "red": "\033[91m", "blue": "\033[94m", "bold": "\033[1m",
     "dim": "\033[2m", "reset": "\033[0m"}

TOOL_ICON = "[T]"
RESULT_ICON = "[R]"
USER_ICON = ">>>"
SEP = "-" * 40


async def chat_once(runner, session_id, message):
    """Send a message, stream tool calls + final response."""
    print(f"\n{C['dim']}{SEP}{C['reset']}")
    print(f"{C['bold']}{message}{C['reset']}")
    print(f"{C['dim']}{SEP}{C['reset']}\n")

    content = types.Content(role="user", parts=[types.Part(text=message)])

    async for event in runner.run_async(
        user_id="user", session_id=session_id, new_message=content
    ):
        if not event.content or not event.content.parts:
            if event.is_final_response():
                break
            continue

        for part in event.content.parts:
            # Streaming text chunks
            if part.text and getattr(event, "partial", False):
                print(part.text, end="", flush=True)

            # Function call
            if part.function_call:
                fc = part.function_call
                args = json.dumps(fc.args, default=str)[:200]
                print(f"\n{C['yellow']}{TOOL_ICON} {fc.name}({args}){C['reset']}", flush=True)

            # Function response
            if part.function_response:
                fr = part.function_response
                summary = str(fr.response)[:150] if fr.response else ""
                print(f"{C['dim']}{RESULT_ICON} {summary}{C['reset']}", flush=True)

        # Final response
        if event.is_final_response():
            if event.content and event.content.parts:
                text = event.content.parts[0].text
                if text:
                    print(f"\n{C['cyan']}{text}{C['reset']}")
            break

    print()


async def interactive(runner):
    """REPL loop."""
    print(f"{C['bold']}Complyr Terminal{C['reset']}  (Ctrl+C to exit)")
    print(f"{C['dim']}Type 'exit' or 'quit' to quit{C['reset']}\n")

    session_id = f"sess_{int(time.time())}"

    while True:
        try:
            msg = input(f"{C['cyan']}{USER_ICON}{C['reset']} ").strip()
            if not msg:
                continue
            if msg.lower() in ("exit", "quit"):
                break
            await chat_once(runner, session_id, msg)
        except KeyboardInterrupt:
            print()
            break
        except EOFError:
            break


async def main():
    from complyr.agent import root_agent

    session_service = InMemorySessionService()
    runner = Runner(
        app_name="complyr",
        agent=root_agent,
        session_service=session_service,
        auto_create_session=True,
    )

    # Warmup
    print(f"{C['dim']}Warming up agent...{C['reset']}", end="", flush=True)
    try:
        async for event in runner.run_async(
            user_id="_warmup", session_id="_warmup",
            new_message=types.Content(role="user", parts=[types.Part(text="ping")]),
        ):
            if event.is_final_response():
                break
    except Exception:
        pass
    print(f" {C['green']}ready{C['reset']}")

    if len(sys.argv) > 1:
        msg = " ".join(sys.argv[1:])
        await chat_once(runner, f"sess_{int(time.time())}", msg)
    else:
        await interactive(runner)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print()
        sys.exit(0)
