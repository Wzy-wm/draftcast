"""Tests for SessionStore, built-in packs, mistake notebook, and Markdown export."""

import base64
from pathlib import Path

from draftcast.storage import SessionStore, list_builtin_packs

# Valid grayscale PNG
TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAB0AAAAdCAAAAABz+DjTAAAAiklEQVR42rVSURbAIAjqBtz/tKxNyFpuf/nRS0mCrPEv2lkUEX3Tt5kZZaw3lFmieAC1K3uj9FKiYN2rM6TrMyqVcOei2TGqL78mRZyhDqUqRJ2WncyucrRzRiXUjM59b7IPZ5Vm8aLwOz/W9larnX0Ki699CjaMaoKaUz0jEaP8V1I0Wk//58+4ALTdbjbiczV5AAAAAElFTkSuQmCC"
)
TINY_DATA_URL = f"data:image/png;base64,{TINY_PNG_B64}"


def test_builtin_packs_load(tmp_path: Path):
    packs = list_builtin_packs()
    names = {p["name"] for p in packs}
    assert {"cs-networks", "calculus", "algorithms"}.issubset(names)

    store = SessionStore(tmp_path / "sess", pack="cs-networks")
    probs = store.list_problems()
    assert len(probs) == 3
    assert probs[0]["id"] == "NET-1"
    assert "<svg" in probs[0]["diagram_svg"]


def test_full_submission_feedback_mistake_and_export(tmp_path: Path):
    store = SessionStore(tmp_path / "sess", pack="calculus")

    # Push dynamic problem
    p = store.upsert_problem(
        {
            "id": "CUSTOM-1",
            "title": "Chain Rule Drill",
            "body": "Differentiate $f(x) = \\sin(x^2)$.",
            "tags": ["chain-rule"],
        },
        select_now=True,
    )
    assert p["id"] == "CUSTOM-1"
    assert store.get_snapshot()["current_problem_id"] == "CUSTOM-1"

    # Multi-page submission
    ev = store.record_submission(
        problem_id="CUSTOM-1",
        pages=[TINY_DATA_URL, TINY_DATA_URL],
        note="Check my inner derivative",
    )
    assert ev["kind"] == "submission"
    assert ev["page_count"] == 2
    assert all(Path(p).is_file() for p in ev["pages"])
    if ev["combined_path"]:
        assert Path(ev["combined_path"]).is_file()
        assert ev["combined_path"] not in ev["pages"]

    # Follow-up question
    q_ev = store.record_question("CUSTOM-1", "Why is there a factor of 2x?")
    assert q_ev["kind"] == "question"
    assert store.get_latest_event()["event_id"] == q_ev["event_id"]

    # Grade as needs_review -> shows up in mistake notebook
    fb = store.push_feedback(
        problem_id="CUSTOM-1",
        score="7 / 10",
        summary="Remember the inner derivative $\\frac{d}{dx}(x^2) = 2x$.",
        steps=[
            {"label": "Outer derivative", "status": "ok", "detail": "$\\cos(x^2)$ is right."},
            {"label": "Inner derivative", "status": "wrong", "detail": "Missed multiplying by $2x$."},
        ],
        mastery="needs_review",
    )
    assert fb["mastery"] == "needs_review"
    mistakes = store.get_mistake_notebook()
    assert len(mistakes) == 1
    assert mistakes[0]["problem_id"] == "CUSTOM-1"

    # Export Markdown notebook
    md_path = store.export_review_markdown(tmp_path / "out.md")
    md_text = md_path.read_text(encoding="utf-8")
    assert "Chain Rule Drill" in md_text
    assert "7 / 10" in md_text
    assert "Missed multiplying by $2x$." in md_text
    assert "![Handwriting CUSTOM-1]" in md_text

    # Mastering removes from mistake notebook
    store.push_feedback("CUSTOM-1", "10 / 10", "Perfect!", mastery="mastered")
    assert store.get_mistake_notebook() == []
