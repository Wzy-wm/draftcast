"""Regression tests for session isolation and the server's real transports."""

import base64
import io
import json
import socket
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

import pytest

from draftcast.mcp_server import DraftCastMCPServer
from draftcast.qr import render_png_qr
from draftcast.server import DraftCastServer
from draftcast.storage import SessionStore

PAGES = [
    base64.b64encode(render_png_qr(label, module_px=2)).decode() for label in ("A", "B")
]


def test_ordered_delivery_and_exact_grades(tmp_path):
    store = SessionStore(tmp_path, pack="calculus")
    a, b = [store.record_submission("CALC-1", [p]) for p in PAGES]
    assert store.wait_for_event(timeout_seconds=0) == a
    assert SessionStore(tmp_path).wait_for_event(timeout_seconds=0) == b
    assert store.wait_for_event(timeout_seconds=0) is None
    assert store.wait_for_event("", 0) == a
    assert store.wait_for_event(a["event_id"], 0) == b
    assert store.record_question("CALC-2", "why?")["combined_path"] == ""
    store.push_feedback(
        "CALC-1", "9", "new", mastery="mastered", submission_id=b["event_id"]
    )
    old = store.push_feedback("CALC-1", "3", "old", submission_id=a["event_id"])
    assert old["submission_url"] == a["combined_url"]
    assert store.get_mistake_notebook() == []
    assert store.get_snapshot()["feedback_by_problem"]["CALC-1"]["score"] == "9"
    with pytest.raises(ValueError, match="submission_id"):
        store.push_feedback("CALC-1", "9", "ambiguous")
    with pytest.raises(ValueError):
        store.push_feedback("CALC-2", "3", "wrong", submission_id=a["event_id"])
    q = store.record_submission("CALC-1", PAGES, kind="question")
    store.push_feedback("CALC-1", "", "explanation", submission_id=q["submission_id"])
    assert store.get_snapshot()["mastery"]["CALC-1"] == "mastered"


def test_originals_without_pillow_and_portable_zip(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "PIL", None)
    store = SessionStore(tmp_path, pack="algorithms")
    event = store.record_submission("ALG-2", PAGES)
    mcp = DraftCastMCPServer(tmp_path)
    mcp.store = store
    assert [x["data"] for x in mcp._event_to_content(event)[1:]] == PAGES
    with zipfile.ZipFile(io.BytesIO(store.export_zip())) as archive:
        md = archive.read("review.md").decode()
        assert "image/svg+xml" in md
        for idx, path in enumerate(event["pages"]):
            name = "images/" + Path(path).name
            assert name in md and archive.read(name) == base64.b64decode(PAGES[idx])
    with pytest.raises(ValueError):
        store.record_submission("ALG-2", [PAGES[0], "AAAA"])
    assert len(list(store.submissions_dir.iterdir())) == 2


def test_archive_resume_and_revision(tmp_path):
    store = SessionStore(tmp_path, pack="calculus")
    orig = store.get_snapshot()
    store.record_submission("CALC-1", PAGES)
    store.push_feedback("CALC-1", "6", "again")
    store.upsert_problem({"id": "CALC-1", "title": "updated"})
    assert "Cyclic Integration" in store.export_review_markdown().read_text()
    assert not store.get_mistake_notebook()
    store.clear_problems()
    snap = store.get_snapshot()
    assert not any(
        snap[k]
        for k in (
            "problems",
            "history_count",
            "mastery",
            "latest_submission",
            "feedback",
            "mistakes",
        )
    )
    assert not store.get_latest_event()
    store.upsert_problem({"id": "CALC-1"})
    with pytest.raises(ValueError):
        store.record_submission("CALC-1", PAGES, session_id=orig["session_id"])
    store.resume(orig["session_id"])
    assert store.get_snapshot()["history_count"] == 2


def test_legacy_recovery_and_concurrent_writers(tmp_path):
    history = tmp_path / "history.json"
    history.write_text("{")
    with pytest.raises(ValueError, match="history.json"):
        SessionStore(tmp_path)
    assert history.read_text() == "{"
    history.write_text("[]")
    (tmp_path / "problems.json").write_text('[{"id":"A","title":"old"}]')
    store = SessionStore(tmp_path)

    def submit(i):
        SessionStore(tmp_path).record_submission("A", PAGES[:1], note=str(i))

    with ThreadPoolExecutor(4) as executor:
        list(executor.map(submit, range(8)))
    assert store.get_snapshot()["history_count"] == 8
    assert len(list(store.submissions_dir.glob("*.png"))) == 8
    assert history.read_text() == "[]"


def test_pairing_sse_and_chinese_id(tmp_path):
    store = SessionStore(tmp_path, pack="calculus")
    srv = DraftCastServer(store, host="127.0.0.1", port=0, token="private", quiet=True)
    srv.start_background()
    try:
        url = srv.pairing_url
        base = url.split("?")[0]
        client = build_opener(HTTPCookieProcessor(CookieJar()))
        with client.open(url, timeout=3) as page:
            assert page.url == base
        with pytest.raises(HTTPError) as invalid:
            urlopen(url, timeout=3)
        assert invalid.value.code == 401
        with client.open(base + "api/events", timeout=4) as stream:

            def frame():
                assert stream.readline() == b"event: state\n"
                data = json.loads(stream.readline()[6:])
                assert stream.readline() == b"\n"
                return data

            before = frame()
            assert "pairing_url" not in before
            store.upsert_problem({"id": "练习一"}, select_now=False)
            srv.broadcast_state()
            after = frame()
            assert after["version"] > before["version"] and len(after["problems"]) == 3
            assert after["current_problem_id"] == before["current_problem_id"]
        ev = store.record_submission("练习一", PAGES[:1])
        assert client.open(base + ev["combined_url"][1:]).read() == base64.b64decode(
            PAGES[0]
        )
        with pytest.raises(HTTPError) as invalid:
            client.open(
                Request(
                    base + "api/submit",
                    data=b'{"pages":[42],"problem_id":"CALC-1"}',
                    headers={"Content-Type": "application/json"},
                )
            )
        assert invalid.value.code == 400
    finally:
        srv.stop()


def test_mcp_bind_retry_and_reopen(tmp_path):
    SessionStore(tmp_path, pack="algorithms")
    with socket.socket() as busy:
        busy.bind(("0.0.0.0", 0))
        busy.listen()
        mcp = DraftCastMCPServer(tmp_path, busy.getsockname()[1])
        try:
            assert mcp.call_tool("start_session", {})["isError"]
            result = mcp.call_tool("start_session", {"port": 0})
            data = json.loads(result["content"][0]["text"])
            assert data["problem_count"] == 0
            with urlopen(data["local_url"] + "api/health", timeout=4) as response:
                assert json.load(response)["ok"]
        finally:
            if mcp.http_server:
                mcp.http_server.stop()


def test_stdio_ping_during_wait_and_cancel(tmp_path):
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "draftcast",
            "mcp",
            "--port",
            "0",
            "--session",
            str(tmp_path),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )

    def send(message):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()

    try:
        send([])
        send(
            dict(
                jsonrpc="2.0",
                id=1,
                method="tools/call",
                params={
                    "name": "wait_for_submission",
                    "arguments": {"timeout_seconds": 3},
                },
            )
        )
        send(dict(jsonrpc="2.0", id=2, method="ping"))
        assert json.loads(proc.stdout.readline())["error"]["code"] == -32600
        assert json.loads(proc.stdout.readline())["id"] == 2
        send(
            dict(
                jsonrpc="2.0", method="notifications/cancelled", params={"requestId": 1}
            )
        )
        out, _ = proc.communicate(timeout=5)
        assert proc.returncode == 0 and not out
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
