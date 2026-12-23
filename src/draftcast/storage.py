"""Local-first session storage, problem packs, PNG stitching, and mistake notebook."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sqlite3
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from .images import decode_pages, stitch_pages_vertically

FREE = "__scratch__"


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
    problems = [_normalize_problem(item, idx + 1) for idx, item in enumerate(items)]
    if len({p["id"] for p in problems}) != len(problems):
        raise ValueError("Duplicate problem id")
    return problems


def _normalize_questions(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("questions must be a list")
    out: List[Dict[str, Any]] = []
    seen = set()
    for idx, q in enumerate(raw, 1):
        if not isinstance(q, dict):
            raise ValueError("Each question must be an object")
        qid = str(q.get("id") or f"q{idx}").strip()
        if not qid or qid in seen:
            raise ValueError("Invalid or duplicate question id")
        seen.add(qid)
        qtype = str(q.get("type") or "").strip().lower()
        if qtype not in ("choice", "judge", "blank"):
            raise ValueError("question type must be 'choice', 'judge', or 'blank'")
        item: Dict[str, Any] = {
            "id": qid,
            "type": qtype,
            "prompt": str(q.get("prompt") or ""),
            "points": q.get("points"),
        }
        if qtype == "choice":
            opts = q.get("options") or []
            if not isinstance(opts, list) or len(opts) < 2:
                raise ValueError("choice question needs at least 2 options")
            norm_opts = []
            for oidx, opt in enumerate(opts):
                if isinstance(opt, dict):
                    key = str(opt.get("key") or chr(65 + oidx)).strip()
                    text = str(opt.get("text") or "")
                else:
                    key = chr(65 + oidx)
                    text = str(opt)
                norm_opts.append({"key": key, "text": text})
            item["options"] = norm_opts
            item["multi"] = bool(q.get("multi", False))
        elif qtype == "blank":
            blanks = q.get("blanks") or []
            if not isinstance(blanks, list):
                raise ValueError("blanks must be a list of labels")
            item["blanks"] = [str(b) for b in blanks]
            try:
                ch = int(q.get("canvas_height") or 136)
            except (TypeError, ValueError):
                ch = 136
            item["canvas_height"] = max(84, min(420, ch))
        out.append(item)
    return out


def _normalize_problem(item: Dict[str, Any], index: int = 1) -> Dict[str, Any]:
    if not isinstance(item, dict) or not isinstance(item.get("tags", []), list):
        raise ValueError("Expected a problem object and a list of tags")
    pid = str(item.get("id", f"P{index}")).strip()
    if not pid or pid == FREE or len(pid) > 128:
        raise ValueError("Invalid problem id")
    kind = str(item.get("kind") or "problem").strip().lower()
    if kind not in ("problem", "lecture", "quiz"):
        raise ValueError("kind must be 'problem', 'lecture', or 'quiz'")
    questions = _normalize_questions(item.get("questions"))
    return {
        "id": pid,
        "revision": uuid.uuid4().hex,
        "kind": kind,
        "title": str(item.get("title") or f"Problem {pid}"),
        "level": str(item.get("level") or ""),
        "subtitle": str(item.get("subtitle") or ""),
        "body": str(item.get("body") or ""),
        "hint": str(item.get("hint") or ""),
        "tags": [str(t) for t in (item.get("tags") or [])],
        "points": item.get("points"),
        "diagram_svg": str(item.get("diagram_svg") or ""),
        "questions": questions,
    }


def _dump(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False)


class SessionStore:
    """SQLite is authoritative. Legacy JSON files remain untouched after import."""

    def __init__(self, session_dir: Path, pack=None, seed_default_pack=True):
        self.root = Path(session_dir).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.submissions_dir = self.root / "submissions"
        self.submissions_dir.mkdir(exist_ok=True)
        self.database = self.root / "draftcast.sqlite3"
        self.changed = threading.Condition()
        with self._db(write=True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, problems TEXT, state TEXT, cursor INTEGER DEFAULT 0)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS active (id TEXT, version INTEGER)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, session TEXT, id TEXT, kind TEXT, pid TEXT, data TEXT, UNIQUE(session,id))"
            )
            db.execute("CREATE INDEX IF NOT EXISTS event_order ON events(session,seq)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS devices (token TEXT PRIMARY KEY, auth_key TEXT, created_at REAL)"
            )
            initial = not db.execute("SELECT 1 FROM active").fetchone()
            if initial:
                self._import(db, seed_default_pack and not pack)
        if pack:
            self.load_pack(pack)

    @contextmanager
    def _db(self, write=False):
        db = sqlite3.connect(self.database, timeout=10)
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()
        if write:
            with self.changed:
                self.changed.notify_all()

    def _import(self, db, seed):
        def legacy(name, default):
            path = self.root / (name + ".json")
            if not path.exists():
                return default
            try:
                value = json.loads(path.read_text(encoding="utf8"))
                if not isinstance(value, type(default)):
                    raise ValueError("Unexpected JSON structure")
                return value
            except (ValueError, OSError) as exc:
                raise ValueError(
                    f"Restore {path} from backup before importing: {exc}"
                ) from exc

        problems = legacy("problems", [])
        history = legacy("history", [])
        latest = legacy("latest_event", {})
        if latest and not any(
            e.get("event_id") == latest.get("event_id") for e in history
        ):
            history.append(latest)
        if seed and not (self.root / "problems.json").exists():
            problems = load_pack_problems("cs-networks")
        db.execute("INSERT INTO active VALUES('',0)")
        state = self._create(db, problems)
        old = legacy("state", {})
        state.update(
            {k: v for k, v in old.items() if k not in ("session_id", "version")}
        )
        if old:
            state["legacy"] = True
        cursor = 0
        for item in history:
            if item.get("kind") == "submission":
                item["submission_id"] = item["event_id"]
            seq = self._append(db, state, item)
            if item["kind"] == "feedback":
                cursor = seq
                state.setdefault("feedback_by_problem", {})[item["problem_id"]] = item
                state.setdefault("grades", {})[item["problem_id"]] = item
        db.execute(
            "UPDATE sessions SET cursor=? WHERE id=?", (cursor, state["session_id"])
        )
        self._save(db, state)

    def _create(self, db, problems):
        sid = uuid.uuid4().hex
        state = dict(
            session_id=sid,
            current_problem_id=problems[0]["id"] if problems else "",
            force_problem_sync=True,
            status="ready",
            feedback=None,
            latest_submission=None,
            mastery={},
        )
        db.execute(
            "INSERT INTO sessions(id,problems,state) VALUES(?,?,?)",
            (sid, _dump(problems), _dump(state)),
        )
        db.execute("UPDATE active SET id=?,version=version+1", (sid,))
        return state

    def sessions(self):
        with self._db() as db:
            return [
                row[0]
                for row in db.execute("SELECT id FROM sessions ORDER BY rowid DESC")
            ]

    def resume(self, session_id):
        with self._db(True) as db:
            if not db.execute(
                "SELECT 1 FROM sessions WHERE id=?", (session_id,)
            ).fetchone():
                raise ValueError("Unknown session")
            db.execute("UPDATE active SET id=?,version=version+1", (session_id,))

    def _read(self, db):
        sid, ver, meta, probs = db.execute(
            "SELECT a.id,a.version,s.state,s.problems FROM active a JOIN sessions s ON a.id=s.id"
        ).fetchone()
        return dict(json.loads(meta), session_id=sid, version=ver), json.loads(probs)

    def _save(self, db, state, probs=None):
        sid = state["session_id"]
        db.execute("UPDATE sessions SET state=? WHERE id=?", (_dump(state), sid))
        if probs is not None:
            db.execute("UPDATE sessions SET problems=? WHERE id=?", (_dump(probs), sid))
        db.execute("UPDATE active SET version=version+1")
        state["version"] = db.execute("SELECT version FROM active").fetchone()[0]

    def _append(self, db, state, event):
        eid = event.get("event_id") or event.get("id") or uuid.uuid4().hex
        event["session_id"] = state["session_id"]
        return db.execute(
            "INSERT INTO events(session,id,kind,pid,data) VALUES(?,?,?,?,?)",
            (
                state["session_id"],
                eid,
                event["kind"],
                event["problem_id"],
                _dump(event),
            ),
        ).lastrowid

    def _history(self, db):
        return [
            json.loads(r[0])
            for r in db.execute(
                "SELECT data FROM events WHERE session=(SELECT id FROM active) ORDER BY seq"
            )
        ]

    def clear_problems(self):
        with self._db(True) as db:
            self._create(db, [])

    def load_pack(self, pack_ref, replace=True):
        loaded = load_pack_problems(pack_ref)
        with self._db(True) as db:
            if replace:
                self._create(db, loaded)
                return loaded
            state, problems = self._read(db)
            merged = list({p["id"]: p for p in problems + loaded}.values())
            if not state["current_problem_id"] and merged:
                state.update(
                    current_problem_id=merged[0]["id"], force_problem_sync=True
                )
            self._save(db, state, merged)
            return merged

    def list_problems(self):
        with self._db() as db:
            return self._read(db)[1]

    def version(self):
        with self._db() as db:
            return db.execute("SELECT version FROM active").fetchone()[0]

    def add_device(self, device_token: str, server_token: str) -> None:
        auth_key = hashlib.sha256(server_token.encode("utf-8")).hexdigest()
        with self._db(True) as db:
            db.execute(
                "INSERT OR REPLACE INTO devices(token, auth_key, created_at) VALUES(?, ?, ?)",
                (device_token, auth_key, time.time()),
            )

    def has_device(self, device_token: str, server_token: str) -> bool:
        auth_key = hashlib.sha256(server_token.encode("utf-8")).hexdigest()
        with self._db() as db:
            row = db.execute(
                "SELECT 1 FROM devices WHERE token=? AND auth_key=?",
                (device_token, auth_key),
            ).fetchone()
            return bool(row)

    def get_problem(self, problem_id):
        return next((p for p in self.list_problems() if p["id"] == problem_id), None)

    def upsert_problem(self, problem, select_now=True):
        with self._db(True) as db:
            state, probs = self._read(db)
            norm = _normalize_problem(problem, len(probs) + 1)
            pid = norm["id"]
            for idx, old in enumerate(probs):
                if old["id"] == pid:
                    if all(
                        old.get(
                            k,
                            "problem"
                            if k == "kind"
                            else ([] if k == "questions" else None),
                        )
                        == v
                        for k, v in norm.items()
                        if k != "revision"
                    ):
                        norm = old
                    else:
                        state["mastery"].pop(pid, None)
                        state.get("feedback_by_problem", {}).pop(pid, None)
                        state.get("grades", {}).pop(pid, None)
                        if (state["feedback"] or {}).get("problem_id") == pid:
                            state["feedback"] = None
                    probs[idx] = norm
                    break
            else:
                probs.append(norm)
            if select_now or not state["current_problem_id"]:
                state.update(
                    current_problem_id=pid, force_problem_sync=True, status="ready"
                )
            self._save(db, state, probs)
            return norm

    def select_problem(self, problem_id, session_id=None):
        with self._db(True) as db:
            state, probs = self._read(db)
            if session_id and session_id != state["session_id"]:
                raise ValueError("Session changed")
            if problem_id != FREE and not any(p["id"] == problem_id for p in probs):
                raise ValueError("Unknown problem")
            state.update(
                current_problem_id=problem_id, force_problem_sync=True, status="ready"
            )
            self._save(db, state)
            return state

    def image_paths(self, event):
        files = event.get("pages") or [event.get("combined_path")]
        return [self.image_path(p) for p in files if p]

    def image_path(self, path):
        # A backup may have been restored under a different absolute path.
        p = (self.submissions_dir / Path(path).name).resolve()
        if p.parent != self.submissions_dir.resolve() or p.suffix.lower() not in (
            ".png",
            ".jpg",
            ".jpeg",
        ):
            raise ValueError("Invalid submission image")
        return p

    def record_submission(
        self,
        problem_id,
        pages,
        note="",
        problem_title="",
        *,
        kind="submission",
        session_id=None,
        revision=None,
    ):
        if kind not in ("submission", "question"):
            raise ValueError("Invalid event type")
        if not isinstance(pages, list):
            raise ValueError("Expected list of pages")
        if kind == "question" and not pages and not note.strip():
            raise ValueError("Question text or handwriting required")
        decoded = decode_pages(pages) if pages or kind == "submission" else []
        eid = uuid.uuid4().hex
        files = []
        combined = self.submissions_dir / f"{eid}_combined.png"
        with self._db() as db:
            before, problems = self._read(db)
        prob = next((p for p in problems if p["id"] == problem_id), None)
        if not prob and problem_id != FREE:
            raise ValueError("Unknown problem")
        prob = prob or {"id": FREE, "title": "Scratchpad", "body": ""}
        if (
            session_id
            and session_id != before["session_id"]
            or revision
            and revision != prob.get("revision")
        ):
            raise ValueError("Session or problem changed; reload before submitting")
        try:
            for i, (ext, raw) in enumerate(decoded, 1):
                path = self.submissions_dir / f"{eid}_{i}.{ext}"
                files.append(path)
                path.write_bytes(raw)
            merged = stitch_pages_vertically(files, combined) if files else None
            with self._db(True) as db:
                state, current = self._read(db)
                if before["session_id"] != state["session_id"] or (
                    problem_id != FREE and prob not in current
                ):
                    raise ValueError("Session or problem changed during upload")
                ev = dict(
                    kind=kind,
                    event_id=eid,
                    submission_id=eid,
                    problem_id=problem_id,
                    problem=prob,
                    timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
                    problem_title=prob.get("title", problem_title),
                    note=note.strip(),
                    page_count=len(files),
                    pages=list(map(str, files)),
                    page_urls=["/submissions/" + p.name for p in files],
                    combined_path=str(merged) if merged else "",
                    combined_url="/submissions/" + merged.name if merged else "",
                )
                if kind == "question":
                    ev["question"] = note.strip()
                    if not files:
                        prev = self._last_for(
                            db, problem_id, prob.get("revision"), "submission"
                        )
                        if prev:
                            for key in (
                                "pages",
                                "page_urls",
                                "combined_path",
                                "combined_url",
                                "page_count",
                            ):
                                ev[key] = prev.get(key)
                            ev["related_submission_id"] = prev["event_id"]
                else:
                    state["latest_submission"] = ev
                self._append(db, state, ev)
                state.update(
                    status="questioning" if kind == "question" else "submitted",
                    pending_problem_id=problem_id,
                    pending_id=eid,
                    force_problem_sync=False,
                )
                self._save(db, state)
            return ev
        except Exception:
            for path in files + [combined]:
                path.unlink(missing_ok=True)
            raise

    def record_question(self, problem_id, question, **kwargs):
        return self.record_submission(
            problem_id, [], note=question, kind="question", **kwargs
        )

    def _last_for(self, db, pid, revision, kind=None):
        rows = db.execute(
            "SELECT data FROM events WHERE session=(SELECT id FROM active) AND pid=? AND kind IN ('submission','question') ORDER BY seq DESC",
            (pid,),
        )
        for row in rows:
            e = json.loads(row[0])
            if (not kind or e["kind"] == kind) and e.get("problem", {}).get(
                "revision"
            ) == revision:
                return e
        return None

    def push_feedback(
        self,
        problem_id,
        score,
        summary,
        steps=None,
        mastery="needs_review",
        next_problem_id="",
        submission_id=None,
    ):
        if mastery not in ("mastered", "needs_review", "retry"):
            raise ValueError("Invalid mastery")
        if steps is not None and (
            not isinstance(steps, list)
            or any(
                not isinstance(s, dict)
                or s.get("status", "info") not in ("ok", "wrong", "warn", "info")
                for s in steps
            )
        ):
            raise ValueError("Invalid feedback steps")
        steps = [
            {k: str(s.get(k, "")) for k in ("label", "status", "detail")}
            for s in steps or []
        ]
        with self._db(True) as db:
            state, probs = self._read(db)
            lookup = {p["id"]: p for p in probs}
            if (
                problem_id not in lookup
                and problem_id != FREE
                or next_problem_id
                and next_problem_id not in lookup
            ):
                raise ValueError("Unknown problem")
            rev = lookup.get(problem_id, {}).get("revision")
            latest = self._last_for(db, problem_id, rev)
            event = latest
            if not submission_id and latest and latest["kind"] == "submission":
                attempts = db.execute(
                    "SELECT count(*) FROM events WHERE session=? AND pid=? AND kind='submission'",
                    (state["session_id"], problem_id),
                ).fetchone()[0]
                if attempts > 1:
                    raise ValueError(
                        "Pass submission_id when grading a repeated attempt"
                    )
            if submission_id:
                row = db.execute(
                    "SELECT data FROM events WHERE session=? AND id=? AND pid=? AND kind IN ('submission','question')",
                    (state["session_id"], submission_id, problem_id),
                ).fetchone()
                if not row:
                    raise ValueError("Unknown submission for this problem and session")
                event = json.loads(row[0])
            elif (
                latest
                and latest["kind"] == "question"
                and latest.get("related_submission_id")
            ):
                event = self._last_for(db, problem_id, rev, "submission")
            event = event or {}
            answer = event.get("kind") == "question"
            fb = dict(
                id=uuid.uuid4().hex,
                timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
                problem_id=problem_id,
                submission_id=event.get("event_id", ""),
                score=str(score),
                summary=str(summary),
                steps=steps,
                mastery="" if answer else mastery,
                submission_url=event.get("combined_url", ""),
                submission_urls=event.get("page_urls") or [],
                submission_path=event.get("combined_path", ""),
                revision=event.get("problem", {}).get("revision", rev),
            )
            self._append(db, state, dict(kind="feedback", **fb))
            if fb["revision"] == rev:
                latest_attempt = self._last_for(db, problem_id, rev, "submission")
                if (
                    not answer
                    and problem_id != FREE
                    and (not latest_attempt or latest_attempt == event)
                ):
                    state["mastery"][problem_id] = mastery
                    state.setdefault("grades", {})[problem_id] = fb
                if not latest or latest == event or not submission_id:
                    state["feedback"] = fb
                    state.setdefault("feedback_by_problem", {})[problem_id] = fb
                    if (
                        not state.get("pending_id")
                        or state["pending_id"] == fb["submission_id"]
                        or not submission_id
                        and state.get("pending_problem_id") == problem_id
                    ):
                        state.update(
                            status="graded", pending_id="", pending_problem_id=""
                        )
                    if (
                        next_problem_id
                        and not answer
                        and state["current_problem_id"] == problem_id
                    ):
                        state.update(
                            current_problem_id=next_problem_id, force_problem_sync=True
                        )
            self._save(db, state)
            return fb

    def get_latest_event(self):
        with self._db() as db:
            row = db.execute(
                "SELECT data FROM events WHERE session=(SELECT id FROM active) AND kind IN ('submission','question') ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            return json.loads(row[0]) if row else None

    def wait_for_event(self, after_event_id=None, timeout_seconds=300.0, cancel=None):
        deadline = time.monotonic() + timeout_seconds
        with self._db() as db:
            sid = db.execute("SELECT id FROM active").fetchone()[0]
        while not (cancel and cancel.is_set()):
            with self._db() as db:
                active, cursor = db.execute(
                    "SELECT s.id,s.cursor FROM active a JOIN sessions s ON a.id=s.id"
                ).fetchone()
                if active != sid:
                    raise ValueError("Session changed while waiting")
                if after_event_id is not None:
                    cursor = 0
                    if after_event_id:
                        row = db.execute(
                            "SELECT seq FROM events WHERE session=? AND id=?",
                            (sid, after_event_id),
                        ).fetchone()
                        if not row:
                            raise ValueError("Unknown event cursor")
                        cursor = row[0]
                row = db.execute(
                    "SELECT seq,data FROM events WHERE session=? AND seq>? AND kind IN ('submission','question') ORDER BY seq LIMIT 1",
                    (sid, cursor),
                ).fetchone()
            if row:
                with self._db(True) as db:
                    if cancel and cancel.is_set():
                        return None
                    updated = db.execute(
                        "UPDATE sessions SET cursor=max(cursor,?) WHERE id=? AND id=(SELECT id FROM active) AND (cursor=? OR ?)",
                        (row[0], sid, cursor, after_event_id is not None),
                    )
                    if updated.rowcount:
                        return json.loads(row[1])
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            with self.changed:
                self.changed.wait(min(remaining, 0.25))

    def get_snapshot(self):
        with self._db() as db:
            state, problems = self._read(db)
            count = db.execute(
                "SELECT count(*) FROM events WHERE session=?", (state["session_id"],)
            ).fetchone()[0]
        lookup = {p["id"]: p for p in problems}
        graded = state.pop("grades", {})
        mistakes = []
        for pid, status in state["mastery"].items():
            if status == "mastered" or pid not in lookup:
                continue
            p = lookup[pid]
            fb = graded.get(pid, {})
            mistakes.append(
                dict(
                    fb,
                    problem_id=pid,
                    title=p["title"],
                    tags=p.get("tags", []),
                    mastery=status,
                )
            )
        return dict(state, problems=problems, history_count=count, mistakes=mistakes)

    def get_mistake_notebook(self):
        return self.get_snapshot()["mistakes"]

    def _review(self, output, archive=None):
        with self._db() as db:
            state, problems = self._read(db)
            history = self._history(db)
        current = {p["id"]: p for p in problems}
        lines = [
            "# DraftCast Study & Mistake Review Notebook",
            "",
            f"Session: {state['session_id']}",
            "",
        ]
        for event in history:
            kind = event["kind"]
            pid = event["problem_id"]
            if kind == "feedback":
                lines.extend(
                    [
                        f"### AI feedback [{pid}] · {event.get('score', '')}",
                        event.get("summary", ""),
                    ]
                )
                for step in event.get("steps", []):
                    lines.append(
                        f"- [{step.get('status', '')}] **{step.get('label', '')}**: {step.get('detail', '')}"
                    )
                lines.extend(["", f"Attempt: {event.get('submission_id', '')}", ""])
                continue
            problem = event.get("problem") or current.get(pid, {})
            lines.extend(
                [
                    f"## [{pid}] {problem.get('title', pid)}",
                    "",
                    problem.get("body", ""),
                    "",
                ]
            )
            if problem.get("diagram_svg"):
                encoded = base64.b64encode(problem["diagram_svg"].encode()).decode()
                lines.extend([f"![Diagram](data:image/svg+xml;base64,{encoded})", ""])
            lines.extend(
                [
                    f"### {kind.title()} · {event.get('timestamp', '')}",
                    f"Attempt: {event['event_id']}",
                    event.get("note", ""),
                    "",
                ]
            )
            for path in self.image_paths(event):
                if archive is not None:
                    ref = "images/" + path.name
                    if ref not in archive.NameToInfo:
                        archive.write(path, ref)
                else:
                    ref = os.path.relpath(path, output.parent)
                lines.extend(
                    [f"![Handwriting {pid}]({quote(Path(ref).as_posix())})", ""]
                )
        if not history:
            lines.append("_No submissions recorded yet._")
        return "\n".join(lines)

    def export_review_markdown(self, output_path=None):
        out = (
            Path(output_path).expanduser().resolve()
            if output_path
            else self.root / "review_notebook.md"
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix.lower() not in (".md", ".markdown"):
            raise ValueError("Choose a .md or .markdown output path")
        out.write_text(self._review(out), encoding="utf8")
        return out

    def export_zip(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("review.md", self._review(None, archive))
        return buffer.getvalue()
