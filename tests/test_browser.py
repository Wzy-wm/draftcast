"""Run with Playwright and Chromium; optionally set DRAFTCAST_CHROME."""

import os
import time
from urllib.parse import urlsplit

import pytest

from draftcast.server import DraftCastServer
from draftcast.storage import SessionStore

playwright = pytest.importorskip("playwright.sync_api")


def test_browser_ink_sync_and_recovery(tmp_path):
    store = SessionStore(tmp_path, pack="calculus")
    srv = DraftCastServer(store, host="127.0.0.1", port=0, token="desktop", quiet=True)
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

            page.goto(srv.pairing_url)
            assert not urlsplit(page.url).query
            page.wait_for_selector("#problemBody .katex")
            page.wait_for_selector("#statusPill.live")
            until("!loadingDraft")
            page.click("#togglePanelBtn")
            until("document.querySelector('#pad').clientWidth>1100")
            page.click('[data-paper="grid"]')
            pad = page.locator("#pad")
            box = pad.bounding_box()
            x = box["x"] + box["width"] - 30
            y = box["y"] + 50
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x, y + 55, steps=10)
            page.mouse.up()
            page.click("#togglePanelBtn")
            until("document.querySelector('#pad').clientWidth<900")
            page.click("#clearBtn")
            page.click("#undoBtn")
            page.reload()
            until("!loadingDraft && pages[0].strokes.length===1")
            assert page.evaluate("pages[0].paper") == "grid"
            page.set_viewport_size({"width": 768, "height": 1024})
            page.click("#addPageBtn")
            pad.click(position={"x": 50, "y": 50})
            with page.expect_response("**/api/submit") as response:
                page.click("#submitBtn")
            assert response.value.ok, response.value.text()
            event = store.get_latest_event()
            assert event["page_count"] == 2
            # Decode actual export, verify ink near the right edge rather than just a file header.
            assert page.evaluate(
                """async url=>{
              const img=new Image(); img.src=url; await img.decode();
              const canvas=document.createElement('canvas');canvas.width=img.width;canvas.height=img.height;
              const c=canvas.getContext('2d'); c.drawImage(img,0,0);
              const pixels=c.getImageData(img.width-80,0,80,img.height).data;
              return img.width>1800 && pixels.some((v,i)=>i%4===0 && v<80);
            }""",
                event["page_urls"][0],
            )
            store.push_feedback(
                "CALC-1", "7/10", "Try again", submission_id=event["event_id"]
            )
            srv.broadcast_state("feedback")
            until("document.querySelectorAll('#fbSubImages img').length===2")
            page.click("#mistakesBtn")
            page.click(".jump-btn")
            with page.expect_response("**/api/submit") as reply:
                page.click("#askBtn")
            assert reply.value.ok
            assert store.get_latest_event()["kind"] == "question"
            store.upsert_problem(
                {"id": "新题", "title": "Next", "body": "next"}, select_now=False
            )
            srv.broadcast_state("problem_pushed")
            until("document.querySelector('#problemSelect').options.length===4")
            assert page.input_value("#problemSelect") == "CALC-1"
            box = pad.bounding_box()
            page.mouse.move(box["x"] + 40, box["y"] + 30)
            page.mouse.down()
            store.upsert_problem({"id": "新题", "title": "Next", "body": "next"})
            srv.broadcast_state("problem_pushed")
            until("activeProblemId==='新题' && !loadingDraft")
            page.mouse.up()
            assert page.evaluate("pages[0].strokes.length") == 0
            store.clear_problems()
            srv.broadcast_state("cleared")
            until("activeProblemId==='__scratch__' && !loadingDraft")
            assert page.evaluate("pages.length===1 && pages[0].strokes.length===0")
            pad.click(position={"x": 25, "y": 25})
            page.reload()
            until("!loadingDraft && pages[0].strokes.length===1")
            assert not errors
            browser.close()
    finally:
        srv.stop()
