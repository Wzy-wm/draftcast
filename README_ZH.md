<p align="center">
  <img src="src/draftcast/web/icon.svg" width="84" height="84" alt="DraftCast logo" />
</p>

<h1 align="center">DraftCast</h1>

<p align="center">
  <strong>把你的 iPad 变成 AI Agent 的三模态实时学习与手写刷题桌。</strong><br/>
  零 App 安装 Apple Pencil 画板：全屏讲义圈画提问 + 分屏手写推导 + 选择/判断/手写填空测验（原生支持 Claude Code / Cursor / Antigravity / Codex）。
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#强烈推荐搭配-fun10165-学习方法论-skills-使用">强烈推荐：搭配 Fun10165 Skills</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#接入-ai-agentmcp--skill">MCP 接入</a> ·
  <a href="#核心特性">核心特性</a> ·
  <a href="#路线图">路线图</a>
</p>

---

## 为什么做 DraftCast？

用 AI 复习理工科（操作系统、计算机网络、高数、线性代数、408、大学物理、白板算法）时，最大的割裂在于：**键盘打公式和推导太痛苦，而在 iPad 上看讲义、圈难点、手写推导又要不停“写完 → 截图 → 隔空投送 → 上传 → 追问”。**

**DraftCast** 通过局域网把电脑上的多模态 AI Agent 和手里的 iPad 直接连成一个三模态实时闭环——**iPad 无需装任何 App、一次扫码持久化连接、无需额外购买 API**（直接复用你现有的 Coding Agent）：

```mermaid
flowchart LR
    A["AI Agent\n(Claude Code / Cursor /\nAntigravity / Codex)"]
    B["DraftCast 本地服务\n(MCP stdio + HTTP/SSE + 二维码)"]
    C["iPad 浏览器 / PWA 全屏\n(三模态 Apple Pencil 学习桌)"]

    A -- "1. push_problem\n（全屏讲义 / 分屏大题 / 互动小题）" --> B
    B -- "2. SSE 实时推送上屏" --> C
    C -- "3. 讲义圈画提问 / 多页手写推导 /\n点选+手写填空交卷" --> B
    B -- "4. wait_for_submission\n（返回 1:1 合成 PNG + 测验 JSON）" --> A
    A -- "5. push_feedback\n（AI 答疑 / 分步批改 + 自动切下一卡）" --> B
    B -- "6. 平板实时出反馈 + 自动归档错题本" --> C
```

---

## 核心特性

- **三种专属学习模态（零安装、PWA 全屏流畅体验）**
  1. **全屏讲义直画模式（`kind: "lecture"`）**：讲义正文、Markdown 标题/表格、KaTeX 公式（跨行间公式有序列表编号连续不重置）与内联 SVG 矢量图全宽展示，Apple Pencil 直接在正文上方批注高亮（`mix-blend-mode: multiply`），单指自然上下滚动。切换到自由圈选笔 **`⭕ 圈画提问`**，圈出任何看不懂的公式、句子或图框，气泡确认后直接把 **1:1 合成原图**送给 Agent，在讲义下方原位呈现 **AI 答疑**（不偏移任何圈画坐标）；学完点右上角 **`学完了 · 出小题 →`** 自动切入练习。
  2. **分屏手写解题模式（`kind: "problem"`，默认）**：左侧题干 + 右侧多页矢量草稿纸，支持按需折叠提示与结构化分步 **AI 批改**（`✅` / `❌` / `⚠️`）及原图放大对照。
  3. **选择 / 判断 / 手写填空测验模式（`kind: "quiz"` + `questions[]`）**：专为细碎记忆考点、正误辨析和短空默写打造——单选/多选卡片轻点即选、判断题一键点选、填空题提供独立 **Apple Pencil 手写槽**（每空独立撤回/清空 + `sessionStorage` 预写日志与 `IndexedDB` 双重防丢），交卷自动打包 `[QUIZ_ANSWERS]` JSON 与高清合成答卷图。
- **原生级 Apple Pencil 网页画板**
  - **双层矢量画布引擎**：二次贝塞尔压感平滑笔迹 + **无级笔迹粗细与压感灵敏度调节**（带实时笔锋预览浮层）+ **不破坏底纸网格的橡皮擦**（`destination-out`）+ 屏幕旋转不糊不裁切。
  - **GoodNotes 级荧光笔**：单路径平头防串珠绘制 + `destination-over` 垫在黑字墨迹下方不发灰。
  - **真机实测打磨的 iPadOS 手感**：严格「仅 Pencil 书写」防手掌误触、屏蔽双击与双指缩放、**双指轻敲撤回 / 三指轻敲重做**、**4 种纸张底纹**（点阵 / 坐标方格 / 横线 / 空白）、多页草稿 + `IndexedDB` 防丢、iOS 风格 **⚙ 设置抽屉**。
- **一次扫码持久化连接（原生抗 Clash / Surge 代理假 IP）**
  - 内置**零外部依赖的纯 Python 二维码生成器**，同时输出终端字符二维码、桌面 `/qr` 扫码页以及无损 **`pair_qr.png`**。
  - 自动过滤 `198.18.0.0/15` 等代理 TUN 虚拟网卡，直出真实 Wi-Fi 局域网地址。
  - **SQLite 持久化设备配对**：扫码后的浏览器鉴权 Cookie 按服务 `--token` 持久化在 SQLite 中，同 `--token` 重启服务时 iPad 刷新即连、无需反复扫码；更换 `--token` 自动作废旧会话。
- **自动错题本 + 一键导出 Markdown**
  - 按 `mastered` / `needs_review` / `retry` 自动归档薄弱题，iPad 右上角一键抽屉回看；一键导出含原题、真实手写扫描图和 AI 点评的 Markdown 复习册。
- **零依赖标准 MCP Server + 内置双 Agent Skill**
  - 内置 [KaTeX 0.19.1](src/draftcast/web/vendor/LICENSE) 和本地字体，离线可用；纯 Python 3.10+ 标准库即可运行（可选装 `Pillow` 用于多页纵向拼图）。
  - 仓内自带 [`skills/draftcast/SKILL.md`](skills/draftcast/SKILL.md) 与 [`skills/course-exam-workflow/SKILL.md`](skills/course-exam-workflow/SKILL.md)。

---

## 强烈推荐：搭配 Fun10165 学习方法论 Skills 使用

> **强烈建议组合使用**：DraftCast 解决的是**物理交互层**（让你拿 Apple Pencil 在 iPad 上自然看讲义、圈难点、手写推导、做小测），而 **[Fun10165/agile-learning-example](https://github.com/Fun10165/agile-learning-example)** 解决的是**认知与教学方法论层**。两者搭配，你只需要把任意一门课的 PPT、作业和往年试卷丢进文件夹，就能自动跑出完整的「考情分析 → 原理精讲 → 圈画答疑 → 闭卷母题验收 → 零碎小题测验 → 错因防错本」闭环。

| 分层 | 项目 / Skill | 负责什么 |
| :--- | :--- | :--- |
| **iPad 三模态交互层** | **DraftCast**（本仓 `skills/draftcast`） | 全屏讲义圈画提问 / 分屏手写推导 / 选择判断手写填空测验 |
| **深度学习方法论层** | **[Fun10165/agile-learning-example](https://github.com/Fun10165/agile-learning-example)** | `guided-course-outline`（按前置依赖排目录）、`guided-concept-learning`（零先用后定义、`v0 → vN` 反例演进、反假性流畅自检与覆盖审计）、`deliberate-practice`（闭卷「母题禁跳步 / 巩固题可简写」分层、严禁代工、分级提示）、`socratic-tutor`（纯反问模式），以及按需使用的 `rigorous-anki-card-authoring` |
| **端到端总控编排** | **DraftCast**（本仓 `skills/course-exam-workflow`） | 把一手资料盘点 → 大题轨/小题轨双轨分章 → Python 强制验算 → DraftCast 三模态讲练 → 单文件 `P0–P3` 防错本与隔天 3 分钟热身串成一体（若暂未安装 Fun 的上游 Skills，也能自动优雅降级独立运行） |

*方法论致谢与延伸阅读：也推荐阅读 Fun10165 的 [agent-era-learning](https://github.com/Fun10165/agent-era-learning) 方法论仓库与 [learning-workbench](https://github.com/Fun10165/learning-workbench)。上述上游项目按各自开源协议（如 AGPL-3.0）独立维护，本 MIT 仓库不直接拷贝其源码，请按下方两步命令直接从上游安装，双方各自独立更新、零冲突。*

### 两步配齐全部 Skills（Claude Code / Antigravity / Codex / Cursor 通用）

先选好你使用的 Agent 的 Skills 目录（例如 `~/.claude/skills`、`~/.gemini/config/skills`、`~/.codex/skills` 或 `~/.agents/skills`）：

```bash
# 第 1 步：安装 DraftCast 自带的两个 Skill（draftcast + course-exam-workflow）
git clone https://github.com/Wzy-wm/draftcast.git
cd draftcast
python3 scripts/install_skills.py --target ~/.gemini/config/skills --apply   # 按需替换为你的 Agent 目录

# 第 2 步（强烈推荐）：直接从上游安装 Fun10165 的学习方法论 Skills
git clone https://github.com/Fun10165/agile-learning-example.git
cd agile-learning-example
python3 scripts/link_skills.py --target ~/.gemini/config/skills --apply      # 使用同一个 Skills 目录
```

*(Windows 若不便建软链，第 1 步可追加 `--copy`；省略 `--apply` 可先 dry-run 预览。)*

装好后，把课程 PPT、平时作业和往年试卷丢进目录，直接对 Agent 说：

> *“按 `course-exam-workflow` 分析这个目录里的全部资料，帮我建好复习讲义和防错本，并开启 DraftCast 三模态 iPad 讲练会话。”*

---

## 快速开始

### 1. 安装
```bash
git clone https://github.com/Wzy-wm/draftcast.git
cd draftcast
pip install -e ".[images]"   # Pillow 为可选依赖，用于多页手写纵向拼接
```

### 2. 30 秒本地体验
```bash
draftcast start --pack cs-networks --secure
```
- 用 **iPad 相机** 扫描终端二维码（确保电脑和 iPad 在同一 Wi-Fi），或在电脑打开 `http://127.0.0.1:8765/qr` 直接用鼠标体验。
- 运行 `draftcast packs` 查看内置示例题包（`cs-networks` 计网大题、`calculus` 微积分推导、`algorithms` 算法白板）。

---

## 接入 AI Agent（MCP + Skill）

在 Claude Code / Cursor / Antigravity 中添加 MCP 配置：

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

Codex 用户可在 `~/.codex/config.toml` 中加入：

```toml
[mcp_servers.draftcast]
command = "draftcast"
args = ["mcp", "--port", "8765", "--secure"]
```

---

## 配对、会话与备份

- 启用 `--secure` 后，在电脑本机打开 `http://127.0.0.1:8765/qr`。每个二维码可配对一台设备，刷新配对页获取新码。扫码后浏览器 Cookie 持久化在 SQLite（`devices` 表，绑定当前 `--token`）：使用相同 `--token` 重启服务时 iPad 刷新即续连，无需反复扫码；更换 `--token` 自动作废旧 Cookie。省略 `--secure` 时，局域网设备可直接访问会话。
- MCP 首次启动默认新建会话，同一进程再次调用可查看当前会话。传入 `resume: true` 继续上次练习，`reset_problems: true` 或加载新题包会归档当前记录。使用 `session_ids` 中的编号作为 `resume_id` 可恢复指定记录。CLI 的 `start` 默认继续上次练习，传入 `--pack` 时新建。
- 等待工具按顺序返回未读事件。将 `submission_id` 传给 `push_feedback` 以关联本次手写，同题多次作答时必填。讲义页可用 **`⭕ 圈画提问`** 自由圈选发问，解题页可用“手写提问”或“自由书写”，答疑均独立于评分。
- 每次提交最多 24 页，JSON 请求最大 32 MiB，每页最多 1200 万像素，总计最多 4000 万像素。所有页面按顺序交给 Agent。Pillow 用于生成额外的纵向拼图。
- 网页导出或运行 `draftcast export --output review.zip` 生成包含复习册和原图的 ZIP，解压后打开 `review.md`。直接导出 `.md` 时图片引用本机原图。
- 备份整个 `.draftcast/` 目录，其中包含 SQLite 数据库和手写原图。

## 开发与测试

```bash
python -m pip install -e ".[dev]" playwright zxing-cpp
python -m playwright install chromium
python -m pytest -q
```

仅运行 Python 测试时可省略 Playwright。iPad 真机验收项目包括压感、防误触、双指撤销和三指重做、讲义圈画提问、手写填空草稿防丢、旋转屏幕、切换前后台及 Wi-Fi 断线恢复。

## 路线图

- [x] **v0.1**：零依赖局域网服务 + SSE + 终端/PNG 二维码 + 双层压感无级调节 iPad 画板 + 防串珠垫底荧光笔 + 双/三指撤回重做 + KaTeX/SVG + 标准 MCP Server + 错题本导出
- [x] **v0.2**：三模态 iPad 学习桌（**全屏讲义直画 + 自由圈画提问** / **分屏手写解题** / **选择 + 判断 + 手写填空测验**）+ SQLite 持久化免重复扫码 + `course-exam-workflow` 端到端课程工作流 Skill
- [ ] **v0.3**：独立 **BYOK 模式**（普通学生填自己的 Gemini / OpenAI / 通义千问 VL / Ollama Key，无需 Coding Agent 也能独立使用）+ 笔尖涂抹擦除（Scribble-to-Erase）
- [ ] **v0.4**：手写原图坐标圈注高亮 + 错题本一键导出 Typst PDF

---

## 开源协议

[MIT](LICENSE)
