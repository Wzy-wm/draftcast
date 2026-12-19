---
name: draftcast
description: >
  Turn the user's iPad (Apple Pencil / stylus) into a real-time bidirectional AI tutoring and
  handwriting practice desk. Use whenever the user wants to practice math, physics, computer science,
  exam problems, or whiteboard algorithms by handwriting derivations on an iPad/tablet while you
  cast problems, visually inspect their handwritten work, give step-by-step red-pen grading, and
  adaptively generate the next drill.
---

# DraftCast — Live iPad Handwriting Tutor Skill

Use this skill to run an interactive **Laptop/Agent ↔ iPad Apple Pencil** tutoring loop where the
student writes real derivations on their tablet and you inspect, grade, coach, and adapt problems
in real time.

## Quick Setup Check

DraftCast supports two ways of driving the session:
1. **MCP Mode (Recommended)**: Call DraftCast's MCP tools (`start_session`, `push_problem`,
   `wait_for_submission`, `push_feedback`, `get_mistake_notebook`, `export_review_markdown`).
2. **CLI Fallback Mode**: If MCP tools are not configured, start `draftcast start --port 8765 --secure` in the
   background and use `draftcast push-problem`, `draftcast wait`, and `draftcast push-feedback --submission-id ID` with the same session directory.

## Tutoring Workflow (Follow Strictly)

### Step 1 — Ground Yourself in the Student's Material
Before casting the first problem, inspect whatever study files the user placed in the workspace
(lecture slides, PDFs, homework sheets, past exams). Identify the highest-yield problem types and
order them from **confidence-building fundamentals → exam-level multi-step problems**.

### Step 2 — Launch DraftCast & Pair the iPad
1. Call `start_session`:
   - Pass `pack` (e.g. `cs-networks`, `calculus`, `algorithms`) ONLY if the user wants a built-in demo pack.
   - Omit `pack` to start fresh on first launch. Repeated calls inspect the current session. Use `reset_problems: true` for a new session, `resume: true` to continue on launch, or `resume_id` to restore an archive.
2. Show the student:
   - The returned **pairing_url** (preserve its one-time pairing query; keep the Desktop token local)
   - The **QR code** (`terminal_qr` in CLI agents, or open/display `qr_png_path` / `qr_page_url` in GUI agents) so they can scan with the iPad Camera
   - Note that two-finger tap undoes and three-finger tap redoes, and questions can be sent with Ask in ink.

### Step 3 — Cast One Crisp Problem at a Time
Use `push_problem` with clean Markdown + LaTeX (`$...$` and `$$...$$`):
- Keep stems self-contained and unambiguous (explicit units, numbers, and sub-questions `(1)`, `(2)`).
- Include a concise collapsible `hint` (formula sheet or step checklist, NEVER the final answer).
- Add an inline `diagram_svg` whenever a topology, circuit, tree, or coordinate figure helps clarity.
- Tag each problem (`tags: ["rip", "distance-vector"]`) so mistakes are automatically tracked.

### Step 4 — Wait for Handwriting & Visually Grade Step-by-Step
1. Call `wait_for_submission` for the next unread event. Keep the returned `submission_id` and inspect **every image** in order. To replay after a known event, use `after_event_id`.
2. Inspect the returned handwriting PNG carefully—trace every line of the student's derivation:
   - **If `kind == "question"`**: Answer their specific follow-up question clearly via `push_feedback`
     (keep `mastery: "needs_review"` without advancing `next_problem_id` so they can finish writing).
   - **If `kind == "submission"`**:
     - Acknowledge every correct step explicitly (`status: "ok"`).
     - Pinpoint the **exact first line** where a mistake occurred (`status: "wrong"` or `"warn"`),
       explaining *why* briefly using clean LaTeX.
     - Keep grading sharp and human—never dump a 1,000-word textbook wall!
3. Call `push_feedback` with:
   - `submission_id` from this exact event and the matching `problem_id` (including `__scratch__` for the scratchpad)
   - `score` (e.g. `"8 / 10"` or `"Full Marks"`)
   - `summary` (2–4 crisp lines of key takeaway)
   - `steps` (structured red-pen rubric items)
   - `mastery`: `"mastered"` if solid, `"needs_review"` if minor slips, `"retry"` if fundamental gap.

### Step 5 — Adapt & Export Review Notebook
- If `mastery` is `"retry"` or `"needs_review"`, cast a targeted remedial variation that tests the
  exact missed concept before moving on!
- If `mastery` is `"mastered"`, advance smoothly to the next level.
- At the end of the session, call `get_mistake_notebook` and `export_review_markdown` so the student
  walks away with a permanent Markdown notebook containing every problem, their actual Apple Pencil
  scans, and your step-by-step critiques.
