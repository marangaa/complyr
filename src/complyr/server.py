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
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #0a0a0a;
      --surface: #141414;
      --surface2: #1a1a1a;
      --border: #262626;
      --border-hover: #333;
      --text: #fafafa;
      --text2: #a3a3a3;
      --text3: #737373;
      --accent: #3b82f6;
      --accent-dim: #1e3a5f;
      --critical: #ef4444;
      --high: #f59e0b;
      --medium: #3b82f6;
      --low: #737373;
      --green: #22c55e;
      --radius: 8px;
      --font: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
      font-family: var(--font);
      background: var(--bg);
      color: var(--text);
      height: 100vh;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      font-size: 14px;
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }

    /* Top bar */
    #topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 20px;
      height: 48px;
      border-bottom: 1px solid var(--border);
      background: var(--surface);
      flex-shrink: 0;
      -webkit-app-region: drag;
    }
    #topbar .brand {
      display: flex;
      align-items: center;
      gap: 8px;
      font-weight: 600;
      font-size: 14px;
      letter-spacing: -0.3px;
    }
    #topbar .brand .dot {
      width: 6px; height: 6px;
      border-radius: 50%;
      background: var(--green);
      transition: background 0.3s ease;
    }
    #topbar .brand .dot.off { background: var(--border); }
    #topbar .brand .dot.warn { background: var(--high); }
    #topbar .actions {
      display: flex;
      align-items: center;
      gap: 8px;
      -webkit-app-region: no-drag;
    }
    .btn-reset {
      padding: 5px 10px;
      border: 1px solid var(--border);
      border-radius: 5px;
      background: transparent;
      color: var(--text3);
      font-family: var(--font);
      font-size: 11px;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    .btn-reset:hover { color: var(--text); border-color: var(--text3); }
    .btn-reset:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
    #mode-switcher {
      display: flex;
      background: var(--surface2);
      border-radius: 6px;
      overflow: hidden;
      border: 1px solid var(--border);
    }
    #mode-switcher button {
      padding: 6px 14px;
      border: none;
      background: transparent;
      color: var(--text3);
      font-family: var(--font);
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    #mode-switcher button.active {
      background: var(--accent-dim);
      color: var(--accent);
    }
    #mode-switcher button:hover:not(.active) { color: var(--text2); }
    #mode-switcher button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }

    /* Main layout */
    #main {
      display: flex;
      flex: 1;
      overflow: hidden;
    }

    /* Left: chat */
    #chat-panel {
      flex: 6;
      display: flex;
      flex-direction: column;
      min-width: 0;
      border-right: 1px solid var(--border);
    }
    #chat-msgs {
      flex: 1;
      overflow-y: auto;
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      scroll-behavior: smooth;
    }
    .msg {
      max-width: 90%;
      animation: msgIn 0.2s ease-out;
    }
    @keyframes msgIn {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .msg.user {
      align-self: flex-end;
      background: var(--surface2);
      border: 1px solid var(--border);
      border-radius: 12px 12px 0 12px;
      padding: 10px 14px;
      font-size: 14px;
    }
    .msg.agent {
      align-self: flex-start;
      padding: 4px 0;
      font-size: 14px;
    }
    .msg.agent p { margin: 6px 0; }
    .msg.agent strong { color: var(--text); font-weight: 600; }
    .msg.tool {
      align-self: flex-start;
      background: var(--surface2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 6px 12px;
      font-size: 12px;
      color: var(--text2);
      font-family: monospace;
    }
    .msg.system {
      align-self: center;
      font-size: 12px;
      color: var(--text3);
      padding: 4px 0;
    }
    pre {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 10px 14px;
      overflow-x: auto;
      font-size: 13px;
      margin: 8px 0;
    }
    code {
      background: var(--surface2);
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 13px;
      color: var(--text2);
    }
    pre code { background: none; padding: 0; color: var(--text); }
    .severity-critical { color: var(--critical); font-weight: 600; }
    .severity-high { color: var(--high); font-weight: 600; }
    .severity-medium { color: var(--medium); font-weight: 500; }
    .severity-low { color: var(--low); }

    #chat-input-area {
      padding: 12px 20px;
      border-top: 1px solid var(--border);
      background: var(--surface);
      display: flex;
      gap: 8px;
    }
    #chat-input-area input {
      flex: 1;
      padding: 10px 14px;
      border-radius: var(--radius);
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      font-family: var(--font);
      font-size: 14px;
      outline: none;
      transition: border-color 0.15s;
    }
    #chat-input-area input:focus { border-color: var(--accent); }
    #chat-input-area input:focus-visible { outline: none; border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent-dim); }
    #chat-input-area input:disabled { opacity: 0.4; }
    #chat-input-area button {
      padding: 10px 18px;
      border-radius: var(--radius);
      border: 1px solid var(--accent);
      background: var(--accent);
      color: white;
      font-family: var(--font);
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    #chat-input-area button:disabled { opacity: 0.3; cursor: default; }
    #chat-input-area button:hover:not(:disabled) { opacity: 0.85; }
    #chat-input-area button:active:not(:disabled) { transform: scale(0.98); }
    #chat-input-area button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
    #typing {
      display: none;
      padding: 2px 24px 12px;
      color: var(--text3);
      font-size: 12px;
    }
    #typing.show { display: block; }

    /* Right: sidebar */
    #sidebar {
      flex: 4;
      min-width: 280px;
      max-width: 420px;
      overflow-y: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      background: var(--surface);
    }
    .card {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      overflow: hidden;
    }
    .card-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 10px 14px;
      cursor: pointer;
      border-bottom: 1px solid transparent;
      transition: border-color 0.15s;
      user-select: none;
    }
    .card-header:hover { background: var(--surface2); }
    .card.open .card-header { border-bottom-color: var(--border); }
    .card-title {
      font-size: 13px;
      font-weight: 600;
      letter-spacing: -0.2px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .card-title .count {
      font-size: 11px;
      background: var(--surface2);
      padding: 1px 6px;
      border-radius: 10px;
      font-weight: 500;
      color: var(--text2);
    }
    .card-chevron {
      color: var(--text3);
      font-size: 10px;
      transition: transform 0.15s;
    }
    .card.open .card-chevron { transform: rotate(180deg); }
    .card-body {
      display: none;
      padding: 10px 14px;
      font-size: 12px;
    }
    .card.open .card-body { display: block; }
    .trace-row {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 5px 0;
      border-bottom: 1px solid var(--border);
      font-size: 12px;
    }
    .trace-row:last-child { border-bottom: none; }
    .trace-icon { flex-shrink: 0; width: 16px; text-align: center; }
    .trace-name { flex: 1; color: var(--text2); font-family: monospace; font-size: 11px; }
    .trace-status { color: var(--green); font-size: 11px; }
    .trace-status.error { color: var(--critical); }
    .risk-row {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 5px 0;
      border-bottom: 1px solid var(--border);
    }
    .risk-row:last-child { border-bottom: none; }
    .risk-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
    .risk-dot.critical { background: var(--critical); }
    .risk-dot.high { background: var(--high); }
    .risk-dot.medium { background: var(--medium); }
    .risk-dot.low { background: var(--low); }
    .risk-field { flex: 1; color: var(--text2); font-family: monospace; font-size: 11px; }
    .risk-count { color: var(--text3); font-size: 11px; }
    .report-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 6px 0;
      border-bottom: 1px solid var(--border);
    }
    .report-row:last-child { border-bottom: none; }
    .report-name { color: var(--text2); font-size: 12px; }
    .report-link { color: var(--accent); text-decoration: none; font-size: 12px; font-weight: 500; }
    .report-link:hover { text-decoration: underline; }
    .empty-state { color: var(--text3); font-style: italic; padding: 4px 0; }

    /* Modal */
    #connect-modal {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(0,0,0,0.7);
      z-index: 100;
      align-items: center;
      justify-content: center;
    }
    #connect-modal.show { display: flex; }
    .modal-box {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 28px;
      width: 480px;
      max-width: 90vw;
    }
    .modal-box h2 { font-size: 18px; font-weight: 600; margin-bottom: 6px; }
    .modal-box p { color: var(--text3); font-size: 13px; margin-bottom: 20px; }
    .modal-box input {
      width: 100%;
      padding: 10px 14px;
      border-radius: var(--radius);
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      font-family: monospace;
      font-size: 13px;
      outline: none;
      margin-bottom: 16px;
    }
    .modal-box input:focus { border-color: var(--accent); }
    .modal-actions { display: flex; gap: 8px; justify-content: flex-end; }
    .modal-actions button {
      padding: 8px 16px;
      border-radius: 6px;
      font-family: var(--font);
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
    }
    .btn-primary {
      background: var(--accent);
      color: white;
      border: 1px solid var(--accent);
    }
    .btn-secondary {
      background: transparent;
      color: var(--text2);
      border: 1px solid var(--border);
    }

    @media (max-width: 768px) {
      #main { flex-direction: column; }
      #sidebar { max-width: none; flex: none; max-height: 280px; }
      #chat-panel { border-right: none; }
    }
  </style>
</head>
<body>
  <div id="topbar">
    <div class="brand">
      <span class="dot" id="status-dot"></span>
      <span>Complyr</span>
    </div>
    <div class="actions">
      <button class="btn-reset" onclick="resetDemo()" title="Reseed demo databases">Reset</button>
      <div id="mode-switcher">
        <button class="active" data-mode="demo" onclick="switchMode('demo')">Demo</button>
        <button data-mode="connect" onclick="switchMode('connect')">Connect your DB</button>
      </div>
    </div>
  </div>

  <div id="main">
    <!-- Left: Chat -->
    <div id="chat-panel">
      <div id="chat-msgs"></div>
      <div id="typing">Complyr is thinking<span class="dots"></span></div>
      <div id="chat-input-area">
        <input id="msg-input" type="text" placeholder="Type a message..." autofocus disabled>
        <button id="send-btn" disabled>Send</button>
      </div>
    </div>

    <!-- Right: Sidebar -->
    <div id="sidebar">
      <div class="card open" id="card-trace">
        <div class="card-header" onclick="toggleCard('card-trace')">
          <span class="card-title">Activity <span class="count" id="trace-count">0</span></span>
          <span class="card-chevron">&#9660;</span>
        </div>
        <div class="card-body" id="trace-body">
          <div class="empty-state">Waiting for activity...</div>
        </div>
      </div>

      <div class="card open" id="card-risk">
        <div class="card-header" onclick="toggleCard('card-risk')">
          <span class="card-title">Findings <span class="count" id="risk-count">0</span></span>
          <span class="card-chevron">&#9660;</span>
        </div>
        <div class="card-body" id="risk-body">
          <div class="empty-state">No findings yet</div>
        </div>
      </div>

      <div class="card" id="card-reports">
        <div class="card-header" onclick="toggleCard('card-reports')">
          <span class="card-title">Reports <span class="count" id="report-count">0</span></span>
          <span class="card-chevron">&#9660;</span>
        </div>
        <div class="card-body" id="report-body">
          <div class="empty-state">No reports yet</div>
        </div>
      </div>
    </div>
  </div>

  <!-- Connect Modal -->
  <div id="connect-modal">
    <div class="modal-box">
      <h2>Connect your MongoDB</h2>
      <p>Enter your MongoDB connection string. We'll connect and scan your database for compliance issues.</p>
      <input id="connect-uri" type="text" placeholder="mongodb+srv://user:pass@cluster.mongodb.net">
      <div class="modal-actions">
        <button class="btn-secondary" onclick="closeConnectModal()">Cancel</button>
        <button class="btn-primary" onclick="doConnect()">Connect</button>
      </div>
    </div>
  </div>

  <script>
    const chatMsgs = document.getElementById('chat-msgs');
    const msgInput = document.getElementById('msg-input');
    const sendBtn = document.getElementById('send-btn');
    const typing = document.getElementById('typing');
    const statusDot = document.getElementById('status-dot');
    const traceBody = document.getElementById('trace-body');
    const traceCount = document.getElementById('trace-count');
    const riskBody = document.getElementById('risk-body');
    const riskCountEl = document.getElementById('risk-count');
    const reportBody = document.getElementById('report-body');
    const reportCountEl = document.getElementById('report-count');
    const connectModal = document.getElementById('connect-modal');

    let streaming = false;
    let traceIdx = 0;
    let allRisk = [];

    function el(tag, cls, html) {
      const e = document.createElement(tag);
      if (cls) e.className = cls;
      if (html) e.innerHTML = html;
      return e;
    }

    function scrollChat() { chatMsgs.scrollTop = chatMsgs.scrollHeight; }

    function addTrace(name, status, error) {
      const row = el('div', 'trace-row');
      row.innerHTML = '<span class="trace-icon">' + (error ? '&#10060;' : '&#10003;') + '</span>' +
        '<span class="trace-name">' + name + '</span>' +
        '<span class="trace-status' + (error ? ' error' : '') + '">' + status + '</span>';
      const empty = traceBody.querySelector('.empty-state');
      if (empty) empty.remove();
      traceBody.appendChild(row);
      traceIdx++;
      traceCount.textContent = traceIdx;
    }

    function updateRisks(text) {
      const found = [];
      // Strip emoji but keep the severity name: "🔴 CRITICAL (2)" -> "CRITICAL (2)"
      const clean = text.replace(/[\u{1F300}-\u{1FAFF}]/gu, '').replace(/[\u{2600}-\u{27BF}]/gu, '');
      // Match severity headers: "CRITICAL (2)" or "HIGH (6)"
      const blocks = clean.split(/\n(?=\s*(?:CRITICAL|HIGH|MEDIUM|LOW)\s*\()/);
      for (const block of blocks) {
        const hdr = block.match(/^\s*(CRITICAL|HIGH|MEDIUM|LOW)\s*\((\d+)\)/);
        if (!hdr) continue;
        const sev = hdr[1].toLowerCase(), cnt = hdr[2];
        // Grab field names from bullet lines containing `field_name` or Field: patterns
        const fieldRe = /[`'\"](\w+)[`'\"]\s+(?:in\s+)?`?(\w+\.\w+)/gi;
        const fields = [...block.matchAll(fieldRe)];
        for (const f of fields) {
          found.push({ severity: sev, count: cnt, field: f[1] + ' in ' + f[2] });
        }
        // If no specific fields, take the first bullet line as summary
        if (fields.length === 0) {
          const line = block.split('\n').filter(l => l.trim())[1] || '';
          const name = line.replace(/^\s*[*\-•]\s*(?:Field|Fields):?\s*/i, '').replace(/[`*]/g, '').trim().slice(0, 60);
          if (name) found.push({ severity: sev, count: cnt, field: name });
        }
      }
      if (found.length === 0) return;
      allRisk = found;
      riskBody.innerHTML = '';
      for (const r of found) {
        const row = el('div', 'risk-row');
        row.innerHTML = '<span class="risk-dot ' + r.severity + '"></span>' +
          '<span class="risk-field">' + r.field + '</span>' +
          '<span class="risk-count">' + r.count + '</span>';
        riskBody.appendChild(row);
      }
      riskCountEl.textContent = found.length;
    }

    function loadReports() {
      fetch('/reports').then(r => r.json()).then(data => {
        const reports = data.reports || [];
        reportBody.innerHTML = '';
        reportCountEl.textContent = reports.length;
        if (reports.length === 0) {
          reportBody.innerHTML = '<div class="empty-state">No reports yet</div>';
          return;
        }
        for (const rep of reports.slice(0, 10)) {
          const row = el('div', 'report-row');
          row.innerHTML = '<span class="report-name">' + rep.name + '</span>' +
            '<a class="report-link" href="/reports/' + rep.name + '" download>Download</a>';
          reportBody.appendChild(row);
        }
      });
    }

    function toggleCard(id) {
      document.getElementById(id).classList.toggle('open');
    }

    function switchMode(mode) {
      document.querySelectorAll('#mode-switcher button').forEach(b => {
        b.classList.toggle('active', b.dataset.mode === mode);
      });
      if (mode === 'connect') {
        connectModal.classList.add('show');
        document.getElementById('connect-uri').focus();
      }
    }

    function closeConnectModal() {
      connectModal.classList.remove('show');
      document.querySelector('#mode-switcher button[data-mode="demo"]').classList.add('active');
      document.querySelector('#mode-switcher button[data-mode="connect"]').classList.remove('active');
    }

    function doConnect() {
      const uri = document.getElementById('connect-uri').value.trim();
      if (!uri) return;
      closeConnectModal();
      chatMsgs.innerHTML = '';
      addMsg('system', 'Connecting to MongoDB...');
      // After deployment, this would call a /connect endpoint.
      // For now: send the URI as a chat message for the agent to process.
      streaming = true;
      msgInput.disabled = true;
      sendBtn.disabled = true;
      typing.classList.add('show');

      const url = '/chat/stream?message=' + encodeURIComponent('connect to this MongoDB: ' + uri);
      const es = new EventSource(url);
      setupEventSource(es);
    }

    function addMsg(cls, content) {
      const div = el('div', 'msg ' + cls, content);
      chatMsgs.appendChild(div);
      scrollChat();
      return div;
    }

    function sendMessage() {
      const msg = msgInput.value.trim();
      if (!msg || streaming) return;
      msgInput.value = '';
      addMsg('user', escapeHtml(msg));
      streaming = true;
      msgInput.disabled = true;
      sendBtn.disabled = true;
      typing.classList.add('show');

      const url = '/chat/stream?message=' + encodeURIComponent(msg);
      const es = new EventSource(url);
      setupEventSource(es);
    }

    function setupEventSource(es) {
      let agentDiv = null;
      let fullText = '';

      es.addEventListener('chunk', function(e) {
        const data = JSON.parse(e.data);
        typing.classList.remove('show');
        if (!agentDiv) {
          agentDiv = addMsg('agent', '');
          scrollChat();
        }
        fullText += data.text;
        agentDiv.innerHTML = formatMarkdown(fullText);
        updateRisks(fullText);
        scrollChat();
      });

      es.addEventListener('tool', function(e) {
        const data = JSON.parse(e.data);
        typing.classList.remove('show');
        if (data.status === 'calling...') {
          addTrace(data.tool, 'running');
        } else if (data.status === 'done') {
          addTrace(data.tool, 'done');
        } else {
          addMsg('tool', data.tool + ' — ' + data.status);
          scrollChat();
        }
      });

      es.addEventListener('error-msg', function(e) {
        const data = JSON.parse(e.data);
        addTrace('error', 'failed', true);
        typing.classList.remove('show');
        addMsg('agent', '<span style="color:var(--critical)">Error: ' + escapeHtml(data.text) + '</span>');
        scrollChat();
      });

      es.addEventListener('done', function() {
        es.close();
        streaming = false;
        msgInput.disabled = false;
        sendBtn.disabled = false;
        typing.classList.remove('show');
        if (agentDiv) agentDiv.classList.remove('streaming');
        msgInput.focus();
        loadReports();
      });

      es.onerror = function() {
        es.close();
        streaming = false;
        msgInput.disabled = false;
        sendBtn.disabled = false;
        typing.classList.remove('show');
      };
    }

    function escapeHtml(s) {
      const d = document.createElement('div');
      d.textContent = s;
      return d.innerHTML;
    }

    function formatMarkdown(text) {
      let html = escapeHtml(text);
      html = html.replace(/```(\w*)\n?([\s\S]*?)```/g, '<pre><code>$2</code></pre>');
      html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
      html = html.replace(/\n\n/g, '</p><p>');
      html = html.replace(/\n/g, '<br>');
      html = html.replace(/(CRITICAL)/g, '<span class="severity-critical">$1</span>');
      html = html.replace(/(HIGH)/g, '<span class="severity-high">$1</span>');
      html = html.replace(/(MEDIUM)/g, '<span class="severity-medium">$1</span>');
      return '<p>' + html + '</p>';
    }

    msgInput.addEventListener('keydown', function(e) {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
    });
    sendBtn.addEventListener('click', sendMessage);

    async function init() {
      try {
        const r = await fetch('/status');
        const data = await r.json();
        if (data.status === 'ready') {
          statusDot.classList.remove('off', 'warn');
          msgInput.disabled = false;
          sendBtn.disabled = false;
          addMsg('system', 'System ready. Try saying "list databases" or "scan complyr_healthfirst"');
          msgInput.focus();
        } else {
          statusDot.classList.add('warn');
          setTimeout(init, 2000);
        }
      } catch(e) {
        statusDot.classList.add('off');
        setTimeout(init, 2000);
      }
      loadReports();
    }

    async function resetDemo() {
      if (!confirm('Reset both demo databases? This will re-seed fresh data.')) return;
      chatMsgs.innerHTML = '';
      traceBody.innerHTML = '<div class="empty-state">Resetting...</div>';
      riskBody.innerHTML = '<div class="empty-state">No findings yet</div>';
      traceCount.textContent = '0';
      riskCountEl.textContent = '0';
      traceIdx = 0;
      allRisk = [];
      try {
        const r = await fetch('/reset', { method: 'POST' });
        if (r.ok) {
          addMsg('system', 'Demo data reset. Fresh databases seeded.');
          addTrace('reset', 'done');
        } else {
          addMsg('system', 'Reset failed. Try again.');
        }
      } catch(e) {
        addMsg('system', 'Reset failed: ' + e.message);
      }
    }
    init();

    // Animate typing dots
    setInterval(function() {
      const dots = document.querySelector('#typing .dots');
      if (!dots) return;
      const d = dots.textContent || '';
      dots.textContent = d.length >= 3 ? '' : d + '.';
    }, 400);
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


# --- Reset (for demo refresh) ---

@app.post("/reset")
async def reset_demo():
    """Drop and re-seed both demo databases in the background."""
    import threading
    uri = os.environ.get("MONGODB_URI")

    def _do_reset():
        try:
            from complyr.data.generator import generate_dataset
            generate_dataset(company="healthfirst", num_root=10, mongo_uri=uri, db_name="complyr_healthfirst", drop_existing=True)
            generate_dataset(company="paystream", num_root=10, mongo_uri=uri, db_name="complyr_paystream", drop_existing=True)
            log.info("Demo databases reset complete")
        except Exception as e:
            log.error("Reset failed: %s", e)

    threading.Thread(target=_do_reset, daemon=True).start()
    return JSONResponse({"status": "ok", "message": "Reset started — seeding in background"})


# --- Health ---

@app.get("/health")
async def health():
    return {"status": "healthy", "agent": "complyr_root"}


# --- Main ---

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("complyr.server:app", host="0.0.0.0", port=port, reload=False, log_level="info")
