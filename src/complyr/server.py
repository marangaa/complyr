"""Complyr — FastAPI server with SSE streaming, live logging, and chat UI.

Endpoints:
  GET  /             - Chat UI (HTML)
  GET  /chat/stream  - SSE streaming chat
  GET  /reports/     - List generated reports
  GET  /reports/{fn} - Download a PDF report
  GET  /health       - Health check
  GET  /status       - System status (MCP, DB, agent)
"""

import asyncio
import html
import json
import logging
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from google.adk import Runner
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.genai.types import Content, Part

from complyr.agent import root_agent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("complyr")

# --- Services ---

session_service = InMemorySessionService()
runner = Runner(
    app_name="complyr",
    agent=root_agent,
    session_service=session_service,
    auto_create_session=True,
)

# --- FastAPI app ---

app = FastAPI(title="Complyr")
complyr_home = Path(os.environ.get("COMPLYR_HOME", os.getcwd()))
reports_dir = complyr_home / "reports"
reports_dir.mkdir(exist_ok=True)

# --- Startup check ---

@app.on_event("startup")
async def startup():
    log.info("Starting Complyr...")

    # Check MongoDB
    try:
        from pymongo import MongoClient
        uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
        c = MongoClient(uri, serverSelectionTimeoutMS=5000)
        c.admin.command("ping")
        c.close()
        log.info("MongoDB connected: %s", uri)
    except Exception as e:
        log.warning("MongoDB not reachable: %s", e)

    # Ping the agent with a no-op to warm up MCP
    log.info("Warming up agent...")
    try:
        async for event in runner.run_async(
            user_id="_warmup",
            session_id="_warmup",
            new_message=Content(role="user", parts=[Part(text="ping")]),
        ):
            if event.turn_complete:
                break
        log.info("Agent ready")
    except Exception as e:
        log.warning("Agent warmup: %s", e)

    log.info("Complyr ready on http://localhost:8080")


# --- HTML template ---

HTML_CHAT = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Complyr — Data Compliance Agent</title>
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background: #0a0a14;
      color: #d0d0d8;
      height: 100vh;
      display: flex;
      flex-direction: column;
    }
    header {
      background: #12121e;
      padding: 12px 20px;
      border-bottom: 1px solid #1e1e30;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    header .left { display: flex; align-items: center; gap: 10px; }
    header h1 { font-size: 18px; font-weight: 600; color: #e0e0f0; letter-spacing: 0.3px; }
    header .subtitle { color: #6a6a8a; font-size: 12px; }
    #status-badge {
      font-size: 11px; padding: 3px 10px; border-radius: 10px;
      background: #1a2a1a; color: #5ac85a; border: 1px solid #2a4a2a;
    }
    #status-badge.connecting { background: #2a2a1a; color: #c8c85a; border-color: #4a4a2a; }
    #status-badge.error { background: #2a1a1a; color: #c85a5a; border-color: #4a2a2a; }
    #chat {
      flex: 1; overflow-y: auto; padding: 16px 20px;
      display: flex; flex-direction: column; gap: 8px;
    }
    .msg { max-width: 88%; padding: 10px 14px; border-radius: 8px; line-height: 1.55; font-size: 14px; }
    .msg.user {
      background: #1e1e3a; align-self: flex-end;
      border: 1px solid #2e2e5a;
    }
    .msg.agent {
      background: #14142a; align-self: flex-start;
      border: 1px solid #22224a;
    }
    .msg.agent.streaming { border-color: #3a3a6a; }
    .msg.system {
      background: #14141e; align-self: center; text-align: center;
      font-size: 12px; color: #6a6a8a; padding: 6px 14px; border: 1px solid #1e1e2e;
    }
    .msg.tool {
      background: #0e0e1e; align-self: flex-start;
      font-size: 12px; color: #6a8aaa; padding: 5px 10px; border: 1px solid #1a2a3a;
    }
    .msg.tool .tool-name { color: #8ab4f8; font-weight: 500; }
    .msg.tool .tool-status { color: #6a9a6a; }
    #typing {
      display: none; align-self: flex-start;
      padding: 10px 14px; font-size: 14px; color: #6a6a8a;
    }
    #typing.show { display: flex; align-items: center; gap: 4px; }
    #typing .dot {
      width: 6px; height: 6px; border-radius: 50%; background: #6a6a8a;
      animation: bounce 1.2s infinite;
    }
    #typing .dot:nth-child(2) { animation-delay: 0.2s; }
    #typing .dot:nth-child(3) { animation-delay: 0.4s; }
    @keyframes bounce { 0%,60%,100% { transform: translateY(0); } 30% { transform: translateY(-6px); } }
    #form {
      padding: 10px 20px; border-top: 1px solid #1e1e2e;
      display: flex; gap: 8px; background: #0a0a14;
    }
    #form-input {
      flex: 1; padding: 10px 14px; border-radius: 6px;
      border: 1px solid #1e1e30; background: #12121e;
      color: #d0d0d8; font-size: 14px; outline: none;
    }
    #form-input:focus { border-color: #3a3a6a; }
    #form-input:disabled { opacity: 0.5; }
    #form-btn {
      padding: 10px 20px; border-radius: 6px; border: none;
      background: #3a3a7a; color: #e0e0f0; font-size: 14px;
      font-weight: 500; cursor: pointer;
    }
    #form-btn:hover { background: #4a4a8a; }
    #form-btn:disabled { opacity: 0.5; cursor: default; }
    pre {
      background: #0a0a18; padding: 8px 10px; border-radius: 4px;
      overflow-x: auto; font-size: 12px; margin: 6px 0;
      border: 1px solid #1a1a2e;
    }
    code { background: #0a0a18; padding: 1px 4px; border-radius: 3px; font-size: 13px; }
    table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 13px; }
    th, td { border: 1px solid #1e1e30; padding: 6px 10px; text-align: left; }
    th { background: #12121e; color: #8a8aaa; font-weight: 500; }
    .severity-critical { color: #ff4444; font-weight: 600; }
    .severity-high { color: #ff8800; font-weight: 600; }
    .severity-medium { color: #4488ff; }
    a { color: #6688cc; }
    .msg-sep { height: 4px; }
  </style>
</head>
<body>
  <header>
    <div class="left">
      <h1>Complyr</h1>
      <span class="subtitle">Data Compliance Agent</span>
    </div>
    <span id="status-badge">initializing...</span>
  </header>
  <div id="chat"></div>
  <div id="typing"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>
  <form id="form">
    <input id="form-input" type="text" placeholder="Type a message..." autofocus disabled>
    <button id="form-btn" type="submit" disabled>Send</button>
  </form>
  <script>
    const chat = document.getElementById('chat');
    const input = document.getElementById('form-input');
    const btn = document.getElementById('form-btn');
    const typing = document.getElementById('typing');
    const badge = document.getElementById('status-badge');
    let streaming = false;

    function addMsg(cls, content) {
      const div = document.createElement('div');
      div.className = 'msg ' + cls;
      div.innerHTML = content;
      chat.appendChild(div);
      chat.scrollTop = chat.scrollHeight;
      return div;
    }

    function updateBadge(status, text) {
      badge.textContent = text;
      badge.className = status;
    }

    function scrollBottom() { chat.scrollTop = chat.scrollHeight; }

    document.getElementById('form').addEventListener('submit', async function(e) {
      e.preventDefault();
      const msg = input.value.trim();
      if (!msg || streaming) return;

      input.value = '';
      addMsg('user', htmlEscape(msg));
      streaming = true;
      input.disabled = true;
      btn.disabled = true;
      typing.classList.add('show');

      const url = '/chat/stream?message=' + encodeURIComponent(msg);
      const es = new EventSource(url);
      let agentDiv = null;

      es.addEventListener('chunk', function(e) {
        const data = JSON.parse(e.data);
        typing.classList.remove('show');
        if (!agentDiv) {
          agentDiv = addMsg('agent streaming', '');
          scrollBottom();
        }
        const escaped = htmlEscape(data.text).replace(/\n/g, '<br>');
        agentDiv.innerHTML += escaped;
        scrollBottom();
      });

      es.addEventListener('tool', function(e) {
        const data = JSON.parse(e.data);
        typing.classList.remove('show');
        addMsg('tool', '<span class="tool-name">' + data.tool + '</span> <span class="tool-status">' + (data.status || '') + '</span>');
        scrollBottom();
      });

      es.addEventListener('error-msg', function(e) {
        const data = JSON.parse(e.data);
        typing.classList.remove('show');
        addMsg('agent', '<span style="color:#ff5555">Error: ' + htmlEscape(data.text) + '</span>');
        scrollBottom();
      });

      es.addEventListener('done', function() {
        es.close();
        streaming = false;
        input.disabled = false;
        btn.disabled = false;
        typing.classList.remove('show');
        if (agentDiv) agentDiv.classList.remove('streaming');
        input.focus();
      });

      es.onerror = function() {
        es.close();
        streaming = false;
        input.disabled = false;
        btn.disabled = false;
        typing.classList.remove('show');
      };
    });

    function htmlEscape(s) {
      const d = document.createElement('div');
      d.textContent = s;
      return d.innerHTML;
    }

    async function init() {
      try {
        const r = await fetch('/status');
        const data = await r.json();
        if (data.status === 'ready') {
          updateBadge('', 'ready');
          input.disabled = false;
          btn.disabled = false;
          addMsg('system', 'System ready. Try saying &quot;list collections in complyr_test&quot;');
          input.focus();
        } else {
          updateBadge('connecting', 'connecting...');
          addMsg('system', 'Connecting to services...');
          setTimeout(init, 2000);
        }
      } catch(e) {
        updateBadge('connecting', 'connecting...');
        setTimeout(init, 2000);
      }
    }
    init();
  </script>
</body>
</html>"""


# --- Endpoints ---

@app.get("/", response_class=HTMLResponse)
async def index():
    return HTML_CHAT


@app.get("/status")
async def status():
    """Check system readiness."""
    mongo_status = "unknown"
    mcp_status = "unknown"

    try:
        from pymongo import MongoClient
        uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
        c = MongoClient(uri, serverSelectionTimeoutMS=3000)
        c.admin.command("ping")
        c.close()
        mongo_status = "ok"
    except Exception:
        mongo_status = "error"

    overall = "ready" if mongo_status == "ok" else "starting"
    return JSONResponse({
        "status": overall,
        "mongo": mongo_status,
    })


@app.get("/chat/stream")
async def chat_stream(message: str = Query(...)):
    """SSE streaming endpoint for chat."""

    async def event_stream():
        # Log the incoming message
        log.info(">>> %s", message)

        # Yield a status event so the UI knows we're processing
        yield f"event: tool\ndata: {json.dumps({'tool': 'agent', 'status': 'thinking...'})}\n\n"

        response_parts = []

        try:
            async for event in runner.run_async(
                user_id="user1",
                session_id="default",
                new_message=Content(role="user", parts=[Part(text=message)]),
            ):
                if event.content:
                    for part in event.content.parts:
                        # Text content from the model
                        if part.text:
                            response_parts.append(part.text)
                            yield f"event: chunk\ndata: {json.dumps({'text': part.text})}\n\n"

                        # Function call (tool invocation)
                        if part.function_call:
                            fc = part.function_call
                            tool_name = fc.name
                            log.info("TOOL CALL: %s  args=%s", tool_name, json.dumps(fc.args, default=str)[:200])
                            yield f"event: tool\ndata: {json.dumps({'tool': tool_name, 'status': 'calling...'})}\n\n"

                        # Function response (tool result)
                        if part.function_response:
                            fr = part.function_response
                            resp_summary = str(fr.response)[:150] if fr.response else ""
                            log.info("TOOL RESULT: %s  result=%s", fr.name, resp_summary)
                            yield f"event: tool\ndata: {json.dumps({'tool': fr.name, 'status': 'done'})}\n\n"

                if event.turn_complete:
                    break

            full = "".join(response_parts)
            log.info("<<< %s...", full[:150])
            yield f"event: done\ndata: {{}}\n\n"

        except Exception as e:
            log.error("Chat error: %s", e)
            yield f"event: error-msg\ndata: {json.dumps({'text': str(e)})}\n\n"
            yield f"event: done\ndata: {{}}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# --- Reports ---

@app.get("/reports")
async def list_reports():
    files = []
    for f in sorted(reports_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if f.suffix == ".pdf":
            files.append({
                "name": f.name,
                "size": f.stat().st_size,
                "modified": f.stat().st_mtime,
            })
    return JSONResponse({"reports": files})


@app.get("/reports/{filename}")
async def get_report(filename: str):
    filepath = reports_dir / filename
    if not filepath.exists() or not filepath.is_file():
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(str(filepath), media_type="application/pdf")


# --- Health ---

@app.get("/health")
async def health():
    return {"status": "healthy", "agent": "complyr_root"}


# --- Main ---

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("complyr.server:app", host="0.0.0.0", port=port, reload=False, log_level="info")
