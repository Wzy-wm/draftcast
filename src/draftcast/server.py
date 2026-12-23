"""Lightweight local HTTP + Server-Sent Events (SSE) server for DraftCast.

Zero external dependencies (pure Python stdlib). Serves the iPad Apple Pencil
web canvas, pairing QR page, REST APIs, and live SSE push updates over LAN.
"""

from __future__ import annotations

import ipaddress
import json
import mimetypes
import queue
import secrets
import socket
import subprocess
import sys
import threading
import time
from html import escape as html_escape
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlencode, urlparse

from .images import MAX_BYTES
from .qr import render_png_qr, render_svg_qr, render_terminal_qr
from .storage import SessionStore

WEB_DIR = Path(__file__).parent / "web"


def _is_usable_lan_ip(ip_str: str) -> bool:
    """Return True for genuine private LAN IPv4 addresses (excluding VPN/TUN fake-IPs)."""
    try:
        ip = ipaddress.IPv4Address(ip_str)
    except ValueError:
        return False
    if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
        return False
    # Exclude Clash/Surge/Mihomo Fake-IP TUN range (198.18.0.0/15)
    if ip in ipaddress.IPv4Network("198.18.0.0/15"):
        return False
    # Exclude CGNAT / Tailscale (100.64.0.0/10) during primary LAN check
    if ip in ipaddress.IPv4Network("100.64.0.0/10"):
        return False
    return ip.is_private


def detect_lan_ip() -> str:
    """Detect the primary physical LAN IPv4 address (VPN/TUN-proxy safe)."""
    # 1. macOS Wi-Fi / Ethernet interfaces first (immune to Clash/Surge TUN utun)
    if sys.platform == "darwin":
        for iface in ("en0", "en1", "en2", "en3", "en4", "en5"):
            try:
                out = subprocess.check_output(
                    ["ipconfig", "getifaddr", iface],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=1.0,
                ).strip()
                if _is_usable_lan_ip(out):
                    return out
            except Exception:
                continue

    # 2. Linux `ip -4 addr` / `hostname -I`
    if sys.platform.startswith("linux"):
        try:
            out = subprocess.check_output(
                ["hostname", "-I"], stderr=subprocess.DEVNULL, text=True, timeout=1.0
            ).strip()
            for tok in out.split():
                if _is_usable_lan_ip(tok):
                    return tok
        except Exception:
            pass

    # 3. Cross-platform UDP route probe (works cleanly on Windows & non-TUN macOS/Linux)
    for probe_target in (("192.168.1.1", 80), ("10.0.0.1", 80), ("8.8.8.8", 80)):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.connect(probe_target)
                ip = sock.getsockname()[0]
                if _is_usable_lan_ip(ip):
                    return ip
            finally:
                sock.close()
        except Exception:
            continue

    # 4. Fallback: scan interface addresses returned by socket.getaddrinfo
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if _is_usable_lan_ip(ip):
                return ip
    except Exception:
        pass

    return "127.0.0.1"


class SSEBroker:
    """Thread-safe publish/subscribe broker for Server-Sent Events."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: List[queue.Queue] = []

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=1)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def publish(self, event_name: str, data: Dict[str, Any]) -> None:
        payload = (event_name, json.dumps(data, ensure_ascii=False))
        with self._lock:
            for q in self._subscribers:
                # Each event is a full snapshot. Slow clients only need the newest.
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                q.put_nowait(payload)

    def close(self):
        self.publish("close", {})


class DraftCastServer:
    """Embedded or standalone DraftCast HTTP + SSE server."""

    def __init__(
        self,
        store: SessionStore,
        host: str = "0.0.0.0",
        port: int = 8765,
        token: Optional[str] = None,
        quiet: bool = False,
    ) -> None:
        self.store = store
        self.host = host
        self.port = port
        self.token = token or ""
        self.quiet = quiet
        self.broker = SSEBroker()
        self.lan_ip = detect_lan_ip() if host in ("", "0.0.0.0") else host
        self.pair_lock = threading.Lock()
        self.devices = set()
        self.pair_code = secrets.token_urlsafe(18) if token else ""
        self.closed = threading.Event()
        self.broadcast_lock = threading.Lock()
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def actual_port(self) -> int:
        if self._httpd:
            return int(self._httpd.server_address[1])
        return self.port

    @property
    def pairing_url(self) -> str:
        base = f"http://{self.lan_ip}:{self.actual_port}/"
        if self.token:
            return base + "?" + urlencode({"pair": self.pair_code})
        return base

    @property
    def local_url(self) -> str:
        base = f"http://{self.host if self.host not in ('0.0.0.0', '') else '127.0.0.1'}:{self.actual_port}/"
        if self.token:
            return base + "?" + urlencode({"token": self.token})
        return base

    def broadcast_state(self, reason: str = "state") -> None:
        with self.broadcast_lock:
            snap = self.store.get_snapshot()
            snap["event_reason"] = reason
            self.broker.publish("state", snap)

    def refresh_pairing(self):
        with self.pair_lock:
            if self.token:
                self.pair_code = secrets.token_urlsafe(18)
            return self.pairing_url

    def _make_handler(self):
        srv_ref = self

        class RequestHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt: str, *args: Any) -> None:
                if not srv_ref.quiet:
                    print(
                        f"[DraftCast] {self.address_string()} {self.command} {urlparse(self.path).path}",
                        flush=True,
                    )

            def _check_auth(self, query: Dict[str, List[str]]) -> bool:
                if not srv_ref.token:
                    return True
                tok = (
                    self.headers.get("X-DraftCast-Token", "")
                    or (query.get("token") or [""])[0]
                )
                if secrets.compare_digest(tok.encode(), srv_ref.token.encode()):
                    return True
                cookies = SimpleCookie()
                try:
                    cookies.load(self.headers.get("Cookie", ""))
                except CookieError:
                    return False
                cookie = cookies.get(f"dc_{srv_ref.actual_port}")
                return bool(
                    cookie
                    and (
                        cookie.value in srv_ref.devices
                        or srv_ref.store.has_device(cookie.value, srv_ref.token)
                    )
                )

            def _local(self):
                return ipaddress.ip_address(self.client_address[0]).is_loopback

            def _login(self, query):
                pair = (query.get("pair") or [""])[0]
                with srv_ref.pair_lock:
                    if pair:
                        if not secrets.compare_digest(
                            pair.encode(), srv_ref.pair_code.encode()
                        ):
                            return False
                        srv_ref.pair_code = secrets.token_urlsafe(18)
                    elif not self._check_auth(query):
                        return False
                    device = secrets.token_urlsafe(24)
                    srv_ref.devices.add(device)
                    srv_ref.store.add_device(device, srv_ref.token)
                dest = "/?desktop=1" if query.get("desktop") == ["1"] else "/"
                self._send_bytes(
                    b"",
                    "text/html",
                    303,
                    {
                        "Location": dest,
                        "Set-Cookie": f"dc_{srv_ref.actual_port}={device}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400",
                    },
                )
                return True

            def _send_bytes(
                self,
                raw: bytes,
                content_type: str,
                status: int = 200,
                extra_headers: Optional[Dict[str, str]] = None,
            ) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
                )
                self.send_header("Content-Length", str(len(raw)))
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def _send_json(self, payload: Any, status: int = 200) -> None:
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send_bytes(raw, "application/json; charset=utf-8", status=status)

            def _read_json(self) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return None, "invalid content-length"
                if not 0 < length <= MAX_BYTES:
                    self.close_connection = True
                    return None, "Invalid body size (maximum 32 MiB)"
                raw = self.rfile.read(length)
                try:
                    data = json.loads(raw.decode("utf-8"))
                    if not isinstance(data, dict):
                        return None, "json body must be an object"
                    return data, None
                except Exception as exc:
                    return None, f"invalid json: {exc}"

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)

                # Static PWA assets stay readable without auth
                if path == "/manifest.json":
                    self._send_bytes(
                        (WEB_DIR / "manifest.json").read_bytes(),
                        "application/manifest+json",
                    )
                    return
                if path == "/icon.svg":
                    self._send_bytes(
                        (WEB_DIR / "icon.svg").read_bytes(), "image/svg+xml"
                    )
                    return
                if path.startswith(("/js/", "/vendor/")) or path == "/app.css":
                    asset = (WEB_DIR / path.lstrip("/")).resolve()
                    if (
                        asset.is_relative_to(WEB_DIR.resolve())
                        and asset.is_file()
                        and asset.suffix in (".css", ".js", ".woff2")
                    ):
                        self._send_bytes(
                            asset.read_bytes(),
                            mimetypes.guess_type(asset.name)[0]
                            or "application/octet-stream",
                        )
                    else:
                        self._send_json({"error": "not found"}, 404)
                    return
                if path in ("/qr", "/qr.png") and not self._local():
                    self._send_json({"error": "Pair on the host computer"}, 403)
                    return
                if (
                    srv_ref.token
                    and path == "/"
                    and ("pair" in query or "token" in query)
                ):
                    if self._login(query):
                        return
                    self._send_json(
                        {
                            "error": "Pairing expired; scan a fresh code on your computer."
                        },
                        401,
                    )
                    return
                if path == "/qr.png":
                    self._send_bytes(render_png_qr(srv_ref.pairing_url), "image/png")
                    return

                if path == "/qr":
                    link = srv_ref.pairing_url
                    svg = render_svg_qr(link, border=3, module_px=8)
                    desktop_href = (
                        f"{srv_ref.local_url}&desktop=1"
                        if srv_ref.token
                        else f"{srv_ref.local_url}?desktop=1"
                    )
                    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DraftCast — Pair iPad</title>
<style>
  body{{font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text",sans-serif;background:#f8fafc;color:#0f172a;margin:0;min-height:100vh;display:grid;place-items:center}}
  .card{{background:#fff;border:1px solid #e2e8f0;border-radius:20px;padding:32px 36px;text-align:center;box-shadow:0 16px 40px rgba(15,23,42,.08);max-width:420px}}
  h1{{margin:0 0 8px;font-size:22px}} p{{margin:0 0 18px;color:#475569;font-size:14px;line-height:1.5}}
  .qr{{display:inline-block;padding:12px;background:#fff;border:1px solid #e2e8f0;border-radius:14px}}
  .url{{margin-top:16px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px;background:#f1f5f9;padding:8px 12px;border-radius:10px;word-break:break-all}}
  a.btn{{display:inline-block;margin-top:16px;padding:9px 16px;border-radius:10px;background:#1d4ed8;color:#fff;text-decoration:none;font-size:13px;font-weight:600}}
</style></head><body>
<div class="card">
  <h1>DraftCast</h1>
  <p>Scan with your iPad Camera to open the live Apple Pencil handwriting desk.</p>
  <div class="qr">{svg}</div>
  <div class="url">{html_escape(link)}</div>
  <a class="btn" href="{html_escape(desktop_href)}">Open Desktop Preview</a>
</div></body></html>""".encode("utf-8")
                    self._send_bytes(html, "text/html; charset=utf-8")
                    return

                if not self._check_auth(query):
                    self._send_json(
                        {"error": "unauthorized: invalid or missing pairing token"},
                        status=401,
                    )
                    return

                if path == "/":
                    self._send_bytes(
                        (WEB_DIR / "index.html").read_bytes(),
                        "text/html; charset=utf-8",
                    )
                    return

                if path == "/api/health":
                    self._send_json(
                        {
                            "ok": True,
                        }
                    )
                    return

                if path == "/api/state":
                    snap = srv_ref.store.get_snapshot()

                    self._send_json(snap)
                    return

                if path == "/api/mistakes":
                    self._send_json({"mistakes": srv_ref.store.get_mistake_notebook()})
                    return

                if path == "/api/export.zip":
                    self._send_bytes(
                        srv_ref.store.export_zip(),
                        "application/zip",
                        extra_headers={
                            "Content-Disposition": 'attachment; filename="draftcast_review.zip"'
                        },
                    )
                    return
                if path == "/api/export":
                    raw = srv_ref.store._review(
                        srv_ref.store.root / "review_notebook.md"
                    ).encode("utf-8")
                    self._send_bytes(
                        raw,
                        "text/markdown; charset=utf-8",
                        extra_headers={
                            "Content-Disposition": 'attachment; filename="draftcast_review.md"'
                        },
                    )
                    return

                if path == "/api/events":
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()

                    q = srv_ref.broker.subscribe()
                    try:
                        # Send immediate initial state frame
                        init_snap = srv_ref.store.get_snapshot()

                        init_msg = f"event: state\ndata: {json.dumps(init_snap, ensure_ascii=False)}\n\n"
                        self.wfile.write(init_msg.encode("utf-8"))
                        self.wfile.flush()

                        last_version = init_snap["version"]
                        heartbeat = time.monotonic()
                        while not srv_ref.closed.is_set():
                            try:
                                ev_name, payload_str = q.get(timeout=2.0)
                                if ev_name == "close":
                                    self.close_connection = True
                                    return
                                last_version = json.loads(payload_str)["version"]
                                msg = f"event: {ev_name}\ndata: {payload_str}\n\n"
                                self.wfile.write(msg.encode("utf-8"))
                                self.wfile.flush()
                            except queue.Empty:
                                if srv_ref.store.version() != last_version:
                                    srv_ref.broadcast_state("external")
                                    continue
                                if time.monotonic() - heartbeat < 20:
                                    continue
                                heartbeat = time.monotonic()
                                self.wfile.write(b": keepalive\n\n")
                                self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        pass
                    finally:
                        srv_ref.broker.unsubscribe(q)
                    return

                if path.startswith("/submissions/"):
                    fname = Path(unquote(path)).name
                    fpath = (srv_ref.store.submissions_dir / fname).resolve()
                    if (
                        fpath.parent == srv_ref.store.submissions_dir.resolve()
                        and fpath.suffix.lower() in (".jpg", ".jpeg", ".png")
                        and fpath.exists()
                        and fpath.is_file()
                    ):
                        ctype = (
                            "image/jpeg"
                            if fpath.suffix.lower() in (".jpg", ".jpeg")
                            else "image/png"
                        )
                        self._send_bytes(fpath.read_bytes(), ctype)
                        return
                    self._send_json({"error": "not found"}, status=404)
                    return

                self._send_json({"error": "not found"}, status=404)

            def do_POST(self) -> None:
                self.close_connection = True
                origin = self.headers.get("Origin", "")
                if origin and origin != "http://" + self.headers.get("Host", ""):
                    self._send_json({"error": "Invalid origin"}, 403)
                    return
                if self.headers.get_content_type() != "application/json":
                    self._send_json({"error": "Expected application/json"}, 415)
                    return
                try:
                    self._post()
                except (ValueError, TypeError, KeyError) as exc:
                    self._send_json({"error": str(exc)}, 400)

            def _post(self):
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)
                if not self._check_auth(query):
                    self._send_json({"error": "unauthorized"}, status=401)
                    return

                data, err = self._read_json()
                if err or data is None:
                    self._send_json({"error": err or "invalid body"}, status=400)
                    return

                if path == "/api/select":
                    pid = str(data.get("problem_id", ""))
                    srv_ref.store.select_problem(pid, data.get("session_id"))
                    srv_ref.broadcast_state("select")
                    self._send_json({"ok": True, "problem_id": pid})
                    return

                if path == "/api/submit":
                    try:
                        meta = srv_ref.store.record_submission(
                            problem_id=str(data.get("problem_id") or "unknown"),
                            pages=data.get("pages"),
                            session_id=data.get("session_id"),
                            revision=data.get("revision"),
                            kind=data.get("kind", "submission"),
                            note=str(data.get("note") or ""),
                            problem_title=str(data.get("problem_title") or ""),
                        )
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, status=400)
                        return
                    srv_ref.broadcast_state("submit")
                    self._send_json({"ok": True, "event": meta})
                    return

                if path == "/api/ask":
                    try:
                        meta = srv_ref.store.record_question(
                            problem_id=str(data.get("problem_id") or "unknown"),
                            question=str(data.get("question") or ""),
                            session_id=data.get("session_id"),
                            revision=data.get("revision"),
                        )
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, status=400)
                        return
                    srv_ref.broadcast_state("question")
                    self._send_json({"ok": True, "event": meta})
                    return

                if path == "/api/problems":
                    select_now = bool(data.get("select_now", True))
                    prob = srv_ref.store.upsert_problem(data, select_now=select_now)
                    srv_ref.broadcast_state("problem_pushed")
                    self._send_json({"ok": True, "problem": prob})
                    return

                if path == "/api/feedback":
                    fb = srv_ref.store.push_feedback(
                        problem_id=str(data.get("problem_id") or ""),
                        score=str(data.get("score") or ""),
                        summary=str(data.get("summary") or data.get("body") or ""),
                        steps=data.get("steps"),
                        submission_id=data.get("submission_id"),
                        mastery=str(data.get("mastery") or "needs_review"),
                        next_problem_id=str(data.get("next_problem_id") or ""),
                    )
                    srv_ref.broadcast_state("feedback")
                    self._send_json({"ok": True, "feedback": fb})
                    return

                self._send_json({"error": "not found"}, status=404)

        return RequestHandler

    def start_background(self) -> str:
        """Start the HTTP/SSE server in a daemon thread and return its pairing URL."""
        if self._httpd is not None:
            return self.pairing_url
        self.closed.clear()
        handler = self._make_handler()
        self._httpd = ThreadingHTTPServer((self.host, self.port), handler)
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, name="draftcast-http", daemon=True
        )
        self._thread.start()
        return self.pairing_url

    def serve_forever(self) -> None:
        self.start_background()
        assert self._thread is not None
        try:
            while self._thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def stop(self) -> None:
        if self._httpd is not None:
            self.closed.set()
            self.broker.close()
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
            self._thread = None

    def format_startup_banner(self) -> str:
        qr_ascii = render_terminal_qr(self.pairing_url, border=2, invert=True)
        lines = [
            "",
            "┌──────────────────────────────────────────────────────────────┐",
            "│  DraftCast — Live iPad Apple Pencil ↔ AI Agent Study Desk    │",
            "└──────────────────────────────────────────────────────────────┘",
            f"  iPad URL  : {self.pairing_url}",
            f"  Desktop   : {self.local_url}?desktop=1"
            if not self.token
            else f"  Desktop   : {self.local_url}&desktop=1",
            f"  QR Page   : http://127.0.0.1:{self.actual_port}/qr",
            f"  Session   : {self.store.root}",
            "",
            "  Scan with your iPad Camera:",
            "",
        ]
        for row in qr_ascii.splitlines():
            lines.append("    " + row)
        lines.append("")
        return "\n".join(lines)
