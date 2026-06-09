"""Complyr — FastAPI server with ADK agent runner.

Endpoints:
  GET  /             - Chat UI (HTML)
  POST /chat         - Send message to agent, returns response HTML
  GET  /reports/     - List generated reports
  GET  /reports/{fn} - Download a PDF report
  GET  /health       - Health check
"""

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from google.adk import Runner
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.genai.types import Content, Part

from complyr.agent import root_agent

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


# --- HTML templates ---

HTML_CHAT = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Complyr — Data Compliance Agent</title>
  <script src="https://unpkg.com/htmx.org@2"></script>
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background: #0f0f1a;
      color: #e0e0e0;
      height: 100vh;
      display: flex;
      flex-direction: column;
    }
    header {
      background: #1a1a2e;
      padding: 14px 24px;
      border-bottom: 1px solid #2a2a3e;
      display: flex;
      align-items: center;
      gap: 12px;
    }
    header h1 { font-size: 20px; font-weight: 600; color: #fff; }
    header span { color: #7c7c9a; font-size: 13px; }
    #chat {
      flex: 1;
      overflow-y: auto;
      padding: 16px 24px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .msg { max-width: 85%; padding: 10px 14px; border-radius: 8px; line-height: 1.5; font-size: 14px; white-space: pre-wrap; }
    .msg.user { background: #2a2a5e; align-self: flex-end; }
    .msg.agent { background: #1e1e32; align-self: flex-start; border: 1px solid #2a2a4e; }
    .msg-sep { height: 8px; }
    #form {
      padding: 12px 24px;
      border-top: 1px solid #2a2a3e;
      display: flex;
      gap: 8px;
      background: #0f0f1a;
    }
    #form input {
      flex: 1;
      padding: 10px 14px;
      border-radius: 6px;
      border: 1px solid #2a2a3e;
      background: #1a1a2e;
      color: #e0e0e0;
      font-size: 14px;
      outline: none;
    }
    #form input:focus { border-color: #4a4a7e; }
    #form button {
      padding: 10px 20px;
      border-radius: 6px;
      border: none;
      background: #4a4a8a;
      color: #fff;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
    }
    #form button:hover { background: #5a5a9a; }
    .htmx-indicator { display: none; }
    .htmx-request .htmx-indicator { display: inline; }
    .htmx-request.htmx-indicator { display: inline; }
    pre { background: #0a0a14; padding: 8px 10px; border-radius: 4px; overflow-x: auto; font-size: 12px; margin-top: 6px; }
    table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 13px; }
    th, td { border: 1px solid #2a2a3e; padding: 6px 10px; text-align: left; }
    th { background: #1a1a2e; color: #9a9abc; font-weight: 500; }
    .critical { color: #ff4444; font-weight: 600; }
    .high { color: #ff8800; font-weight: 600; }
    .medium { color: #4488ff; }
    a { color: #6688cc; }
  </style>
</head>
<body>
  <header>
    <h1>Complyr</h1>
    <span>Data Compliance Agent</span>
  </header>
  <div id="chat">
    <div class="msg agent">Hello, I'm Complyr. I help you find and fix compliance issues in your MongoDB databases. Try saying &quot;scan&quot; to get started.</div>
  </div>
  <form id="form" hx-post="/chat" hx-target="#chat" hx-swap="beforeend" hx-indicator="#loading">
    <input type="text" name="message" placeholder="Type a message..." autofocus>
    <button type="submit">Send</button>
    <span id="loading" class="htmx-indicator" style="color:#7c7c9a;font-style:italic">Processing...</span>
  </form>
</body>
</html>"""


MSG_TMPL = """<div id="msg-end" class="msg-sep"></div>
<div class="msg user">{user_msg}</div>
<div class="msg agent">{agent_html}</div>"""


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTML_CHAT


@app.post("/chat")
async def chat(request: Request):
    form = await request.form()
    message = form.get("message", "").strip()
    if not message:
        return HTMLResponse("")

    # Escape for HTML display
    import html
    escaped_msg = html.escape(message)

    # Process through runner
    response_text = ""
    try:
        async for event in runner.run_async(
            user_id="user1",
            session_id="default",
            new_message=Content(role="user", parts=[Part(text=message)]),
        ):
            if event.content and event.author in ("agent", "model"):
                for part in event.content.parts:
                    if part.text:
                        response_text += part.text
            if event.turn_complete:
                break
    except Exception as e:
        response_text = f"Error: {e}"

    # Format response: render inline code blocks, preserve newlines, link report URLs
    agent_html = _format_response(response_text)

    return HTMLResponse(
        MSG_TMPL.format(user_msg=escaped_msg, agent_html=agent_html)
    )


def _format_response(text: str) -> str:
    """Convert agent response text to safe HTML for the chat UI.

    - Escapes HTML entities
    - Converts markdown code fences to <pre> blocks
    - Links report filenames to download URLs
    """
    import html
    import re

    escaped = html.escape(text)

    # Convert ```code``` blocks to <pre>
    parts = re.split(r"```(\w*)\n?", escaped)
    result = ""
    for i, part in enumerate(parts):
        if i % 2 == 0:
            # Regular text: convert inline code
            part = re.sub(r"`([^`]+)`", r"<code>\1</code>", part)
            part = part.replace("\n", "<br>")
            result += part
        else:
            # Code block
            result += f"<pre><code>{part}</code></pre>"

    return result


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
    uvicorn.run("complyr.server:app", host="0.0.0.0", port=port, reload=False)
