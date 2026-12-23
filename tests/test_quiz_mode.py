"""End-to-end tests for Interactive Concept Quiz Mode (Choice / Judge / Handwritten Blank)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from draftcast.server import DraftCastServer
from draftcast.storage import SessionStore

SAMPLE_QUESTIONS = [
    {
        "id": "q1",
        "type": "choice",
        "points": 2,
        "prompt": "下列关于磁盘缓冲区与 I/O 优化的说法中，**错误**的是（ ）。",
        "options": [
            {"key": "A", "text": "引入磁盘块缓冲区的主要目的是减少磁盘 I/O 次数"},
            {"key": "B", "text": "随机写操作无法使用延迟写（Delayed Write）技术"},
            {"key": "C", "text": "将同一磁盘划分为多个分区不能直接改善磁盘 I/O 性能"},
            {"key": "D", "text": "SPOOLing 系统中打印数据先存放在磁盘的输出井中"},
        ],
    },
    {
        "id": "q2",
        "type": "judge",
        "points": 1,
        "prompt": "键盘和高速网卡都适合采用 DMA 方式进行数据传输。",
    },
    {
        "id": "q3",
        "type": "blank",
        "points": 2,
        "prompt": "用户程序发起磁盘 I/O 请求后，依次经过的四层软件是：",
        "blanks": ["① 第 1 层", "② 第 2 层", "③ 第 3 层", "④ 第 4 层"],
        "canvas_height": 148,
    },
]


def test_storage_quiz_normalization(tmp_path: Path):
    store = SessionStore(tmp_path / "sess", seed_default_pack=False)
    qcard = store.upsert_problem(
        {
            "id": "K3-1",
            "kind": "quiz",
            "title": "模块三零碎知识点检测",
            "body": "单选/判断点选作答，填空直接手写。",
            "questions": SAMPLE_QUESTIONS,
        }
    )
    assert qcard["kind"] == "quiz"
    assert len(qcard["questions"]) == 3
    assert qcard["questions"][0]["options"][1]["key"] == "B"
    assert qcard["questions"][2]["blanks"][0] == "① 第 1 层"

    # Re-upserting identical quiz preserves revision
    again = store.upsert_problem(
        {
            "id": "K3-1",
            "kind": "quiz",
            "title": "模块三零碎知识点检测",
            "body": "单选/判断点选作答，填空直接手写。",
            "questions": SAMPLE_QUESTIONS,
        }
    )
    assert again["revision"] == qcard["revision"]

    with pytest.raises(ValueError, match="question type"):
        store.upsert_problem(
            {
                "id": "BADQ",
                "kind": "quiz",
                "title": "Bad",
                "questions": [{"id": "x1", "type": "essay", "prompt": "?"}],
            }
        )


def test_browser_quiz_choice_judge_and_handwritten_blank(tmp_path: Path):
    playwright = pytest.importorskip("playwright.sync_api")

    store = SessionStore(tmp_path / "sess", seed_default_pack=False)
    store.upsert_problem(
        {
            "id": "K3-1",
            "kind": "quiz",
            "level": "模块三 · 小题检测",
            "title": "模块三零碎知识点专项检测",
            "subtitle": "选择与判断直接点选，填空题用 Apple Pencil 在格子内手写",
            "body": "覆盖 I/O 四层、DMA、延迟写、SPOOLing 与控制器寄存器。",
            "points": 5,
            "tags": ["quiz", "io-concepts"],
            "questions": SAMPLE_QUESTIONS,
        },
        select_now=True,
    )
    store.upsert_problem(
        {
            "id": "Q3-1",
            "kind": "problem",
            "title": "计算题",
            "body": "求 $1 + 1$。",
        },
        select_now=False,
    )

    srv = DraftCastServer(store, host="127.0.0.1", port=0, token="qdesk", quiet=True)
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

            page.goto(srv.local_url + "&desktop=1")
            page.wait_for_selector("#statusPill.live")
            until("!loadingDraft && isQuizMode === true")

            assert page.locator("#quizStage").is_visible()
            assert not page.locator("#leftPane").is_visible()
            assert not page.locator("#canvasStage").is_visible()
            assert not page.locator("#lectureStage").is_visible()
            assert page.locator(".quiz-item").count() == 3

            # 1. Select option B on Q1
            page.click('.quiz-item[data-qid="q1"] .quiz-opt-btn[data-key="B"]')
            # 2. Select False on Q2
            page.click('.quiz-item[data-qid="q2"] .quiz-judge-btn[data-val="false"]')
            # 3. Handwrite inside blank canvas Q3 using dark blue pen (slot 1)
            page.click('#swatchGroup .swatch[data-slot="1"]')
            blank_canvas = page.locator('canvas.quiz-blank-canvas[data-qid="q3"]')
            blank_canvas.scroll_into_view_if_needed()
            box = blank_canvas.bounding_box()
            assert box["width"] > 500 and box["height"] >= 140
            page.mouse.move(box["x"] + 40, box["y"] + 44)
            page.mouse.down()
            page.mouse.move(box["x"] + 160, box["y"] + 44, steps=8)
            page.mouse.move(box["x"] + 160, box["y"] + 58, steps=4)
            page.mouse.up()
            until("quizState.blanks.q3.strokes.length === 1")
            assert "3 / 3" in page.locator("#quizProgressPill").inner_text()

            snap_dir = os.getenv("DRAFTCAST_SNAPSHOT_DIR")
            if snap_dir:
                Path(snap_dir).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(snap_dir) / "quiz_ui.png"))

            # 4. Reload persists both selected answers AND handwritten blank ink!
            page.reload()
            until("!loadingDraft && isQuizMode === true && quizState.blanks.q3.strokes.length === 1")
            assert page.evaluate("quizState.answers.q1") == "B"
            assert page.evaluate("quizState.answers.q2") == "false"

            # 5. Submit quiz -> structured JSON in note + crisp composite PNG with handwritten ink!
            with page.expect_response("**/api/submit") as resp:
                page.click("#submitBtn")
            assert resp.value.ok, resp.value.text()
            ev = store.get_latest_event()
            assert ev["kind"] == "submission"
            assert ev["note"].startswith("[QUIZ_ANSWERS] ")
            parsed_ans = json.loads(ev["note"].split(" ", 1)[1])
            assert parsed_ans["q1"] == "B"
            assert parsed_ans["q2"] == "false"
            assert parsed_ans["q3"] == "[handwritten:1]"
            assert ev["page_count"] >= 1

            # Verify exported PNG contains both dark prompt text AND blue handwritten ink inside blank box
            stats = page.evaluate(
                """async url => {
                  const img = new Image(); img.src = url; await img.decode();
                  const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
                  const ctx = c.getContext('2d'); ctx.drawImage(img, 0, 0);
                  const d = ctx.getImageData(0, 0, img.width, img.height).data;
                  let dark = 0, blue = 0;
                  for (let i = 0; i < d.length; i += 4) {
                    if (d[i] < 60 && d[i+1] < 60 && d[i+2] < 60) dark++;
                    if (d[i+2] > 180 && d[i] < 80) blue++;
                  }
                  return { width: img.width, height: img.height, dark, blue };
                }""",
                ev["page_urls"][0],
            )
            assert stats["width"] >= 800
            assert stats["dark"] > 2000, stats
            assert stats["blue"] > 500, stats

            if snap_dir:
                (Path(snap_dir) / "quiz_export.png").write_bytes(
                    Path(ev["pages"][0]).read_bytes()
                )

            # 6. Push grading feedback -> renders below quiz
            store.push_feedback(
                "K3-1",
                "5 / 5",
                "全对！",
                steps=[{"label": "第 1 题", "status": "ok", "detail": "B 正确"}],
                mastery="mastered",
                submission_id=ev["event_id"],
            )
            srv.broadcast_state("feedback")
            until("document.querySelector('#quizFeedbackCard').style.display === 'block'")

            # 7. Switch to split-screen problem Q3-1 cleanly
            page.select_option("#problemSelect", "Q3-1")
            until("!loadingDraft && isQuizMode === false")
            assert page.locator("#leftPane").is_visible()
            assert page.locator("#canvasStage").is_visible()

            assert not errors, errors
            browser.close()
    finally:
        srv.stop()
