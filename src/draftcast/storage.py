"""Local-first session storage, problem packs, PNG stitching, and mistake notebook."""

from __future__ import annotations

import base64
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def stitch_pages_vertically(paths: List[Path], out_path: Path) -> Path:
    """Stack multiple canvas page PNGs vertically if Pillow is installed."""
    if len(paths) <= 1:
        return paths[0]
    try:
        from PIL import Image

        imgs = [Image.open(p).convert("RGB") for p in paths]
        width = max(im.width for im in imgs)
        gap = 18
        total_h = sum(im.height for im in imgs) + gap * (len(imgs) - 1)
        canvas = Image.new("RGB", (width, total_h), (226, 232, 240))
        y = 0
        for im in imgs:
            x = (width - im.width) // 2
            canvas.paste(im, (x, y))
            y += im.height + gap
        canvas.save(out_path, "PNG", optimize=True)
        return out_path
    except Exception:
        return paths[0]


def find_builtin_packs_dir() -> Optional[Path]:
    """Locate bundled demo problem packs whether running from repo or installed wheel."""
    candidates = [
        Path(__file__).resolve().parent / "packs",
        Path(__file__).resolve().parents[2] / "packs",
        Path.cwd() / "packs",
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return None


def list_builtin_packs() -> List[Dict[str, str]]:
    packs_dir = find_builtin_packs_dir()
    if not packs_dir:
        return []
    result: List[Dict[str, str]] = []
    for p in sorted(packs_dir.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                title = data.get("title", p.stem)
                desc = data.get("description", "")
                count = len(data.get("problems", []))
            else:
                title = p.stem
                desc = ""
                count = len(data)
            result.append(
                {
                    "name": p.stem,
                    "title": str(title),
                    "description": str(desc),
                    "count": str(count),
                    "path": str(p),
                }
            )
        except Exception:
            continue
    return result


def load_pack_problems(pack_ref: str) -> List[Dict[str, Any]]:
    """Load problems from a file path or built-in pack name (e.g. ``cs-networks``)."""
    path = Path(pack_ref).expanduser()
    if not path.exists():
        packs_dir = find_builtin_packs_dir()
        if packs_dir:
            candidate = packs_dir / (
                pack_ref if pack_ref.endswith(".json") else f"{pack_ref}.json"
            )
            if candidate.exists():
                path = candidate
    if not path.exists():
        raise FileNotFoundError(f"Problem pack not found: {pack_ref}")

    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw["problems"] if isinstance(raw, dict) and "problems" in raw else raw
    if not isinstance(items, list):
        raise ValueError(f"Invalid pack format in {path}")
    return [_normalize_problem(item, idx + 1) for idx, item in enumerate(items)]


def _normalize_problem(item: Dict[str, Any], index: int = 1) -> Dict[str, Any]:
    pid = str(item.get("id") or f"P{index}").strip()
    return {
        "id": pid,
        "title": str(item.get("title") or f"Problem {pid}"),
        "level": str(item.get("level") or ""),
        "subtitle": str(item.get("subtitle") or ""),
        "body": str(item.get("body") or ""),
        "hint": str(item.get("hint") or ""),
        "tags": [str(t) for t in (item.get("tags") or [])],
        "points": item.get("points"),
        "diagram_svg": str(item.get("diagram_svg") or ""),
    }


class SessionStore:
    """Thread-safe local session store for a DraftCast study session."""

    def __init__(
        self,
        session_dir: Path,
        pack: Optional[str] = None,
        seed_default_pack: bool = True,
    ) -> None:
        self.root = Path(session_dir).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.submissions_dir = self.root / "submissions"
        self.submissions_dir.mkdir(exist_ok=True)

        self.problems_path = self.root / "problems.json"
        self.state_path = self.root / "state.json"
        self.history_path = self.root / "history.json"
        self.latest_event_path = self.root / "latest_event.json"

        self._lock = threading.RLock()
        self._event_cond = threading.Condition(self._lock)

        if pack:
            self.load_pack(pack, replace=True)
        elif not self.problems_path.exists():
            if seed_default_pack:
                packs = list_builtin_packs()
                preferred = next((p for p in packs if p["name"] == "cs-networks"), None) or (
                    packs[0] if packs else None
                )
                if preferred:
                    self.load_pack(preferred["path"], replace=True)
                else:
                    _atomic_write_json(self.problems_path, [])
            else:
                _atomic_write_json(self.problems_path, [])

        self._ensure_state()

    def clear_problems(self) -> None:
        with self._lock:
            _atomic_write_json(self.problems_path, [])
            state = self._ensure_state()
            state["current_problem_id"] = ""
            state["force_problem_sync"] = True
            state["status"] = "ready"
            state["feedback"] = None
            self._write_state(state)

    def _ensure_state(self) -> Dict[str, Any]:
        with self._lock:
            if self.state_path.exists():
                try:
                    return json.loads(self.state_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
            probs = self.list_problems()
            state = {
                "version": 1,
                "current_problem_id": probs[0]["id"] if probs else "",
                "force_problem_sync": False,
                "status": "ready",  # ready | submitted | questioning | graded
                "feedback": None,
                "latest_submission": None,
                "mastery": {},  # problem_id -> mastered | needs_review | retry
            }
            _atomic_write_json(self.state_path, state)
            return state

    def _read_state(self) -> Dict[str, Any]:
        with self._lock:
            return self._ensure_state()

    def _write_state(self, state: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            state["version"] = int(state.get("version", 0)) + 1
            _atomic_write_json(self.state_path, state)
            return state

    def _read_history(self) -> List[Dict[str, Any]]:
        with self._lock:
            if self.history_path.exists():
                try:
                    data = json.loads(self.history_path.read_text(encoding="utf-8"))
                    if isinstance(data, list):
                        return data
                except Exception:
                    pass
            return []

    def _append_history(self, entry: Dict[str, Any]) -> None:
        with self._lock:
            hist = self._read_history()
            hist.append(entry)
            _atomic_write_json(self.history_path, hist)

    def load_pack(self, pack_ref: str, replace: bool = True) -> List[Dict[str, Any]]:
        loaded = load_pack_problems(pack_ref)
        with self._lock:
            if replace:
                probs = loaded
            else:
                existing = {p["id"]: p for p in self.list_problems()}
                for p in loaded:
                    existing[p["id"]] = p
                probs = list(existing.values())
            _atomic_write_json(self.problems_path, probs)
            state = self._ensure_state()
            if probs and (replace or not state.get("current_problem_id")):
                state["current_problem_id"] = probs[0]["id"]
                state["force_problem_sync"] = True
                state["status"] = "ready"
                self._write_state(state)
            return probs

    def list_problems(self) -> List[Dict[str, Any]]:
        with self._lock:
            if not self.problems_path.exists():
                return []
            try:
                data = json.loads(self.problems_path.read_text(encoding="utf-8"))
                return data if isinstance(data, list) else []
            except Exception:
                return []

    def get_problem(self, problem_id: str) -> Optional[Dict[str, Any]]:
        for p in self.list_problems():
            if p.get("id") == problem_id:
                return p
        return None

    def upsert_problem(
        self,
        problem: Dict[str, Any],
        select_now: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            probs = self.list_problems()
            norm = _normalize_problem(problem, len(probs) + 1)
            replaced = False
            for idx, existing in enumerate(probs):
                if existing.get("id") == norm["id"]:
                    probs[idx] = norm
                    replaced = True
                    break
            if not replaced:
                probs.append(norm)
            _atomic_write_json(self.problems_path, probs)

            if select_now:
                state = self._ensure_state()
                state["current_problem_id"] = norm["id"]
                state["force_problem_sync"] = True
                state["status"] = "ready"
                self._write_state(state)
            return norm

    def select_problem(self, problem_id: str) -> Dict[str, Any]:
        with self._lock:
            state = self._ensure_state()
            state["current_problem_id"] = problem_id
            state["force_problem_sync"] = False
            fb = state.get("feedback")
            if fb and fb.get("problem_id") != problem_id:
                state["status"] = "ready"
            return self._write_state(state)

    def record_submission(
        self,
        problem_id: str,
        pages: List[str],
        note: str = "",
        problem_title: str = "",
    ) -> Dict[str, Any]:
        if not pages:
            raise ValueError("Submission must contain at least one canvas page")

        ts = time.strftime("%Y%m%d_%H%M%S")
        ms = int((time.time() % 1) * 1000)
        safe_pid = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in problem_id) or "item"
        event_id = f"{ts}_{ms:03d}_{safe_pid}"

        saved_paths: List[Path] = []
        for idx, data_url in enumerate(pages, 1):
            if "," in data_url:
                header, b64 = data_url.split(",", 1)
            else:
                header, b64 = "", data_url
            ext = ".jpg" if ("jpeg" in header or "jpg" in header) else ".png"
            out_file = self.submissions_dir / f"sub_{event_id}_p{idx}{ext}"
            out_file.write_bytes(base64.b64decode(b64))
            saved_paths.append(out_file)

        combined = stitch_pages_vertically(
            saved_paths, self.submissions_dir / f"sub_{event_id}_combined.png"
        )

        if not problem_title:
            prob = self.get_problem(problem_id)
            if prob:
                problem_title = prob.get("title", "")

        event_meta = {
            "event_id": event_id,
            "kind": "submission",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "problem_id": problem_id,
            "problem_title": problem_title,
            "note": note.strip(),
            "page_count": len(saved_paths),
            "pages": [str(p) for p in saved_paths],
            "page_urls": [f"/submissions/{p.name}" for p in saved_paths],
            "combined_path": str(combined),
            "combined_url": f"/submissions/{combined.name}",
        }

        with self._lock:
            state = self._ensure_state()
            state["current_problem_id"] = problem_id
            state["force_problem_sync"] = False
            state["status"] = "submitted"
            state["latest_submission"] = event_meta
            self._write_state(state)
            _atomic_write_json(self.latest_event_path, event_meta)
            self._append_history(event_meta)
            self._event_cond.notify_all()
        return event_meta

    def record_question(self, problem_id: str, question: str) -> Dict[str, Any]:
        q_text = question.strip()
        if not q_text:
            raise ValueError("Question text cannot be empty")
        ts = time.strftime("%Y%m%d_%H%M%S")
        ms = int((time.time() % 1) * 1000)
        safe_pid = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in problem_id) or "item"
        event_id = f"{ts}_{ms:03d}_{safe_pid}_q"
        prob = self.get_problem(problem_id)

        with self._lock:
            state = self._ensure_state()
            last_sub = state.get("latest_submission")
            event_meta = {
                "event_id": event_id,
                "kind": "question",
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "problem_id": problem_id,
                "problem_title": prob.get("title", "") if prob else "",
                "question": q_text,
                "note": q_text,
                "combined_path": last_sub.get("combined_path", "") if last_sub else "",
                "combined_url": last_sub.get("combined_url", "") if last_sub else "",
            }
            state["current_problem_id"] = problem_id
            state["status"] = "questioning"
            self._write_state(state)
            _atomic_write_json(self.latest_event_path, event_meta)
            self._append_history(event_meta)
            self._event_cond.notify_all()
        return event_meta

    def push_feedback(
        self,
        problem_id: str,
        score: str,
        summary: str,
        steps: Optional[List[Dict[str, str]]] = None,
        mastery: str = "needs_review",
        next_problem_id: str = "",
    ) -> Dict[str, Any]:
        if mastery not in ("mastered", "needs_review", "retry"):
            mastery = "needs_review"

        norm_steps: List[Dict[str, str]] = []
        for s in steps or []:
            norm_steps.append(
                {
                    "label": str(s.get("label") or ""),
                    "status": str(s.get("status") or "info"),  # ok | wrong | warn | info
                    "detail": str(s.get("detail") or ""),
                }
            )

        with self._lock:
            state = self._ensure_state()
            last_sub = state.get("latest_submission")
            sub_url = ""
            sub_path = ""
            if last_sub and last_sub.get("problem_id") == problem_id:
                sub_url = last_sub.get("combined_url", "")
                sub_path = last_sub.get("combined_path", "")

            fb = {
                "id": f"fb_{int(time.time() * 1000)}",
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "problem_id": problem_id,
                "score": str(score),
                "mastery": mastery,
                "summary": str(summary),
                "steps": norm_steps,
                "submission_url": sub_url,
                "submission_path": sub_path,
            }
            state["status"] = "graded"
            state["feedback"] = fb
            mastery_map = dict(state.get("mastery") or {})
            mastery_map[problem_id] = mastery
            state["mastery"] = mastery_map
            if next_problem_id:
                state["current_problem_id"] = next_problem_id
                state["force_problem_sync"] = True
            else:
                state["force_problem_sync"] = False
            self._write_state(state)
            self._append_history({"kind": "feedback", **fb})
        return fb

    def get_latest_event(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self.latest_event_path.exists():
                return None
            try:
                return json.loads(self.latest_event_path.read_text(encoding="utf-8"))
            except Exception:
                return None

    def wait_for_event(
        self,
        after_event_id: Optional[str] = None,
        timeout_seconds: float = 300.0,
    ) -> Optional[Dict[str, Any]]:
        """Block until a new iPad submission or follow-up question arrives."""
        deadline = time.monotonic() + timeout_seconds
        with self._lock:
            if after_event_id is None:
                cur = self.get_latest_event()
                after_event_id = cur["event_id"] if cur else ""

            while True:
                cur = self.get_latest_event()
                if cur and cur.get("event_id") != after_event_id:
                    return cur
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                # Also wake periodically in case another process updated the file on disk
                self._event_cond.wait(timeout=min(0.6, remaining))

    def get_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            state = self._ensure_state()
            probs = self.list_problems()
            hist = self._read_history()
            return {
                **state,
                "problems": probs,
                "history_count": len(hist),
                "mistakes": self.get_mistake_notebook(),
            }

    def get_mistake_notebook(self) -> List[Dict[str, Any]]:
        """Return problems that are not yet mastered, paired with latest work & critique."""
        with self._lock:
            state = self._ensure_state()
            mastery_map = state.get("mastery") or {}
            hist = self._read_history()
            probs_by_id = {p["id"]: p for p in self.list_problems()}

            latest_fb_by_pid: Dict[str, Dict[str, Any]] = {}
            latest_sub_by_pid: Dict[str, Dict[str, Any]] = {}
            for item in hist:
                pid = item.get("problem_id")
                if not pid:
                    continue
                if item.get("kind") == "feedback":
                    latest_fb_by_pid[pid] = item
                elif item.get("kind") == "submission":
                    latest_sub_by_pid[pid] = item

            mistakes: List[Dict[str, Any]] = []
            for pid, status in mastery_map.items():
                if status == "mastered":
                    continue
                prob = probs_by_id.get(pid, {"id": pid, "title": pid, "tags": []})
                fb = latest_fb_by_pid.get(pid, {})
                sub = latest_sub_by_pid.get(pid, {})
                mistakes.append(
                    {
                        "problem_id": pid,
                        "title": prob.get("title", pid),
                        "tags": prob.get("tags", []),
                        "mastery": status,
                        "score": fb.get("score", ""),
                        "summary": fb.get("summary", ""),
                        "steps": fb.get("steps", []),
                        "submission_url": sub.get("combined_url", ""),
                        "submission_path": sub.get("combined_path", ""),
                        "timestamp": fb.get("timestamp") or sub.get("timestamp", ""),
                    }
                )
            return mistakes

    def export_review_markdown(self, output_path: Optional[Path] = None) -> Path:
        """Export full study session + embedded Apple Pencil scans to Markdown."""
        out = Path(output_path).expanduser().resolve() if output_path else (self.root / "review_notebook.md")
        with self._lock:
            probs = {p["id"]: p for p in self.list_problems()}
            state = self._ensure_state()
            mastery_map = state.get("mastery") or {}
            hist = self._read_history()

        lines: List[str] = [
            "# DraftCast Study & Mistake Review Notebook",
            "",
            f"- Generated: `{time.strftime('%Y-%m-%d %H:%M:%S')}`",
            f"- Session Directory: `{self.root}`",
            f"- Problems Tracked: **{len(probs)}** | Mastered: **{sum(1 for v in mastery_map.values() if v == 'mastered')}** | Needs Review: **{sum(1 for v in mastery_map.values() if v != 'mastered')}**",
            "",
            "---",
            "",
        ]

        # Group history by problem
        by_pid: Dict[str, List[Dict[str, Any]]] = {}
        order: List[str] = []
        for entry in hist:
            pid = entry.get("problem_id", "")
            if not pid:
                continue
            if pid not in by_pid:
                by_pid[pid] = []
                order.append(pid)
            by_pid[pid].append(entry)

        if not order:
            lines.append("_No submissions recorded yet._\n")
        else:
            for pid in order:
                prob = probs.get(pid, {"id": pid, "title": pid, "body": ""})
                m_status = mastery_map.get(pid, "in_progress")
                badge = {"mastered": "✅ Mastered", "needs_review": "⚠️ Needs Review", "retry": "❌ Retry"}.get(
                    m_status, "📝 Attempted"
                )
                lines.append(f"## [{pid}] {prob.get('title', pid)} — {badge}")
                if prob.get("tags"):
                    lines.append(f"**Tags:** `{'`, `'.join(prob['tags'])}`")
                lines.append("")
                if prob.get("body"):
                    lines.append("### Problem")
                    lines.append("")
                    lines.append(prob["body"])
                    lines.append("")

                for ev in by_pid[pid]:
                    kind = ev.get("kind")
                    if kind == "submission":
                        lines.append(f"### Handwritten Attempt ({ev.get('timestamp', '')})")
                        if ev.get("note"):
                            lines.append(f"> Student note: {ev['note']}")
                        cpath = ev.get("combined_path")
                        if cpath and Path(cpath).exists():
                            try:
                                rel = os.path.relpath(cpath, out.parent)
                            except ValueError:
                                rel = cpath
                            lines.append(f"![Handwriting {pid}]({rel})")
                        lines.append("")
                    elif kind == "question":
                        lines.append(f"**Follow-up Question ({ev.get('timestamp', '')}):** {ev.get('question', '')}")
                        lines.append("")
                    elif kind == "feedback":
                        lines.append(f"### AI Grading — Score: **{ev.get('score', 'N/A')}**")
                        lines.append("")
                        if ev.get("summary"):
                            lines.append(ev["summary"])
                            lines.append("")
                        for step in ev.get("steps") or []:
                            icon = {"ok": "✅", "wrong": "❌", "warn": "⚠️"}.get(step.get("status", ""), "•")
                            lines.append(f"- {icon} **{step.get('label', '')}**: {step.get('detail', '')}")
                        lines.append("")
                lines.append("---\n")

        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines), encoding="utf-8")
        return out
