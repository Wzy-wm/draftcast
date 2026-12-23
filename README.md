<p align="center">
  <img src="src/draftcast/web/icon.svg" width="84" height="84" alt="DraftCast logo" />
</p>

<h1 align="center">DraftCast</h1>

<p align="center">
  <strong>Turn your iPad into a live AI study &amp; handwriting desk.</strong><br/>
  Zero-install Apple Pencil canvas with three interactive modes — Fullscreen Lecture Annotation, Split-Screen Problem Solving, and Interactive Choice/Judge/Handwritten-Blank Quizzes — over MCP for Claude Code, Cursor, Antigravity &amp; Codex.
</p>

<p align="center">
  <a href="README_ZH.md">简体中文</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#recommended-workflow-pair-with-fun10165-learning-skills">Recommended Workflow (w/ Fun10165 Skills)</a> ·
  <a href="#mcp-integration">MCP Setup</a> ·
  <a href="#features">Features</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-1d4ed8?style=flat-square" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/dependencies-zero-15803d?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/protocol-MCP%20stdio-0f172a?style=flat-square" alt="MCP" />
  <img src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" alt="MIT License" />
</p>

---

## Why DraftCast?

Studying math, operating systems, computer networks, physics, or whiteboard algorithms with an AI agent usually breaks your flow: typing equations on a keyboard is painful, while annotating or writing on an iPad forces you into an endless loop of *screenshot → AirDrop → upload → repeat*.

**DraftCast** bridges your laptop's AI Agent and your iPad's Apple Pencil over local Wi-Fi—with **no iPad app to install** and **no extra API billing** (it runs right through your existing multimodal coding agent via MCP or Agent Skills):

```mermaid
flowchart LR
    A["AI Agent\n(Claude Code / Cursor /\nAntigravity / Codex)"]
    B["DraftCast Local Server\n(MCP stdio + HTTP/SSE + QR)"]
    C["iPad Browser / PWA\n(3-Mode Apple Pencil Desk)"]

    A -- "1. push_problem\n(lecture / problem / quiz)" --> B
    B -- "2. Live SSE push" --> C
    C -- "3. Lasso-to-Ask on Lecture /\nHandwrite Steps / Submit Quiz" --> B
    B -- "4. wait_for_submission\n(inline PNG + quiz JSON)" --> A
    A -- "5. push_feedback\n(AI Q&A / step grading + next card)" --> B
    B -- "6. Instant feedback + Mistake Notebook" --> C
```

### How is DraftCast different?
| Category | Examples | What they do | How DraftCast differs |
| :--- | :--- | :--- | :--- |
| One-way whiteboard MCPs | `passpaper`, `promptboard` | Blank canvas for human → agent input | DraftCast is a **three-mode bidirectional study loop**: fullscreen annotated lectures with lasso-to-ask, split-screen handwritten drills, and mixed objective/handwritten quizzes |
| Note-app bridges | `noteful-mcp`, `goodnotes-mcp` | Read static notes from paid iPad apps via iCloud/SQLite | **Zero iPad app or iCloud needed** — scan a QR code in Safari once and start writing immediately |
| Standalone web tutors | `AI-notebook`, `mathbot` | Heavy standalone web apps with separate keys | **Agent-Native (MCP + Skills)** — drops straight into your local course PDFs, lecture slides, homework, and past exams |

---

## Features

- **Three Purpose-Built iPad Modes (Zero Install, PWA Fullscreen)**
  1. **Fullscreen Lecture Annotation (`kind: "lecture"`)**: Read Markdown headings, tables, LaTeX math (`$...$` / `$$...$$`, continuous `<ol>` numbering across display math), and inline SVGs full-width while annotating directly on top with Apple Pencil (`mix-blend-mode: multiply`) and scrolling with one finger. Switch to the freehand **`⭕ Lasso Ask`** pen to circle any confusing phrase, equation, or diagram, confirm in the floating popover, and send a crisp 1:1 composite PNG for inline **AI Q&A** below the lecture—or tap **Done · Start Quiz →** to advance.
  2. **Split-Screen Problem Desk (`kind: "problem"`, default)**: Side-by-side problem sheet + multi-page vector scratchpad for step-by-step derivations, with collapsible hints and structured step-by-step **AI Grading** (`✅` / `❌` / `⚠️`).
  3. **Interactive Concept Quiz (`kind: "quiz"` + `questions[]`)**: Dedicated test sheet combining tap-to-select **single/multi-choice** cards, **True/False** judge cards, and slot-guided **Apple Pencil handwritten fill-in-the-blank** boxes (with per-box undo/clear and synchronous `sessionStorage` + `IndexedDB` draft protection). Submits structured `[QUIZ_ANSWERS]` JSON plus a high-resolution composite PNG of handwritten blanks.
- **Native-Feeling Apple Pencil Canvas**
  - **Dual-layer vector ink engine**: smooth quadratic pressure strokes (`PointerEvent.pressure` + EMA lift-jitter smoothing), **continuous width & pressure sensitivity sliders** with live preview, **GoodNotes-style eraser** (`destination-out` that never damages paper dots/grid/lines), and crisp HiDPI export.
  - **Streak-free behind-ink highlighter**: single continuous chisel path composited behind ink (`destination-over`) with its own pastel stationery palette.
  - **Battle-tested iPadOS ergonomics**: strict **Apple Pencil Only** palm rejection, blocked double-tap & pinch zoom, **native TouchEvent two-finger tap Undo & three-finger tap Redo**, **4 switchable paper styles** (Dot Grid / Coord Grid / Ruled / Blank), multi-page scratchpad, `IndexedDB` draft recovery, and an iOS-style **Settings drawer**.
- **Scan-Once Persistent LAN Pairing (VPN / Proxy TUN-Safe)**
  - Built-in **zero-dependency ISO QR encoder** prints a scannable Unicode QR code in the terminal, serves `/qr` & `/qr.png`, and writes `pair_qr.png` for GUI agents.
  - Automatically skips Clash / Surge / Mihomo Fake-IP TUN interfaces (`198.18.0.0/15`) to find your real Wi-Fi LAN IP.
  - **Persistent SQLite device auth**: paired iPad cookies persist in SQLite keyed to the server `--token`, so restarting DraftCast with the same token reconnects your iPad automatically without re-scanning (rotating `--token` cleanly revokes old cookies).
- **Automatic Mistake Notebook & Export**
  - Tracks `mastered` / `needs_review` / `retry` status locally in SQLite, surfaces a slide-over Mistake Drawer on iPad, and exports a portable **Markdown review notebook** with all original scans in a ZIP archive.
- **Zero-Dependency Standard MCP Server + Bundled Agent Skills**
  - Bundled [KaTeX 0.19.1](src/draftcast/web/vendor/LICENSE) includes local fonts and works offline.
  - Pure Python 3.10+ stdlib (`Pillow` optional for vertical multi-page PNG stitching).
  - Ships with [`skills/draftcast/SKILL.md`](skills/draftcast/SKILL.md) and [`skills/course-exam-workflow/SKILL.md`](skills/course-exam-workflow/SKILL.md) ready for Claude Code, Antigravity, Cursor, and Codex.

---

## Recommended Workflow: Pair with Fun10165 Learning Skills

> **Strongly Recommended**: DraftCast gives your AI agent an **iPad Apple Pencil desk** (reading, lassoing, handwriting, quizzing). Pairing it with **[Fun10165/agile-learning-example](https://github.com/Fun10165/agile-learning-example)** adds a battle-tested **cognitive & pedagogical engine** on top—turning raw slides, homework, and past exams into an end-to-end mastery pipeline.

| Layer | Project | What it provides |
| :--- | :--- | :--- |
| **Interactive iPad Desk** | **DraftCast** (this repo, `skills/draftcast`) | Fullscreen annotated lectures + freehand lasso-to-ask + split-screen handwritten drills + choice/judge/handwritten-blank quizzes |
| **Pedagogy & Deep Learning** | **[Fun10165/agile-learning-example](https://github.com/Fun10165/agile-learning-example)** | `guided-course-outline` (dependency-ordered syllabus), `guided-concept-learning` (`v0 → vN` counterexample-driven derivation, zero forward-references, anti-illusion checks), `deliberate-practice` (closed-book `[母题]` / `[巩固题]` tiers, minimal hints, real-pitfall tracking), `socratic-tutor`, and optional `rigorous-anki-card-authoring` |
| **End-to-End Glue** | **DraftCast** (`skills/course-exam-workflow`) | Chains raw course materials → exam dossier → dual-track outline (big problems + fine-grained quiz chapter) → Python-verified guides → DraftCast 3-mode loop → `P0–P3` Markdown pitfall log + next-day warm-up re-tests *(gracefully falls back to standalone mode if Fun's skills aren't installed yet)* |

*Methodology acknowledgments: also check out Fun10165's companion projects [agent-era-learning](https://github.com/Fun10165/agent-era-learning) and [learning-workbench](https://github.com/Fun10165/learning-workbench). Upstream repositories are maintained separately under their own licenses (e.g. AGPL-3.0) and are NOT vendored into this MIT repository—install them directly from upstream below.*

### 2-Step Skill Setup (Claude Code / Antigravity / Codex / Cursor)

Choose your agent's skills directory (`~/.claude/skills`, `~/.gemini/config/skills`, `~/.codex/skills`, or `~/.agents/skills`):

```bash
# Step 1: Install DraftCast's bundled skills (draftcast + course-exam-workflow)
git clone https://github.com/Wzy-wm/draftcast.git
cd draftcast
python3 scripts/install_skills.py --target ~/.claude/skills --apply   # swap path for your agent

# Step 2 (Strongly Recommended): Install Fun10165's learning methodology skills from upstream
git clone https://github.com/Fun10165/agile-learning-example.git
cd agile-learning-example
python3 scripts/link_skills.py --target ~/.claude/skills --apply      # use the same skills dir
```

*(Pass `--copy` to `install_skills.py` on Windows if symlink creation is restricted; omit `--apply` first for a dry-run preview.)*

Then drop your course slides, homework, and past exams into a folder and tell your agent:

> *"Follow `course-exam-workflow` to analyze all materials in this folder, build our study plan & pitfall log, and start a 3-mode DraftCast iPad session."*

---

## Quickstart

### 1. Install
```bash
git clone https://github.com/Wzy-wm/draftcast.git
cd draftcast
pip install -e ".[images]"   # Pillow is optional (for stitching multi-page PNGs)
```
*(Or run directly with zero installs: `PYTHONPATH=src python3 -m draftcast start --pack cs-networks --secure`)*

### 2. Try It Standalone (30 Seconds)
```bash
draftcast start --pack cs-networks --secure
```
- Scan the terminal QR code with your **iPad Camera** (same Wi-Fi network), or open `http://127.0.0.1:8765/qr` on your laptop to draw with a mouse/trackpad.
- List bundled packs anytime with `draftcast packs` (`cs-networks`, `calculus`, `algorithms`).

---

## MCP Integration

Add DraftCast to your AI coding agent so it can cast lectures, drills, and quizzes from your local PDFs/slides, read your Apple Pencil annotations and derivations directly, and push feedback live:

### Claude Code / Cursor / Antigravity
```json
{
  "mcpServers": {
    "draftcast": {
      "command": "draftcast",
      "args": ["mcp", "--port", "8765", "--secure"]
    }
  }
}
```

### Codex

Add to `~/.codex/config.toml`:
```toml
[mcp_servers.draftcast]
command = "draftcast"
args = ["mcp", "--port", "8765", "--secure"]
```

### Exposed MCP Tools
| Tool | Purpose |
| :--- | :--- |
| `start_session` | Launch local LAN HTTP/SSE server, load optional pack, return pairing URL & terminal QR code |
| `list_problems` | List active session cards (`lecture` / `problem` / `quiz`), mastery badges, and bundled packs |
| `push_problem` | Cast a Markdown + LaTeX + optional SVG card live to the iPad (`kind`: `"problem"`, `"lecture"`, or `"quiz"` with `questions[]`) |
| `wait_for_submission` | Block until student submits handwriting, quiz answers, or a lassoed lecture question; returns **inline PNG `ImageContent`** + metadata |
| `get_latest_submission` | Non-blocking fetch of the latest submission + inline PNG |
| `push_feedback` | Cast score, Markdown/LaTeX summary, step checklist (`ok`/`wrong`/`warn`), mastery, and optional `next_problem_id` |
| `get_mistake_notebook` | Fetch all non-mastered items so the agent can generate targeted remedial drills |
| `export_review_markdown` | Write Markdown with links to local scans. Use the browser or CLI for a portable ZIP. |

---

## CLI Reference (For Shell-Only Agents & Scripts)

```bash
draftcast start [--pack cs-networks] [--port 8765] [--secure] [--token FIXED_TOKEN]
draftcast mcp   [--port 8765] [--session ./.draftcast]
draftcast packs
draftcast push-problem  --url http://127.0.0.1:8765 --id P1 --title "..." --body "..."
draftcast wait          --session ./.draftcast --timeout 300
draftcast push-feedback --url http://127.0.0.1:8765 --problem-id P1 --score "9/10" --summary "..." --mastery mastered
draftcast export        --session ./.draftcast --output review.zip
```

---

## Pairing, Sessions and Backup

- With `--secure`, open `http://127.0.0.1:8765/qr` **on the computer**. Each QR code pairs one browser; refresh the page for another device. After pairing, a browser cookie authenticates the clean URL and is persisted in SQLite (`devices` table) keyed to the server `--token`—restarting with the same `--token` keeps your iPad paired automatically, while rotating `--token` revokes older sessions. Without `--secure`, devices on the LAN can access the session directly.
- The first MCP `start_session` creates a fresh workspace; repeated calls inspect it. Pass `reset_problems: true` or a new pack to archive the current work and start again. Use `resume_id` with a returned `session_ids` entry to restore an archive. CLI `start` resumes by default; `--pack` starts a new session. Keep the whole `.draftcast/` directory together: SQLite holds the records and `submissions/` holds originals.
- Each wait returns the next unread event. Pass its `submission_id` to `push_feedback` (required for repeated attempts). Use **Lasso Ask** on lectures or **Ask in ink** on problems to ask without grading, or use the scratchpad. The tablet submits up to 24 PNG pages per request (32 MiB JSON, 12 MP per page, 40 MP total); every page is delivered even without Pillow.
- Browser downloads contain `review.md` and all images. Extract the ZIP before opening. Plain CLI Markdown links to the original local images.

## Development & Tests

```bash
python -m pip install -e ".[dev]" playwright zxing-cpp
python -m playwright install chromium
python -m pytest -q
```

Run `pytest` without Playwright to skip the browser suite. For physical devices verify Pencil pressure and palm rejection, two/three-finger gestures, lasso-to-ask on lectures, handwritten quiz blanks, rotation, app switching, and Wi-Fi reconnection with a multi-page draft.

---

## Roadmap

- [x] **v0.1**: Zero-dep LAN server + SSE + terminal & PNG QR + dual-layer Apple Pencil canvas + continuous width/pressure sliders + behind-ink highlighter + 2/3-finger undo/redo + KaTeX/SVG + MCP stdio server + Mistake Notebook Markdown export
- [x] **v0.2**: Three-mode iPad Study Desk (**Fullscreen Lecture Annotation + Freehand Lasso-to-Ask** / **Split-Screen Problem Desk** / **Interactive Choice + Judge + Handwritten-Blank Quiz**) + Persistent SQLite device pairing + `course-exam-workflow` orchestrator skill
- [ ] **v0.3**: Standalone **BYOK mode** (bring your own Gemini / OpenAI / Anthropic / Qwen-VL / Ollama key — no coding agent required) + Scribble-to-Erase gesture
- [ ] **v0.4**: Visual coordinate annotations overlaid directly onto submitted handwriting PNGs + one-click Typst PDF export

---

## License

[MIT](LICENSE)
