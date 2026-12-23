"""Tests for Fullscreen Lecture Direct-Annotation Mode (storage, MCP, CLI, browser)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from draftcast.cli import build_parser
from draftcast.mcp_server import DraftCastMCPServer
from draftcast.server import DraftCastServer
from draftcast.storage import SessionStore

SAMPLE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 160" width="640" height="160">
  <rect x="8" y="8" width="624" height="144" rx="12" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>
  <rect x="36" y="46" width="160" height="64" rx="8" fill="#dbeafe" stroke="#1d4ed8" stroke-width="2"/>
  <text x="116" y="83" text-anchor="middle" font-size="16" font-weight="700" fill="#1e3a8a">逻辑地址 (p, d)</text>
  <line x1="196" y1="78" x2="270" y2="78" stroke="#1d4ed8" stroke-width="2.5"/>
  <rect x="270" y="46" width="150" height="64" rx="8" fill="#fef9c3" stroke="#ca8a04" stroke-width="2"/>
  <text x="345" y="83" text-anchor="middle" font-size="16" font-weight="700" fill="#854d0e">页表查框号 f</text>
  <line x1="420" y1="78" x2="480" y2="78" stroke="#15803d" stroke-width="2.5"/>
  <rect x="480" y="46" width="130" height="64" rx="8" fill="#dcfce7" stroke="#15803d" stroke-width="2"/>
  <text x="545" y="83" text-anchor="middle" font-size="16" font-weight="700" fill="#166534">物理地址 (f, d)</text>
</svg>"""

SAMPLE_LECTURE_BODY = """## 1. 为什么需要分页地址变换？

分页把进程切为固定大小的**页 (Page)**，把物理内存切为同样大小的**页框 (Frame)**。

$$\\text{页号 } p = \\left\\lfloor \\frac{A}{4096} \\right\\rfloor, \\quad \\text{页内偏移 } d = A \\bmod 4096$$

### 关键参数速查表

| 概念 | 物理含义 | 32位系统典型值 |
| --- | --- | :---: |
| 页大小 | 切分粒度 | `4 KB` ($2^{12}$ B) |
| 页内偏移位数 | 定位页内字节 | `12 bit` |
| 页表项 (PTE) | 存放框号与有效位 | `4 B` |

> **核心结论**：页内偏移 $d$ 在地址变换前后**绝对不变**，变的只是把逻辑页号 $p$ 查表替换成物理框号 $f$。

```text
逻辑地址 A = 0x000021A0 (页大小 4KB = 0x1000)
  -> p = 2, d = 0x1A0
  -> 查页表得 f = 7
  -> 物理地址 = 0x000071A0
```
"""


def test_storage_and_mcp_lecture_kind(tmp_path: Path):
    store = SessionStore(tmp_path / "sess", seed_default_pack=False)
    lec = store.upsert_problem(
        {
            "id": "L2-1",
            "kind": "lecture",
            "title": "分页地址变换",
            "body": SAMPLE_LECTURE_BODY,
            "tags": ["paging"],
            "diagram_svg": SAMPLE_SVG,
        }
    )
    assert lec["kind"] == "lecture"

    # Identical upsert keeps revision stable
    lec_again = store.upsert_problem(
        {
            "id": "L2-1",
            "kind": "lecture",
            "title": "分页地址变换",
            "body": SAMPLE_LECTURE_BODY,
            "tags": ["paging"],
            "diagram_svg": SAMPLE_SVG,
        }
    )
    assert lec_again["revision"] == lec["revision"]

    # Default kind is problem
    prob = store.upsert_problem({"id": "Q2-1", "title": "Drill", "body": "Compute $p, d$."})
    assert prob["kind"] == "problem"

    with pytest.raises(ValueError, match="kind"):
        store.upsert_problem({"id": "BAD", "kind": "video", "title": "Bad", "body": "x"})

    # CLI parser accepts --kind lecture
    parser = build_parser()
    parsed = parser.parse_args(["push-problem", "--id", "L1", "--kind", "lecture", "--title", "T", "--body", "B"])
    assert parsed.kind == "lecture"

    # MCP push_problem accepts kind="lecture"
    mcp = DraftCastMCPServer(tmp_path / "mcp_sess", default_port=0)
    try:
        res = mcp.call_tool(
            "push_problem",
            {"id": "L1-1", "kind": "lecture", "title": "Disk CHS", "body": "Seek + Rot + Xfer"},
        )
        assert not res.get("isError")
        payload = json.loads(res["content"][0]["text"])
        assert payload["problem"]["kind"] == "lecture"
    finally:
        if mcp.http_server:
            mcp.http_server.stop()


def test_paired_device_cookie_persists_across_server_restart(tmp_path: Path):
    from http.cookiejar import CookieJar
    from urllib.error import HTTPError
    from urllib.request import HTTPCookieProcessor, build_opener

    sess_dir = tmp_path / "persist_sess"
    store1 = SessionStore(sess_dir, seed_default_pack=False)
    srv1 = DraftCastServer(store1, host="127.0.0.1", port=0, token="same-secret", quiet=True)
    srv1.start_background()
    port = srv1.actual_port
    client = build_opener(HTTPCookieProcessor(CookieJar()))
    try:
        with client.open(srv1.pairing_url, timeout=3) as r:
            assert r.status == 200
        with client.open(f"http://127.0.0.1:{port}/api/state", timeout=3) as r:
            assert r.status == 200
    finally:
        srv1.stop()

    # Restart on the same port with the same token -> existing cookie stays valid without re-scanning!
    store2 = SessionStore(sess_dir, seed_default_pack=False)
    srv2 = DraftCastServer(store2, host="127.0.0.1", port=port, token="same-secret", quiet=True)
    srv2.start_background()
    try:
        with client.open(f"http://127.0.0.1:{port}/api/state", timeout=3) as r:
            assert r.status == 200
    finally:
        srv2.stop()

    # Restart with a rotated token -> old device cookie is rejected!
    srv3 = DraftCastServer(SessionStore(sess_dir, seed_default_pack=False), host="127.0.0.1", port=port, token="rotated-secret", quiet=True)
    srv3.start_background()
    try:
        with pytest.raises(HTTPError) as exc:
            client.open(f"http://127.0.0.1:{port}/api/state", timeout=3)
        assert exc.value.code == 401
    finally:
        srv3.stop()


def test_browser_fullscreen_lecture_annotation_and_composite_export(tmp_path: Path):
    playwright = pytest.importorskip("playwright.sync_api")

    store = SessionStore(tmp_path / "sess", seed_default_pack=False)
    store.upsert_problem(
        {
            "id": "L2-1",
            "kind": "lecture",
            "level": "模块二 · 精讲 1/3",
            "title": "分页与物理地址变换",
            "subtitle": "从逻辑地址拆分 (p, d) 到页表查框号 f 的完整硬件链路",
            "body": SAMPLE_LECTURE_BODY,
            "hint": "记住 $2^{10}=1\\text{KB}, 2^{12}=4\\text{KB}$。",
            "tags": ["lecture", "paging"],
            "diagram_svg": SAMPLE_SVG,
        },
        select_now=True,
    )
    store.upsert_problem(
        {
            "id": "Q2-1",
            "kind": "problem",
            "level": "微练题",
            "title": "地址拆分手算",
            "body": "页大小 $4\\text{KB}$，逻辑地址 $A = 9000$，求页号 $p$ 与偏移 $d$。",
            "tags": ["paging"],
        },
        select_now=False,
    )
    store.upsert_problem(
        {
            "id": "L2-2",
            "kind": "lecture",
            "title": "快表 TLB 与有效访问时间",
            "body": "TLB 命中时只需一次快表 + 一次主存访问。",
            "tags": ["tlb"],
        },
        select_now=False,
    )

    srv = DraftCastServer(store, host="127.0.0.1", port=0, token="desk", quiet=True)
    srv.start_background()
    try:
        with playwright.sync_playwright() as api:
            browser = api.chromium.launch(executable_path=os.getenv("DRAFTCAST_CHROME"))
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on(
                "response",
                lambda res: errors.append(res.url) if res.status >= 400 else None,
            )
            page.set_default_timeout(6000)

            def until(condition):
                end = time.monotonic() + 6
                while not page.evaluate(condition):
                    assert time.monotonic() < end, (condition, errors)
                    page.wait_for_timeout(40)

            # Open desktop mode so mouse draws directly
            page.goto(srv.local_url + "&desktop=1")
            page.wait_for_selector("#statusPill.live")
            until("!loadingDraft && isLectureMode === true")

            # 1. Fullscreen lecture layout assertions
            assert page.evaluate("document.querySelector('#workspace').classList.contains('lecture-mode')")
            assert not page.locator("#leftPane").is_visible()
            assert not page.locator("#togglePanelBtn").is_visible()
            assert page.locator("#lectureStage").is_visible()
            assert page.locator("#lectureBody table th").count() == 3
            assert page.locator("#lectureBody .katex").count() >= 1
            assert page.locator("#lectureDiagram img").is_visible()
            # Ordered list numbering survives across display math blocks (<ol start="3">)
            assert page.evaluate(
                'renderMathText("1. First\\n2. Second\\n$$x=1$$\\n3. Third").includes(\'<ol start="3">\')'
            )

            wrap_height_before = page.evaluate("document.querySelector('#lectureAnnotateWrap').clientHeight")
            assert wrap_height_before > 300

            # 2. Switch to red pen (slot 2) & draw a circle on the lecture
            page.click('#swatchGroup .swatch[data-slot="2"]')
            ink_box = page.locator("#lectureInk").bounding_box()
            assert ink_box["width"] > 700
            cx = ink_box["x"] + 260
            cy = ink_box["y"] + 240
            page.mouse.move(cx - 50, cy)
            page.mouse.down()
            page.mouse.move(cx, cy - 30, steps=6)
            page.mouse.move(cx + 55, cy, steps=6)
            page.mouse.move(cx, cy + 30, steps=6)
            page.mouse.move(cx - 50, cy, steps=6)
            page.mouse.up()
            until("pages[0].strokes.length === 1")

            # 3. Also add a yellow highlighter stroke over text
            page.click('[data-tool="highlighter"]')
            page.mouse.move(ink_box["x"] + 80, ink_box["y"] + 160)
            page.mouse.down()
            page.mouse.move(ink_box["x"] + 380, ink_box["y"] + 160, steps=10)
            page.mouse.up()
            until("pages[0].strokes.length === 2")

            # 4. Scroll-only mode ignores accidental mouse clicks on #lectureInk
            page.click('[data-lecture-mode="scroll"]')
            assert page.evaluate("document.querySelector('#lectureScroll').classList.contains('scroll-only')")
            page.click('[data-lecture-mode="annotate"]')

            snap_dir = os.getenv("DRAFTCAST_SNAPSHOT_DIR")
            # 4.5 Dedicated "Circle & Ask" (lasso) pen tool -> pops floating confirmation beside selection!
            page.click('[data-tool="lasso"]')
            lx = ink_box["x"] + 210
            ly = ink_box["y"] + 420
            page.mouse.move(lx - 70, ly)
            page.mouse.down()
            page.mouse.move(lx + 70, ly - 24, steps=6)
            page.mouse.move(lx + 70, ly + 24, steps=6)
            page.mouse.move(lx - 70, ly + 24, steps=6)
            page.mouse.move(lx - 70, ly, steps=6)
            page.mouse.up()
            until("lassoStrokes.length === 1")
            assert page.locator("#lassoAskPopover").is_visible()

            if snap_dir:
                Path(snap_dir).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(snap_dir) / "lecture_lasso_popover.png"))

            # Cancel removes lasso without touching saved study notes (still 2 strokes)
            page.click("#lassoCancelBtn")
            until("lassoStrokes.length === 0")
            assert not page.locator("#lassoAskPopover").is_visible()
            assert page.evaluate("pages[0].strokes.length") == 2

            # Circle again, add optional note, and confirm Ask AI via floating popover
            page.mouse.move(lx - 60, ly)
            page.mouse.down()
            page.mouse.move(lx + 60, ly, steps=6)
            page.mouse.move(lx + 60, ly + 28, steps=6)
            page.mouse.move(lx - 60, ly + 28, steps=6)
            page.mouse.up()
            until("lassoStrokes.length === 1")
            page.fill("#lassoNoteInput", "为什么这里是向下取整？")
            with page.expect_response("**/api/submit") as lasso_resp:
                page.click("#lassoConfirmBtn")
            assert lasso_resp.value.ok, lasso_resp.value.text()
            lasso_ev = store.get_latest_event()
            assert lasso_ev["kind"] == "question"
            assert lasso_ev["note"] == "[LECTURE_QUESTION] 为什么这里是向下取整？"
            until("lassoStrokes.length === 0")
            assert not page.locator("#lassoAskPopover").is_visible()
            assert page.evaluate("pages[0].strokes.length") == 2

            if snap_dir:
                (Path(snap_dir) / "lecture_lasso_export.png").write_bytes(
                    Path(lasso_ev["pages"][0]).read_bytes()
                )

            # Switch back to pen before verifying bottom #askBtn fallback
            page.click('[data-tool="pen"]')

            # Optional visual artifact dump when DRAFTCAST_SNAPSHOT_DIR is set
            if snap_dir:
                Path(snap_dir).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(snap_dir) / "lecture_fullscreen_ui.png"))

            # 5. Ask question on lecture -> exports composite PNG containing BOTH lecture text & red ink!
            with page.expect_response("**/api/submit") as ask_resp:
                page.click("#askBtn")
            assert ask_resp.value.ok, ask_resp.value.text()
            ask_ev = store.get_latest_event()
            assert ask_ev["kind"] == "question"
            assert ask_ev["note"] == "[LECTURE_QUESTION]"
            assert ask_ev["page_count"] >= 1

            # Verify exported composite PNG has dark text/diagram pixels AND vivid red circle pixels
            pixel_stats = page.evaluate(
                """async url => {
                  const img = new Image();
                  img.src = url;
                  await img.decode();
                  const c = document.createElement('canvas');
                  c.width = img.width; c.height = img.height;
                  const ctx = c.getContext('2d');
                  ctx.drawImage(img, 0, 0);
                  const d = ctx.getImageData(0, 0, img.width, img.height).data;
                  let dark = 0, red = 0, blue = 0, yellow = 0;
                  for (let i = 0; i < d.length; i += 4) {
                    const r = d[i], g = d[i+1], b = d[i+2];
                    if (r < 60 && g < 60 && b < 60) dark++;
                    if (r > 180 && g < 90 && b < 90) red++;
                    if (b > 170 && r < 100) blue++;
                    if (r > 220 && g > 190 && b < 160) yellow++;
                  }
                  return { width: img.width, height: img.height, dark, red, blue, yellow };
                }""",
                ask_ev["page_urls"][0],
            )
            assert pixel_stats["width"] >= 900
            assert pixel_stats["dark"] > 2000, f"Lecture text missing in composite PNG: {pixel_stats}"
            assert pixel_stats["red"] > 200, f"Red annotation circle missing in composite PNG: {pixel_stats}"
            assert pixel_stats["yellow"] > 500, f"Highlighter stroke missing in composite PNG: {pixel_stats}"

            if snap_dir:
                src_png = Path(ask_ev["pages"][0])
                (Path(snap_dir) / "lecture_composite_export.png").write_bytes(src_png.read_bytes())

            # 6. Push AI reply to lecture -> renders BELOW #lectureAnnotateWrap without shifting its height
            store.push_feedback(
                "L2-1",
                "答疑",
                "页内偏移 $d$ 不变是因为页和页框大小都是 $4\\text{KB}$。",
                steps=[{"label": "关键原因", "status": "ok", "detail": "低 12 位直接照抄到物理地址。"}],
                submission_id=ask_ev["event_id"],
            )
            srv.broadcast_state("feedback")
            until("document.querySelector('#lectureFeedbackCard').style.display === 'block'")
            wrap_height_after = page.evaluate("document.querySelector('#lectureAnnotateWrap').clientHeight")
            assert abs(wrap_height_after - wrap_height_before) <= 2

            # 7. Switch to Problem card Q2-1 -> restores Split-Screen Mode
            page.select_option("#problemSelect", "Q2-1")
            until("!loadingDraft && isLectureMode === false")
            assert page.locator("#leftPane").is_visible()
            assert page.locator("#canvasStage").is_visible()
            assert not page.locator("#lectureStage").is_visible()

            # 8. Switch back to Lecture card L2-1 & reload -> persisted strokes restored!
            page.select_option("#problemSelect", "L2-1")
            until("!loadingDraft && isLectureMode === true && pages[0].strokes.length === 2")
            page.reload()
            until("!loadingDraft && isLectureMode === true && pages[0].strokes.length === 2")

            # 9. Switch to blank Lecture card L2-2 & tap "Done · Next Drill" with 0 strokes -> succeeds!
            page.select_option("#problemSelect", "L2-2")
            until("!loadingDraft && isLectureMode === true && pages[0].strokes.length === 0")
            with page.expect_response("**/api/submit") as done_resp:
                page.click("#submitBtn")
            assert done_resp.value.ok, done_resp.value.text()
            done_ev = store.get_latest_event()
            assert done_ev["kind"] == "submission"
            assert done_ev["note"] == "[LECTURE_DONE]"
            assert done_ev["page_count"] == 1

            assert not errors, errors
            browser.close()
    finally:
        srv.stop()
