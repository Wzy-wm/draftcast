"""Command-line interface for DraftCast."""

from __future__ import annotations

import argparse
import json
import secrets
import urllib.request
from pathlib import Path
from typing import List, Optional

from . import __version__
from .mcp_server import DraftCastMCPServer
from .server import DraftCastServer
from .storage import SessionStore, list_builtin_packs

DEFAULT_SESSION_DIR = Path.cwd() / ".draftcast"


def _http_post_json(url: str, payload: dict, token: str = "") -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-DraftCast-Token"] = token
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def cmd_start(args: argparse.Namespace) -> int:
    store = SessionStore(Path(args.session), pack=args.pack)
    token = secrets.token_urlsafe(24) if args.secure else (args.token or None)
    srv = DraftCastServer(
        store=store, host=args.host, port=args.port, token=token, quiet=args.quiet
    )
    srv.start_background()
    from .qr import render_png_qr

    (store.root / "pair_qr.png").write_bytes(render_png_qr(srv.pairing_url))
    print(srv.format_startup_banner(), flush=True)
    srv.serve_forever()
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    mcp = DraftCastMCPServer(
        default_session_dir=Path(args.session),
        default_port=args.port,
        default_pack=args.pack,
        secure=args.secure,
    )
    return mcp.run_stdio()


def cmd_packs(_args: argparse.Namespace) -> int:
    packs = list_builtin_packs()
    if not packs:
        print("No built-in packs found.")
        return 0
    print("Available DraftCast demo packs:\n")
    for p in packs:
        print(f"  - {p['name']:15s} ({p['count']} problems) — {p['title']}")
        if p["description"]:
            print(f"    {p['description']}")
    return 0


def cmd_push_problem(args: argparse.Namespace) -> int:
    if args.json_file:
        payload = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
    else:
        body_text = (
            Path(args.body_file).read_text(encoding="utf-8")
            if args.body_file
            else (args.body or "")
        )
        payload = {
            "id": args.id,
            "kind": args.kind,
            "title": args.title,
            "body": body_text,
            "level": args.level or "",
            "hint": args.hint or "",
            "tags": [t.strip() for t in (args.tags or "").split(",") if t.strip()],
            "select_now": not args.no_select,
        }
    if args.url:
        res = _http_post_json(
            f"{args.url.rstrip('/')}/api/problems", payload, token=args.token or ""
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        store = SessionStore(Path(args.session))
        prob = store.upsert_problem(payload, select_now=not args.no_select)
        print(json.dumps({"ok": True, "problem": prob}, ensure_ascii=False, indent=2))
    return 0


def cmd_push_feedback(args: argparse.Namespace) -> int:
    summary = (
        Path(args.summary_file).read_text(encoding="utf-8")
        if args.summary_file
        else (args.summary or "")
    )
    steps = json.loads(args.steps_json) if args.steps_json else None
    payload = {
        "problem_id": args.problem_id,
        "score": args.score,
        "submission_id": args.submission_id,
        "summary": summary,
        "steps": steps,
        "mastery": args.mastery,
        "next_problem_id": args.next_problem or "",
    }
    if args.url:
        res = _http_post_json(
            f"{args.url.rstrip('/')}/api/feedback", payload, token=args.token or ""
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        store = SessionStore(Path(args.session))
        fb = store.push_feedback(**payload)
        print(json.dumps({"ok": True, "feedback": fb}, ensure_ascii=False, indent=2))
    return 0


def cmd_wait(args: argparse.Namespace) -> int:
    store = SessionStore(Path(args.session))
    ev = store.wait_for_event(after_event_id=args.after, timeout_seconds=args.timeout)
    if ev is None:
        print(json.dumps({"timeout": True}))
        return 1
    print(json.dumps(ev, ensure_ascii=False, indent=2))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    store = SessionStore(Path(args.session))
    if args.output and args.output.endswith(".zip"):
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(store.export_zip())
    else:
        out = store.export_review_markdown(Path(args.output) if args.output else None)
    print(f"Exported review notebook to: {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="draftcast",
        description="DraftCast — Turn your iPad into a live AI handwriting desk.",
    )
    parser.add_argument(
        "--version", action="version", version=f"draftcast {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # start
    p_start = sub.add_parser(
        "start", help="Start the local LAN web server and print iPad QR code."
    )
    p_start.add_argument(
        "--pack", help="Built-in pack name (e.g. cs-networks, calculus) or JSON path."
    )
    p_start.add_argument(
        "--port", type=int, default=8765, help="Port to listen on (default: 8765)."
    )
    p_start.add_argument(
        "--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)."
    )
    p_start.add_argument(
        "--session", default=str(DEFAULT_SESSION_DIR), help="Session directory."
    )
    p_start.add_argument(
        "--secure", action="store_true", help="Require a random pairing token."
    )
    p_start.add_argument("--token", help="Use a specific pairing token.")
    p_start.add_argument(
        "--quiet", action="store_true", help="Suppress HTTP access logs."
    )
    p_start.set_defaults(func=cmd_start)

    # mcp
    p_mcp = sub.add_parser(
        "mcp", help="Run DraftCast as a standard MCP stdio server for AI agents."
    )
    p_mcp.add_argument("--pack", help="Optional initial problem pack.")
    p_mcp.add_argument(
        "--port",
        type=int,
        default=8765,
        help="HTTP/SSE port for the iPad canvas (default: 8765).",
    )
    p_mcp.add_argument(
        "--session", default=str(DEFAULT_SESSION_DIR), help="Session directory."
    )
    p_mcp.add_argument(
        "--secure", action="store_true", help="Require a random pairing token."
    )
    p_mcp.set_defaults(func=cmd_mcp)

    # packs
    p_packs = sub.add_parser("packs", help="List built-in demo problem packs.")
    p_packs.set_defaults(func=cmd_packs)

    # push-problem
    p_pp = sub.add_parser(
        "push-problem", help="Cast a problem to an active DraftCast session."
    )
    p_pp.add_argument(
        "--url",
        help="Running DraftCast server URL (e.g. http://127.0.0.1:8765) for live SSE push.",
    )
    p_pp.add_argument("--token", help="Pairing token if server uses --secure.")
    p_pp.add_argument(
        "--session",
        default=str(DEFAULT_SESSION_DIR),
        help="Fallback session directory.",
    )
    p_pp.add_argument("--json-file", help="Load full problem object from a JSON file.")
    p_pp.add_argument("--id", default="P1")
    p_pp.add_argument(
        "--kind",
        choices=["problem", "lecture", "quiz"],
        default="problem",
        help="Card mode: 'problem' (split-screen), 'lecture' (fullscreen annotation), or 'quiz' (choice/judge/handwritten blanks).",
    )
    p_pp.add_argument("--title", default="New Problem")
    p_pp.add_argument("--body", help="Problem body (Markdown + LaTeX).")
    p_pp.add_argument("--body-file", help="Read problem body from file.")
    p_pp.add_argument("--level", help="Stage/difficulty badge.")
    p_pp.add_argument("--hint", help="Collapsible hint.")
    p_pp.add_argument("--tags", help="Comma-separated topic tags.")
    p_pp.add_argument(
        "--no-select",
        action="store_true",
        help="Add without switching iPad immediately.",
    )
    p_pp.set_defaults(func=cmd_push_problem)

    # push-feedback
    p_pf = sub.add_parser("push-feedback", help="Cast grading feedback onto the iPad.")
    p_pf.add_argument("--url", help="Running DraftCast server URL for live SSE push.")
    p_pf.add_argument("--token", help="Pairing token if server uses --secure.")
    p_pf.add_argument(
        "--session",
        default=str(DEFAULT_SESSION_DIR),
        help="Fallback session directory.",
    )
    p_pf.add_argument("--problem-id", required=True)
    p_pf.add_argument("--submission-id", help="Exact submitted attempt to grade")
    p_pf.add_argument("--score", required=True)
    p_pf.add_argument("--summary", help="Grading summary (Markdown + LaTeX).")
    p_pf.add_argument("--summary-file", help="Read grading summary from file.")
    p_pf.add_argument(
        "--steps-json", help='JSON array of {"label","status","detail"} rubric items.'
    )
    p_pf.add_argument(
        "--mastery",
        choices=["mastered", "needs_review", "retry"],
        default="needs_review",
    )
    p_pf.add_argument("--next-problem", help="Optional next problem ID to advance to.")
    p_pf.set_defaults(func=cmd_push_feedback)

    # wait
    p_wait = sub.add_parser(
        "wait", help="Block until a new iPad submission or follow-up question arrives."
    )
    p_wait.add_argument("--session", default=str(DEFAULT_SESSION_DIR))
    p_wait.add_argument(
        "--after", help="Wait for event strictly newer than this event_id."
    )
    p_wait.add_argument("--timeout", type=float, default=300.0)
    p_wait.set_defaults(func=cmd_wait)

    # export
    p_exp = sub.add_parser(
        "export", help="Export session history & handwriting scans to Markdown."
    )
    p_exp.add_argument("--session", default=str(DEFAULT_SESSION_DIR))
    p_exp.add_argument("--output", help="Target .md or portable .zip path.")
    p_exp.set_defaults(func=cmd_export)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
