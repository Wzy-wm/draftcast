---
name: draftcast
description: >
  Turn the user's iPad (Apple Pencil / stylus) into a real-time bidirectional AI study and
  handwriting desk supporting three interactive modes: fullscreen lecture annotation with freehand
  lasso-to-ask (kind="lecture"), split-screen problem solving (kind="problem"), and interactive
  choice/judge/handwritten-blank quizzes (kind="quiz"). Use whenever the user wants to read
  structured explanations, circle confusing parts with an Apple Pencil, handwrite derivations, or
  take quick concept checks on an iPad while the agent inspects composite PNGs and adapts in real time.
---

# DraftCast — Three-Mode Live iPad Study & Handwriting Desk

Use this skill to run an interactive **Laptop/Agent ↔ iPad Apple Pencil** study loop with three
purpose-built iPad modes:

1. **Fullscreen Lecture (`kind: "lecture"`)** — Read Markdown + KaTeX + SVG explanations full-width,
   annotate directly on top with Apple Pencil, single-finger scroll, use the freehand **`⭕ 圈画提问`
   (Lasso Ask)** pen to circle any confusing phrase/formula/diagram and send a 1:1 composite PNG
   for inline **AI Q&A (`AI 答疑`)**, or tap **`学完了 · 出小题 →`** when ready.
2. **Split-Screen Problem (`kind: "problem"`, default)** — Side-by-side problem statement +
   multi-page vector Apple Pencil scratchpad for step-by-step derivations and structured **AI
   Grading (`AI 批改`)**.
3. **Interactive Concept Quiz (`kind: "quiz"` + `questions[]`)** — Dedicated quiz layout mixing
   tap-to-select **`choice`** (single or multi), **`judge`** (True/False), and slot-guided
   Apple Pencil handwritten **`blank`** boxes; returns both structured `[QUIZ_ANSWERS]` JSON and
   a high-resolution composite PNG containing handwritten blanks.

> **Strongly Recommended Companion Workflow**: For complete end-to-end course learning
> (slides/homework/past exams → dependency-ordered syllabus → `v0 → vN` concept mastery →
> closed-book deliberate practice → exam sprint), pair this skill with
> [`../course-exam-workflow/SKILL.md`](../course-exam-workflow/SKILL.md) and
> [Fun10165/agile-learning-example](https://github.com/Fun10165/agile-learning-example).

---

## Quick Setup Check

DraftCast supports two ways of driving the session:
1. **MCP Mode (Recommended)**: Call DraftCast MCP tools (`start_session`, `push_problem`,
   `wait_for_submission`, `push_feedback`, `list_problems`, `get_mistake_notebook`,
   `export_review_markdown`).
2. **CLI Fallback Mode**: If MCP tools are not configured, start
   `draftcast start --port 8765 --session ./.draftcast --secure` (or pass `--token <fixed-token>`
   so paired iPads persist in SQLite across restarts without re-scanning), then use
   `draftcast push-problem`, `draftcast wait`, and `draftcast push-feedback --submission-id ID`.

---

## Core Study Loop

### Step 0 — Lock Scope & Pair the iPad
1. Inspect whatever course materials exist in the workspace (slides, homework, labs, past exams)
   and choose **one focused module** split into 2–4 small sequential chunks.
2. Call `start_session`:
   - Pass `pack` (e.g. `cs-networks`, `calculus`, `algorithms`) ONLY when the user wants a built-in demo pack.
   - Omit `pack` on first launch for a clean course workspace; use `resume: true` or `resume_id` to continue prior work.
3. Share the returned **pairing URL** (preserving `?pair=...`) and **QR code** (`terminal_qr` /
   `qr_page_url` / `qr_png_path`) so the user can scan once with the iPad Camera.
4. Use clean, stable card IDs so the user can always switch back via the top card switcher to review
   earlier lectures and feedback:
   - `L{m}-{k}` (`kind: "lecture"`): Core mechanism lecture card
   - `Q{m}-{k}` (`kind: "problem"`): Immediate micro-drill (`[母题·禁跳步]` first, then `[巩固题·可简写]`)
   - `S{m}-{k}` (`kind: "problem"`): Multi-concept synthesis problem
   - `L{m}-K` (`kind: "lecture"`) + `K{m}-1` (`kind: "quiz"`): Standalone fine-grained concept sheet + choice/judge/handwritten-blank quiz
   - `E{m}-{k}` (`kind: "problem"`): Exam-level comprehensive problem

---

### Step 1 — Push a Fullscreen Lecture Card (`kind: "lecture"`)
Use `push_problem` with `kind: "lecture"`:
- Explain from **first principles** (problem motivation → precise definitions with zero forward-references → one concrete worked trace → assumptions & trade-offs → boundary traps).
- Use Markdown headings (`##`/`###`), tables, LaTeX (`$...$` / `$$...$$`), and clean inline `diagram_svg` when visuals clarify structure/timelines/bit layouts.
- **Do NOT set `hint` on lecture cards** — hints belong exclusively on problem cards.
- End each lecture card with one crisp **10-second self-check question** (e.g. breaking one assumption) instead of asking "Do you understand?".
- Wait with `wait_for_submission`:
  - **`kind == "question"` (`note` starts with `[LECTURE_QUESTION]`)**: Inspect the 1:1 composite PNG to see the exact lassoed phrase, formula, or diagram region. Reply directly via `push_feedback` (renders cleanly below the lecture without shifting annotation coordinates; keep `mastery: "needs_review"` and do not advance `next_problem_id`).
  - **`kind == "submission"` (`note == "[LECTURE_DONE]"`)**: Mark `mastery: "mastered"` and pass `next_problem_id` pointing to `Q{m}-{k}` (or `K{m}-1`) so the iPad automatically switches to practice mode.

---

### Step 2 — Run Script-Verified Split-Screen Drills (`kind: "problem"`)
- **Mandatory Python Verification**: Before pushing or grading ANY calculation (scheduling, matrices, paging/TLB, disk seek/transfer, bit widths, probability, calculus), run a quick Python script to verify every intermediate step and final value.
- **Tiered Practice**:
  - Start with a **`[母题·禁跳步]` (Concept-Check Anchor)** requiring premises, formulas, and intermediate values. If a premise is wrong or a critical step is skipped, do NOT mark mastered even if the final number happens to match.
  - Only after passing the anchor, allow **`[巩固题·可简写]` (Fluency Drills)** where concise notation is welcome.
- **No Spoilers, Minimal Hints**: Put only formula skeletons or checklists in `hint`, never answers. When the student asks a question, give one minimal step-level clue rather than solving the problem for them.
- **Visual Step-by-Step Grading**: Inspect every submitted handwriting page in order. Call `push_feedback` with `submission_id`, `problem_id`, `score`, crisp `summary`, structured `steps` (`ok` / `wrong` / `warn`), and `mastery` (`mastered` / `needs_review` / `retry`).

---

### Step 3 — Run Fine-Grained Concept Quizzes (`kind: "quiz"`)
For high-density factual / terminology / True-False / short-recall topics, push a `kind: "quiz"` card with structured `questions[]`:
- `type: "choice"`: `options: [{key: "A", text: "..."}, ...]`, optional `multi: true`
- `type: "judge"`: binary True (`true`) / False (`false`) statement
- `type: "blank"`: `blanks: ["① ...", "② ..."]` with optional `canvas_height` for Apple Pencil handwriting boxes

When submitted:
1. Parse `[QUIZ_ANSWERS]` JSON from `note` for `choice` and `judge` items.
2. Visually inspect the attached composite PNG to grade every handwritten `blank` box.
3. Return per-question `steps` via `push_feedback`.

---

### Step 4 — Track Real Pitfalls & Export
- Record **only genuine misconceptions, broken reasoning chains, or hint-assisted passes** into a single lightweight local Markdown pitfall log (or export via `get_mistake_notebook` / `export_review_markdown`).
- Re-test active pitfalls on the next session with fresh numbers/phrasing until passed independently twice in a row.
