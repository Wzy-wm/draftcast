"""Spec-compliant Model Context Protocol (MCP) stdio server for DraftCast.

Implements JSON-RPC 2.0 over stdio with zero third-party dependencies.
Exposes DraftCast's bidirectional iPad handwriting loop to Claude Code,
Cursor, Antigravity, Codex, and any MCP-compatible AI agent.
"""

from __future__ import annotations

import base64
import json
import math
import secrets
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, TextIO

from . import __version__
from .qr import render_png_qr, render_terminal_qr
from .server import DraftCastServer
from .storage import SessionStore, list_builtin_packs

SUPPORTED_PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")


TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "name": "start_session",
        "description": (
            "Start (or inspect) the local DraftCast LAN server for the student's iPad. "
            "Returns the pairing URL, desktop preview URL, QR page URL, terminal ASCII QR code, "
            "and current problem list."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {
                    "type": "string",
                    "description": (
                        "Optional built-in pack name (e.g. 'cs-networks', 'calculus', 'algorithms') "
                        "or path to a custom JSON problem pack."
                    ),
                },
                "port": {
                    "type": "integer",
                    "description": "TCP port to listen on (default 8765).",
                },
                "session_dir": {
                    "type": "string",
                    "description": "Optional directory path to persist session problems, handwriting PNGs, and mistakes.",
                },
                "resume": {
                    "type": "boolean",
                    "description": "Continue the last saved session on first start.",
                },
                "resume_id": {
                    "type": "string",
                    "description": "Reopen an archived session by ID.",
                },
                "reset_problems": {
                    "type": "boolean",
                    "description": "If true, clear existing problems in the session before pushing new ones.",
                },
            },
        },
    },
    {
        "name": "list_problems",
        "description": "List all problems in the active DraftCast session along with mastery status and built-in packs.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "push_problem",
        "description": (
            "Cast a new or updated problem, fullscreen lecture card, or interactive concept quiz directly onto the student's iPad screen in real time. "
            "Supports Markdown (headings, tables, lists, code), LaTeX ($...$ / $$...$$), optional collapsible hints, and inline SVG diagrams. "
            "Set kind='lecture' for fullscreen reading + direct Apple Pencil annotation, kind='quiz' with questions[] for interactive choice/judge/handwritten-blank quizzes, or kind='problem' (default) for split-screen solving."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["id", "title", "body"],
            "properties": {
                "id": {
                    "type": "string",
                    "description": "Unique card identifier (e.g. 'P1', 'L1-1', 'Q1-1', 'K3-1').",
                },
                "kind": {
                    "type": "string",
                    "enum": ["problem", "lecture", "quiz"],
                    "description": "Card layout mode: 'problem' (default, split-screen), 'lecture' (fullscreen direct annotation), or 'quiz' (interactive choice/judge/handwritten-blank check).",
                },
                "title": {"type": "string", "description": "Short problem, lecture, or quiz title."},
                "body": {
                    "type": "string",
                    "description": "Card intro or statement in Markdown + LaTeX ($...$, $$...$$).",
                },
                "questions": {
                    "type": "array",
                    "description": "Structured items for kind='quiz': each item has id, type ('choice'|'judge'|'blank'), prompt, optional options[]/multi for choice, blanks[]/canvas_height for handwritten blank.",
                    "items": {"type": "object"},
                },
                "level": {
                    "type": "string",
                    "description": "Optional stage/difficulty badge (e.g. 'Level 1 · Warmup').",
                },
                "subtitle": {
                    "type": "string",
                    "description": "Optional one-line focus note below title.",
                },
                "hint": {
                    "type": "string",
                    "description": "Optional collapsible hint / cheat-sheet in Markdown + LaTeX.",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Topic tags for mistake notebook tracking.",
                },
                "points": {"type": "integer", "description": "Optional point value."},
                "diagram_svg": {
                    "type": "string",
                    "description": "Optional inline SVG markup for topologies, circuits, or figures.",
                },
                "select_now": {
                    "type": "boolean",
                    "description": "Immediately switch the iPad to this problem (default true).",
                },
            },
        },
    },
    {
        "name": "wait_for_submission",
        "description": (
            "Wait for the student to submit handwritten Apple Pencil work or ask a follow-up question "
            "from the iPad. Returns structured event metadata AND inline PNG image content so you can "
            "inspect the student's exact handwritten derivation directly."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "after_event_id": {
                    "type": "string",
                    "description": "Optional event_id already processed; waits for any event strictly newer than this.",
                },
                "timeout_seconds": {
                    "type": "number",
                    "description": "Maximum seconds to wait before returning a timeout notice (default 300).",
                },
                "include_image": {
                    "type": "boolean",
                    "description": "Return inline base64 PNG image content block alongside the file path (default true).",
                },
            },
        },
    },
    {
        "name": "get_latest_submission",
        "description": "Non-blocking fetch of the most recent iPad submission or follow-up question, including inline PNG image.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_image": {
                    "type": "boolean",
                    "description": "Include base64 PNG image content block (default true).",
                },
            },
        },
    },
    {
        "name": "push_feedback",
        "description": (
            "Cast structured red-pen grading feedback onto the student's iPad screen and update the mistake notebook. "
            "Optionally advances the iPad to the next problem."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["problem_id", "score", "summary"],
            "properties": {
                "problem_id": {
                    "type": "string",
                    "description": "ID of the graded problem.",
                },
                "submission_id": {
                    "type": "string",
                    "description": "ID returned by wait_for_submission. Pass it to bind feedback to the exact attempt.",
                },
                "score": {
                    "type": "string",
                    "description": "Score badge (e.g. '9 / 10', 'Pass', 'Needs Retry').",
                },
                "summary": {
                    "type": "string",
                    "description": "Concise Markdown + LaTeX grading summary and teaching takeaway.",
                },
                "steps": {
                    "type": "array",
                    "description": "Optional step-by-step rubric checklist shown as red-pen cards on the iPad.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "label": {
                                "type": "string",
                                "description": "Step name (e.g. 'Step 1: Subnet Mask').",
                            },
                            "status": {
                                "type": "string",
                                "enum": ["ok", "wrong", "warn", "info"],
                                "description": "ok (green check), wrong (red cross), warn (amber), info (blue).",
                            },
                            "detail": {
                                "type": "string",
                                "description": "Concise Markdown + LaTeX feedback for this step.",
                            },
                        },
                        "required": ["label", "status", "detail"],
                    },
                },
                "mastery": {
                    "type": "string",
                    "enum": ["mastered", "needs_review", "retry"],
                    "description": "Controls mistake notebook classification (default 'needs_review').",
                },
                "next_problem_id": {
                    "type": "string",
                    "description": "Optional problem ID to automatically switch the iPad to.",
                },
            },
        },
    },
    {
        "name": "get_mistake_notebook",
        "description": "Inspect all problems marked needs_review or retry so you can design targeted remedial drills.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "export_review_markdown",
        "description": "Export the entire study session (problems, embedded handwriting scans, and AI grading) to Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {
                    "type": "string",
                    "description": "Optional target Markdown file path. Defaults to <session_dir>/review_notebook.md.",
                },
            },
        },
    },
]


class DraftCastMCPServer:
    """MCP JSON-RPC 2.0 server backed by an embedded DraftCast HTTP/SSE server."""

    def __init__(
        self,
        default_session_dir: Path,
        default_port: int = 8765,
        default_pack: Optional[str] = None,
        secure: bool = False,
        stdin: Optional[TextIO] = None,
        stdout: Optional[TextIO] = None,
    ) -> None:
        self.default_session_dir = Path(default_session_dir).expanduser().resolve()
        self.default_port = default_port
        self.default_pack = default_pack
        self.secure = secure
        self.stdin = stdin or sys.stdin
        self.stdout = stdout or sys.stdout

        self._lock = threading.RLock()
        self.context = threading.local()
        self.store: Optional[SessionStore] = None
        self.http_server: Optional[DraftCastServer] = None

    def _ensure_running(
        self,
        pack=None,
        port=None,
        session_dir=None,
        reset_problems=False,
        resume=False,
        resume_id=None,
        start=False,
    ):
        with self._lock:
            target = (
                Path(session_dir).expanduser().resolve()
                if session_dir
                else (self.store.root if self.store else self.default_session_dir)
            )
            switch = self.store is None or self.store.root != target
            store = (
                SessionStore(target, seed_default_pack=False) if switch else self.store
            )
            initial = self.http_server is None or switch
            chosen = pack or (
                self.default_pack
                if initial and not resume and not reset_problems
                else None
            )
            if resume_id and (pack or reset_problems):
                raise ValueError("Choose a session or a new pack")
            changed_port = (
                self.http_server
                and port is not None
                and port not in (self.http_server.port, self.http_server.actual_port)
            )
            if switch or changed_port:
                if self.http_server:
                    self.http_server.stop()
                    self.http_server = None
            srv = self.http_server
            if srv is None:
                srv = DraftCastServer(
                    store=store,
                    host="0.0.0.0",
                    port=port if port is not None else self.default_port,
                    token=secrets.token_urlsafe(24) if self.secure else None,
                    quiet=True,
                )
                srv.start_background()
            try:
                if resume_id:
                    store.resume(resume_id)
                elif chosen:
                    store.load_pack(chosen)
                elif reset_problems or (
                    start
                    and initial
                    and not resume
                    and (store.list_problems() or store.get_latest_event())
                ):
                    store.clear_problems()
                if start:
                    srv.broadcast_state("session")
            except Exception:
                if srv is not self.http_server:
                    srv.stop()
                raise
            self.store = store
            self.http_server = srv
            return srv

    def _event_to_content(self, event, include_image=True):
        content = [
            {"type": "text", "text": json.dumps(event, ensure_ascii=False, indent=2)}
        ]
        if include_image:
            for path in self.store.image_paths(event):
                content.append(
                    {
                        "type": "image",
                        "data": base64.b64encode(path.read_bytes()).decode("ascii"),
                        "mimeType": "image/jpeg"
                        if path.suffix.lower() in (".jpg", ".jpeg")
                        else "image/png",
                    }
                )
        return content

    def call_tool(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        try:
            if name == "start_session":
                srv = self._ensure_running(
                    pack=args.get("pack"),
                    port=args.get("port"),
                    session_dir=args.get("session_dir"),
                    reset_problems=bool(args.get("reset_problems", False)),
                    resume=args.get("resume", False),
                    resume_id=args.get("resume_id"),
                    start=True,
                )
                assert self.store is not None
                srv.refresh_pairing()
                qr_ascii = render_terminal_qr(srv.pairing_url, border=2, invert=True)
                qr_png_path = self.store.root / "pair_qr.png"
                qr_png_path.write_bytes(render_png_qr(srv.pairing_url))
                payload = {
                    "pairing_url": srv.pairing_url,
                    "local_url": srv.local_url,
                    "qr_page_url": f"http://127.0.0.1:{srv.actual_port}/qr",
                    "qr_png_url": f"http://127.0.0.1:{srv.actual_port}/qr.png",
                    "qr_png_path": str(qr_png_path),
                    "session_dir": str(self.store.root),
                    "session_id": self.store.get_snapshot()["session_id"],
                    "session_ids": self.store.sessions(),
                    "problem_count": len(self.store.list_problems()),
                    "problems": [
                        {"id": p["id"], "title": p["title"]}
                        for p in self.store.list_problems()
                    ],
                    "terminal_qr": qr_ascii,
                }
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, ensure_ascii=False, indent=2),
                        }
                    ]
                }

            if name == "list_problems":
                self._ensure_running()
                assert self.store is not None
                snap = self.store.get_snapshot()
                payload = {
                    "current_problem_id": snap.get("current_problem_id"),
                    "status": snap.get("status"),
                    "mastery": snap.get("mastery"),
                    "problems": snap.get("problems"),
                    "builtin_packs": list_builtin_packs(),
                }
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, ensure_ascii=False, indent=2),
                        }
                    ]
                }

            if name == "push_problem":
                srv = self._ensure_running()
                assert self.store is not None
                prob = self.store.upsert_problem(
                    args, select_now=bool(args.get("select_now", True))
                )
                srv.broadcast_state("problem_pushed")
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {
                                    "ok": True,
                                    "problem": prob,
                                    "pairing_url": srv.pairing_url,
                                },
                                ensure_ascii=False,
                                indent=2,
                            ),
                        }
                    ]
                }

            if name == "wait_for_submission":
                self._ensure_running()
                assert self.store is not None
                timeout = float(args.get("timeout_seconds", 300))
                if not math.isfinite(timeout) or timeout < 0:
                    raise ValueError("Invalid timeout")
                ev = self.store.wait_for_event(
                    after_event_id=args.get("after_event_id"),
                    timeout_seconds=timeout,
                    cancel=getattr(self.context, "cancel", None),
                )
                if ev is None:
                    return {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(
                                    {
                                        "timeout": True,
                                        "message": "No new submission arrived before timeout.",
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        ]
                    }
                return {
                    "content": self._event_to_content(
                        ev, include_image=bool(args.get("include_image", True))
                    )
                }

            if name == "get_latest_submission":
                self._ensure_running()
                assert self.store is not None
                ev = self.store.get_latest_event()
                if ev is None:
                    return {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(
                                    {"empty": True, "message": "No submission yet."}
                                ),
                            }
                        ]
                    }
                return {
                    "content": self._event_to_content(
                        ev, include_image=bool(args.get("include_image", True))
                    )
                }

            if name == "push_feedback":
                srv = self._ensure_running()
                assert self.store is not None
                fb = self.store.push_feedback(
                    problem_id=str(args["problem_id"]),
                    score=str(args["score"]),
                    summary=str(args["summary"]),
                    steps=args.get("steps"),
                    submission_id=args.get("submission_id"),
                    mastery=str(args.get("mastery") or "needs_review"),
                    next_problem_id=str(args.get("next_problem_id") or ""),
                )
                srv.broadcast_state("feedback")
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"ok": True, "feedback": fb},
                                ensure_ascii=False,
                                indent=2,
                            ),
                        }
                    ]
                }

            if name == "get_mistake_notebook":
                self._ensure_running()
                assert self.store is not None
                mistakes = self.store.get_mistake_notebook()
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"mistakes": mistakes}, ensure_ascii=False, indent=2
                            ),
                        }
                    ]
                }

            if name == "export_review_markdown":
                self._ensure_running()
                assert self.store is not None
                out = self.store.export_review_markdown(
                    Path(args["output_path"]) if args.get("output_path") else None
                )
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"ok": True, "markdown_path": str(out)},
                                ensure_ascii=False,
                            ),
                        }
                    ]
                }

            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
            }
        except Exception as exc:
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Tool error ({name}): {exc}"}],
            }

    def handle_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = msg.get("method", "")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # Notifications have no id and expect no reply
        if req_id is None:
            return None

        def ok(result: Any) -> Dict[str, Any]:
            return {"jsonrpc": "2.0", "id": req_id, "result": result}

        def err(code: int, message: str) -> Dict[str, Any]:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": code, "message": message},
            }

        if method == "initialize":
            client_ver = str(
                params.get("protocolVersion") or SUPPORTED_PROTOCOL_VERSIONS[0]
            )
            proto = (
                client_ver
                if client_ver in SUPPORTED_PROTOCOL_VERSIONS
                else SUPPORTED_PROTOCOL_VERSIONS[0]
            )
            return ok(
                {
                    "protocolVersion": proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {"name": "draftcast", "version": __version__},
                }
            )

        if method == "ping":
            return ok({})

        if method == "tools/list":
            return ok({"tools": TOOLS_SCHEMA})

        if method == "tools/call":
            tname = str(params.get("name") or "")
            targs = params.get("arguments") or {}
            return ok(self.call_tool(tname, targs))

        if method == "resources/list":
            return ok(
                {
                    "resources": [
                        {
                            "uri": "draftcast://session/state",
                            "name": "Active Session State",
                            "mimeType": "application/json",
                            "description": "Live JSON snapshot of current DraftCast problems, status, and feedback.",
                        },
                        {
                            "uri": "draftcast://session/mistakes",
                            "name": "Mistake Notebook",
                            "mimeType": "application/json",
                            "description": "All non-mastered problems with latest handwriting paths and critiques.",
                        },
                    ]
                }
            )

        if method == "resources/read":
            uri = str(params.get("uri") or "")
            self._ensure_running()
            assert self.store is not None
            if uri == "draftcast://session/state":
                txt = json.dumps(
                    self.store.get_snapshot(), ensure_ascii=False, indent=2
                )
                return ok(
                    {
                        "contents": [
                            {"uri": uri, "mimeType": "application/json", "text": txt}
                        ]
                    }
                )
            if uri == "draftcast://session/mistakes":
                txt = json.dumps(
                    self.store.get_mistake_notebook(), ensure_ascii=False, indent=2
                )
                return ok(
                    {
                        "contents": [
                            {"uri": uri, "mimeType": "application/json", "text": txt}
                        ]
                    }
                )
            return err(-32602, f"Unknown resource URI: {uri}")

        return err(-32601, f"Method not found: {method}")

    def run_stdio(self) -> int:
        lock = threading.Lock()
        workers = {}

        def send(reply):
            if reply is not None:
                with lock:
                    self.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                    self.stdout.flush()

        def dispatch(message, cancel=None):
            self.context.cancel = cancel
            try:
                reply = self.handle_message(message)
            except Exception as exc:
                reply = {
                    "jsonrpc": "2.0",
                    "id": message.get("id"),
                    "error": {"code": -32603, "message": str(exc)},
                }
            if cancel is None or not cancel.is_set():
                send(reply)

        try:
            for raw in self.stdin:
                if not raw.strip():
                    continue
                try:
                    msg = json.loads(raw)
                except ValueError:
                    send(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": "Parse error"},
                        }
                    )
                    continue
                if (
                    not isinstance(msg, dict)
                    or msg.get("jsonrpc") != "2.0"
                    or not isinstance(msg.get("method"), str)
                    or not isinstance(msg.get("id"), (str, int, type(None)))
                ):
                    send(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32600, "message": "Invalid request"},
                        }
                    )
                    continue
                params = msg.get("params", {})
                rid = msg.get("id")
                if not isinstance(params, dict) or not isinstance(
                    params.get("arguments", {}), dict
                ):
                    if rid is not None:
                        send(
                            {
                                "jsonrpc": "2.0",
                                "id": rid,
                                "error": {"code": -32602, "message": "Invalid params"},
                            }
                        )
                    continue
                workers = {k: v for k, v in workers.items() if v[1].is_alive()}
                if msg["method"] == "notifications/cancelled":
                    key = params.get("requestId")
                    if isinstance(key, (str, int)) and key in workers:
                        workers[key][0].set()
                elif (
                    msg["method"] == "tools/call"
                    and params.get("name") == "wait_for_submission"
                    and rid is not None
                ):
                    if rid in workers or len(workers) >= 8:
                        send(
                            {
                                "jsonrpc": "2.0",
                                "id": rid,
                                "error": {
                                    "code": -32600,
                                    "message": "Duplicate or excessive waits",
                                },
                            }
                        )
                        continue
                    cancel = threading.Event()
                    thread = threading.Thread(
                        target=dispatch, args=(msg, cancel), daemon=True
                    )
                    workers[rid] = (cancel, thread)
                    thread.start()
                else:
                    dispatch(msg)
        finally:
            for cancel, thread in workers.values():
                cancel.set()
                thread.join(timeout=1)
            if self.http_server is not None:
                self.http_server.stop()
        return 0
