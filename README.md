<p align="center">
  <img src="src/draftcast/web/icon.svg" width="84" height="84" alt="DraftCast logo" />
</p>

<h1 align="center">DraftCast</h1>

<p align="center">
  <strong>Turn your iPad into a live AI handwriting desk.</strong><br/>
  Zero-install Apple Pencil canvas + bidirectional MCP tutor loop for Claude Code, Cursor, Antigravity &amp; Codex.
</p>

<p align="center">
  <a href="README_ZH.md">简体中文</a> ·
  <a href="#quickstart">Quickstart</a> ·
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

Studying math, computer networks, physics, or whiteboard algorithms with an AI agent usually breaks your flow: typing equations on a keyboard is painful, while writing on an iPad forces you into an endless loop of *screenshot → AirDrop → upload → repeat*.

**DraftCast** bridges your laptop's AI Agent and your iPad's Apple Pencil over local Wi-Fi—with **no iPad app to install** and **no extra API billing** (it runs right through your existing multimodal coding agent via MCP or Agent Skill):

```mermaid
flowchart LR
    A["AI Agent\n(Claude Code / Cursor /\nAntigravity / Codex)"]
    B["DraftCast Local Server\n(MCP stdio + HTTP/SSE + QR)"]
    C["iPad Browser / PWA\n(Apple Pencil Canvas + KaTeX)"]

    A -- "1. push_problem (Markdown + LaTeX + SVG)" --> B
    B -- "2. Live SSE push" --> C
    C -- "3. Submit multi-page Apple Pencil ink\n(write steps or questions directly on paper)" --> B
    B -- "4. wait_for_submission\n(returns inline PNG + metadata)" --> A
    A -- "5. push_feedback\n(score + red-pen steps + next drill)" --> B
    B -- "6. Instant red-pen card + Mistake Notebook" --> C
```

### How is DraftCast different?
| Category | Examples | What they do | How DraftCast differs |
| :--- | :--- | :--- | :--- |
| One-way whiteboard MCPs | `passpaper`, `promptboard` | Blank canvas for human → agent input | DraftCast is a **bidirectional study loop**: Agent casts LaTeX/SVG problems, grades step-by-step, adapts the next drill, and tracks mistakes |
| Note-app bridges | `noteful-mcp`, `goodnotes-mcp` | Read static notes from paid iPad apps via iCloud/SQLite | **Zero iPad app or iCloud needed** — scan a QR code in Safari and start writing immediately |
| Standalone web tutors | `AI-notebook`, `mathbot` | Heavy standalone web apps with separate keys | **Agent-Native (MCP + Skill)** — drops straight into your course PDFs, lecture slides, and past exams |

---

## Features

- **Native-Feeling Apple Pencil Canvas (Zero Install, Pure-Ink Minimal UI)**
  - **Dual-layer vector ink engine**: smooth quadratic pressure strokes (`PointerEvent.pressure` + EMA lift-jitter smoothing), **continuous width & pressure sensitivity sliders** with live S-curve preview, **GoodNotes-style eraser** (`destination-out` that never damages paper dots/grid/lines), and crisp HiDPI export.
  - **Streak-free behind-ink highlighter**: single continuous chisel path composited behind ink (`destination-over`) with its own pastel stationery palette — never beads up or washes out black equations.
  - **Battle-tested iPadOS ergonomics**: strict **Apple Pencil Only** palm rejection, blocked double-tap & pinch zoom, **native TouchEvent two-finger tap Undo & three-finger tap Redo**, **4 switchable paper styles** (Dot Grid / Coord Grid / Ruled / Blank), multi-page scratchpad, `localStorage` draft recovery, an iOS-style **Settings drawer**, and **PWA Add-to-Home-Screen fullscreen**.
  - **Zero typing clutter**: no text input boxes on the tablet — write your steps *or* questions directly with your Apple Pencil and tap Submit.
- **Scan-to-Pair over LAN (VPN / Proxy TUN-Safe)**
  - Built-in **zero-dependency ISO QR encoder** prints a scannable Unicode QR code in the terminal, serves `/qr` & `/qr.png`, and writes `pair_qr.png` for GUI agents.
  - Automatically skips Clash / Surge / Mihomo Fake-IP TUN interfaces (`198.18.0.0/15`) to find your real Wi-Fi LAN IP, with optional `--secure` pairing tokens.
- **Rich Problem & Red-Pen Feedback Cards**
  - **Markdown + KaTeX math (`$...$` / `$$...$$`)** + **inline SVG diagrams** in problems and feedback.
  - Real-time **Server-Sent Events (SSE)** push updates.
  - Structured step-by-step rubric checklist (`✅` / `❌` / `⚠️`) and expandable **submitted handwriting comparison** lightbox.
- **Automatic Mistake Notebook & Export**
  - Tracks `mastered` / `needs_review` / `retry` status locally in `.draftcast/`, surfaces a slide-over Mistake Drawer on iPad, and exports a portable **Markdown review notebook** with embedded Apple Pencil scans.
- **Zero-Dependency Standard MCP Server + Universal Skill**
  - Pure Python 3.10+ stdlib (`Pillow` optional for vertical multi-page PNG stitching).
  - MCP `start_session` starts clean (zero stray demo problems) unless a pack is requested, ready to cast problems directly from your local PDFs/notes.
  - Ships with [`skills/draftcast/SKILL.md`](skills/draftcast/SKILL.md) ready for Claude Code, Antigravity, Cursor, and Codex.

---

## Quickstart

### 1. Install
```bash
git clone https://github.com/YOUR_USERNAME/draftcast.git
cd draftcast
pip install -e ".[images]"   # Pillow is optional (for stitching multi-page PNGs)
```
*(Or run directly with zero installs: `PYTHONPATH=src python3 -m draftcast start --pack cs-networks`)*

### 2. Try It Standalone (30 Seconds)
```bash
draftcast start --pack cs-networks
```
- Scan the terminal QR code with your **iPad Camera** (same Wi-Fi network), or open `http://127.0.0.1:8765/?desktop=1` on your laptop to draw with a mouse/trackpad.
- List bundled packs anytime with `draftcast packs` (`cs-networks`, `calculus`, `algorithms`).

---

## MCP Integration

Add DraftCast to your AI coding agent so it can cast personalized problems from your local PDFs/slides, read your Apple Pencil derivations directly, and push red-pen feedback live:

### Claude Code / Cursor / Antigravity
```json
{
  "mcpServers": {
    "draftcast": {
      "command": "draftcast",
      "args": ["mcp", "--port", "8765"]
    }
  }
}
```

### Universal Agent Skill
Copy [`skills/draftcast/SKILL.md`](skills/draftcast/SKILL.md) into your agent's skills directory (e.g. `~/.agents/skills/draftcast/` or `~/.claude/skills/draftcast/`), drop your lecture notes or past exams into your workspace, and say:

> *"Read my lecture notes and start a DraftCast iPad handwriting review session from easy to exam-level."*

### Exposed MCP Tools
| Tool | Purpose |
| :--- | :--- |
| `start_session` | Launch local LAN HTTP/SSE server, load optional pack, return pairing URL & terminal QR code |
| `list_problems` | List active session problems, mastery badges, and bundled packs |
| `push_problem` | Cast a Markdown + LaTeX + optional SVG diagram problem live to the iPad |
| `wait_for_submission` | Block until student submits handwriting or asks a follow-up; returns **inline PNG `ImageContent`** + metadata |
| `get_latest_submission` | Non-blocking fetch of the latest submission + inline PNG |
| `push_feedback` | Cast score, Markdown/LaTeX summary, step checklist (`ok`/`wrong`/`warn`), mastery, and optional next problem |
| `get_mistake_notebook` | Fetch all non-mastered items so the agent can generate targeted remedial drills |
| `export_review_markdown` | Export full session + embedded Apple Pencil scans to a portable Markdown notebook |

---

## CLI Reference (For Shell-Only Agents & Scripts)

```bash
draftcast start [--pack cs-networks] [--port 8765] [--secure]
draftcast mcp   [--port 8765] [--session ./.draftcast]
draftcast packs
draftcast push-problem  --url http://127.0.0.1:8765 --id P1 --title "..." --body "..."
draftcast wait          --session ./.draftcast --timeout 300
draftcast push-feedback --url http://127.0.0.1:8765 --problem-id P1 --score "9/10" --summary "..." --mastery mastered
draftcast export        --session ./.draftcast --output review.md
```

---

## Development & Tests

```bash
pytest -v
```

---

## Roadmap

- [x] **v0.1**: Zero-dep LAN server + SSE + terminal & PNG QR + dual-layer Apple Pencil canvas + continuous width/pressure sliders + behind-ink highlighter + 2/3-finger undo/redo + KaTeX/SVG + MCP stdio server + Agent Skill + Mistake Notebook Markdown export
- [ ] **v0.2**: Standalone **BYOK mode** (bring your own Gemini / OpenAI / Anthropic / Qwen-VL / Ollama key — no coding agent required) + Scribble-to-Erase gesture
- [ ] **v0.3**: Visual red-ink coordinate annotations overlaid directly onto submitted handwriting PNGs
- [ ] **v0.4**: One-click Typst PDF & Anki `.apkg` export from the Mistake Notebook

---

## License

[MIT](LICENSE)
