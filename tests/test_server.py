"""HTTP + SSE + Token Auth integration tests for DraftCastServer."""

import json
import urllib.error
import urllib.request
from pathlib import Path

from draftcast.server import DraftCastServer, _is_usable_lan_ip
from draftcast.storage import SessionStore


def test_lan_ip_filters_fake_tun_ranges():
    assert _is_usable_lan_ip("192.168.1.42") is True
    assert _is_usable_lan_ip("10.250.160.73") is True
    assert _is_usable_lan_ip("172.16.0.5") is True
    # Clash/Surge/Mihomo Fake-IP TUN range must be rejected
    assert _is_usable_lan_ip("198.18.0.1") is False
    assert _is_usable_lan_ip("127.0.0.1") is False
    assert _is_usable_lan_ip("169.254.1.2") is False
    assert _is_usable_lan_ip("100.64.0.1") is False

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAB0AAAAdCAAAAABz+DjTAAAAiklEQVR42rVSURbAIAjqBtz/tKxNyFpuf/nRS0mCrPEv2lkUEX3Tt5kZZaw3lFmieAC1K3uj9FKiYN2rM6TrMyqVcOei2TGqL78mRZyhDqUqRJ2WncyucrRzRiXUjM59b7IPZ5Vm8aLwOz/W9larnX0Ki699CjaMaoKaUz0jEaP8V1I0Wk//58+4ALTdbjbiczV5AAAAAElFTkSuQmCC"
)
TINY_DATA_URL = f"data:image/png;base64,{TINY_PNG_B64}"


def _req(url: str, data=None, token: str = ""):
    headers = {}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["X-DraftCast-Token"] = token
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, resp.headers.get("Content-Type", ""), resp.read()


def test_http_endpoints_and_token_auth(tmp_path: Path):
    store = SessionStore(tmp_path / "sess", pack="algorithms")
    srv = DraftCastServer(store, host="127.0.0.1", port=0, token="secret123", quiet=True)
    srv.start_background()
    base = f"http://127.0.0.1:{srv.actual_port}"

    try:
        # Unauthorized without token
        try:
            _req(f"{base}/api/state")
            assert False, "Expected 401"
        except urllib.error.HTTPError as e:
            assert e.code == 401

        # Public assets & QR page still work
        status, ctype, raw = _req(f"{base}/qr")
        assert status == 200 and "text/html" in ctype and b"<svg" in raw

        status, _, raw = _req(f"{base}/manifest.json")
        assert status == 200 and b"DraftCast" in raw

        # Authenticated index + state
        status, _, raw = _req(f"{base}/",token="secret123")
        assert status == 200 and b"DraftCast" in raw

        status, _, raw = _req(f"{base}/api/state", token="secret123")
        assert status == 200
        snap = json.loads(raw)
        assert snap["problems"][0]["id"] == "ALG-1"

        # Submit canvas
        status, _, raw = _req(
            f"{base}/api/submit",
            data={"problem_id": "ALG-1", "pages": [TINY_DATA_URL], "note": "Check table"},
            token="secret123",
        )
        assert status == 200
        sub_ev = json.loads(raw)["event"]
        assert sub_ev["kind"] == "submission"

        # Fetch saved PNG over HTTP
        status, ctype, png_bytes = _req(f"{base}{sub_ev['combined_url']}", token="secret123")
        assert status == 200 and "image/png" in ctype and png_bytes.startswith(b"\x89PNG")

        # Push feedback over HTTP
        status, _, raw = _req(
            f"{base}/api/feedback",
            data={
                "problem_id": "ALG-1",
                "score": "10 / 10",
                "summary": "Great DP table!",
                "mastery": "mastered",
            },
            token="secret123",
        )
        assert status == 200

        # Export Markdown over HTTP
        status, ctype, md_raw = _req(f"{base}/api/export", token="secret123")
        assert status == 200 and "text/markdown" in ctype and b"Great DP table!" in md_raw
    finally:
        srv.stop()
