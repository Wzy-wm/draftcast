"""End-to-end MCP JSON-RPC 2.0 tests for DraftCastMCPServer."""

import json
import threading
import time
import urllib.request
from pathlib import Path

from draftcast.mcp_server import DraftCastMCPServer

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAB0AAAAdCAAAAABz+DjTAAAAiklEQVR42rVSURbAIAjqBtz/tKxNyFpuf/nRS0mCrPEv2lkUEX3Tt5kZZaw3lFmieAC1K3uj9FKiYN2rM6TrMyqVcOei2TGqL78mRZyhDqUqRJ2WncyucrRzRiXUjM59b7IPZ5Vm8aLwOz/W9larnX0Ki699CjaMaoKaUz0jEaP8V1I0Wk//58+4ALTdbjbiczV5AAAAAElFTkSuQmCC"
)
TINY_DATA_URL = f"data:image/png;base64,{TINY_PNG_B64}"


def test_mcp_lifecycle_and_bidirectional_loop(tmp_path: Path):
    mcp = DraftCastMCPServer(
        default_session_dir=tmp_path / "mcp_sess",
        default_port=0,
        default_pack="cs-networks",
    )

    try:
        # 1. Initialize handshake
        init_res = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test"}},
            }
        )
        assert init_res["result"]["serverInfo"]["name"] == "draftcast"
        assert init_res["result"]["protocolVersion"] == "2025-03-26"

        # 2. List tools
        tools_res = mcp.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tool_names = {t["name"] for t in tools_res["result"]["tools"]}
        assert {
            "start_session",
            "list_problems",
            "push_problem",
            "wait_for_submission",
            "get_latest_submission",
            "push_feedback",
            "get_mistake_notebook",
            "export_review_markdown",
        } == tool_names

        # 3. Start session
        start_res = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "start_session", "arguments": {"port": 0}},
            }
        )
        start_data = json.loads(start_res["result"]["content"][0]["text"])
        assert start_data["problem_count"] == 3
        assert "terminal_qr" in start_data
        assert Path(start_data["qr_png_path"]).exists()
        assert Path(start_data["qr_png_path"]).read_bytes().startswith(b"\x89PNG")
        local_url = start_data["local_url"].rstrip("/")

        # 4. Push custom problem
        mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "push_problem",
                    "arguments": {
                        "id": "LIVE-1",
                        "title": "CIDR Subnetting",
                        "body": "Split `192.168.1.0/24` into two equal subnets.",
                        "tags": ["cidr"],
                    },
                },
            }
        )

        # 5. Simulate student submitting from iPad while MCP waits
        def simulate_ipad_submit():
            time.sleep(0.15)
            body = json.dumps(
                {"problem_id": "LIVE-1", "pages": [TINY_DATA_URL], "note": "Done!"}
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{local_url}/api/submit",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                assert resp.status == 200

        t = threading.Thread(target=simulate_ipad_submit)
        t.start()

        wait_res = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "wait_for_submission", "arguments": {"timeout_seconds": 5}},
            }
        )
        t.join(timeout=5)

        content = wait_res["result"]["content"]
        assert len(content) == 2
        ev = json.loads(content[0]["text"])
        assert ev["problem_id"] == "LIVE-1"
        assert content[1]["type"] == "image"
        assert content[1]["mimeType"] == "image/png"

        # 6. Push grading feedback
        fb_res = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "push_feedback",
                    "arguments": {
                        "problem_id": "LIVE-1",
                        "score": "8 / 10",
                        "summary": "Check the broadcast address of subnet 2.",
                        "steps": [{"label": "Prefix", "status": "ok", "detail": "`/25` is correct."}],
                        "mastery": "needs_review",
                    },
                },
            }
        )
        assert json.loads(fb_res["result"]["content"][0]["text"])["ok"] is True

        # 7. Read mistake resource
        res_read = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "resources/read",
                "params": {"uri": "draftcast://session/mistakes"},
            }
        )
        mistakes = json.loads(res_read["result"]["contents"][0]["text"])
        assert len(mistakes) == 1 and mistakes[0]["problem_id"] == "LIVE-1"

        # 8. Export Markdown
        exp_res = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "tools/call",
                "params": {"name": "export_review_markdown", "arguments": {}},
            }
        )
        md_path = Path(json.loads(exp_res["result"]["content"][0]["text"])["markdown_path"])
        assert md_path.exists()
    finally:
        if mcp.http_server is not None:
            mcp.http_server.stop()


def test_mcp_starts_clean_empty_when_no_pack(tmp_path: Path):
    mcp = DraftCastMCPServer(default_session_dir=tmp_path / "empty_sess", default_port=0)
    try:
        res = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "start_session", "arguments": {"port": 0}},
            }
        )
        data = json.loads(res["result"]["content"][0]["text"])
        assert data["problem_count"] == 0
        assert data["problems"] == []
        assert Path(data["qr_png_path"]).exists()
    finally:
        if mcp.http_server is not None:
            mcp.http_server.stop()
