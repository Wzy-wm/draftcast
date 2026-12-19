<p align="center">
  <img src="src/draftcast/web/icon.svg" width="84" height="84" alt="DraftCast logo" />
</p>

<h1 align="center">DraftCast</h1>

<p align="center">
  <strong>把你的 iPad 变成 AI Agent 的实时手写刷题桌。</strong><br/>
  零 App 安装 Apple Pencil 画板 + 双向 MCP 实时批改闭环（原生支持 Claude Code / Cursor / Antigravity / Codex）。
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#接入-ai-agentmcp--skill">MCP 接入</a> ·
  <a href="#核心特性">核心特性</a> ·
  <a href="#路线图">路线图</a>
</p>

---

## 为什么做 DraftCast？

用 AI 复习理工科（高数、线性代数、408、计算机网络、大学物理、白板算法）时，最大的割裂在于：**键盘打公式和推导太痛苦，而在 iPad 上手写又要不停“写完 → 截图 → 隔空投送 → 上传 → 追问”。**

**DraftCast** 通过局域网把电脑上的多模态 AI Agent 和手里的 iPad 直接连成一个实时闭环——**iPad 无需装任何 App、扫码即写、无需额外购买 API**（直接复用你现有的 Coding Agent）：

```mermaid
flowchart LR
    A["AI Agent\n(Claude Code / Cursor /\nAntigravity / Codex)"]
    B["DraftCast 本地服务\n(MCP stdio + HTTP/SSE + 二维码)"]
    C["iPad 浏览器 / PWA 全屏\n(Apple Pencil 画板 + KaTeX)"]

    A -- "1. push_problem（推题：Markdown + LaTeX + SVG）" --> B
    B -- "2. SSE 实时推送上屏" --> C
    C -- "3. 提交多页 Apple Pencil 手写过程\n（有疑问也可直接手写在纸上）" --> B
    B -- "4. wait_for_submission\n（直接返回内联 PNG 图像与元数据）" --> A
    A -- "5. push_feedback（推红笔分步批改 + 下一题）" --> B
    B -- "6. 平板实时弹出批改卡 + 自动归档错题本" --> C
```

---

## 核心特性

- **原生级 Apple Pencil 网页画板（零安装、零打字干扰、PWA 全屏）**
  - **双层矢量画布引擎**：二次贝塞尔压感平滑笔迹 + **无级笔迹粗细与压感灵敏度调节**（带实时笔锋预览浮层）+ **不破坏底纸网格的橡皮擦**（`destination-out`）+ 屏幕旋转不糊不裁切。
  - **GoodNotes 级荧光笔**：单路径平头防串珠绘制 + `destination-over` 垫在黑字墨迹下方不发灰，切换荧光笔自动切专业荧光四色板。
  - **真机实测打磨的 iPadOS 手感**：严格「仅 Pencil 书写」防手掌误触、屏蔽双击与双指缩放、**双指轻敲撤回 / 三指轻敲重做**、**4 种纸张底纹**（点阵 / 坐标方格 / 横线 / 空白）、多页草稿 + `IndexedDB` 本地防丢、iOS 风格 **⚙ 设置抽屉**；去掉所有打字框，拿笔就能专注解题或直接手写提问。
- **局域网扫码秒连（原生抗 Clash / Surge 代理假 IP）**
  - 内置**零外部依赖的纯 Python 二维码生成器**，同时输出终端字符二维码、桌面 `/qr` 扫码页以及无损 **`pair_qr.png`**（GUI 类 Agent 直接可用）。
  - 自动过滤 `198.18.0.0/15` 等代理 TUN 虚拟网卡，直出真实 Wi-Fi 局域网地址，并支持 `--secure` 一次性扫码配对。
- **富文本题面 + 结构化红笔批改**
  - 题干、折叠提示、批改卡片均支持 **Markdown + KaTeX 数学公式 + 内联 SVG 矢量配图**。
  - 实时 **SSE（Server-Sent Events）** 推送：提交后即时显示批改状态，AI 批改完自动弹出得分、分步 ✅/❌/⚠️ 红笔清单与手写原图放大对照。
- **自动错题本 + 一键导出 Markdown**
  - 按 `mastered` / `needs_review` / `retry` 自动归档薄弱题，iPad 右上角一键抽屉查看并跳转重练；一键导出含原题、真实手写扫描图和 AI 点评的 Markdown 复习册。
- **零依赖标准 MCP Server + 通用 Agent Skill**
  - 内置 [KaTeX 0.19.1](src/draftcast/web/vendor/LICENSE) 和本地字体，支持离线公式渲染。
  - 纯 Python 3.10+ 标准库即可运行（可选装 `Pillow` 用于多页纵向拼图）。
  - MCP 首次调用 `start_session` 且省略 `pack` 时默认新建会话，直接装用户本地课件/真题（不混入无关示例题）。
  - 自带 [`skills/draftcast/SKILL.md`](skills/draftcast/SKILL.md)，开箱即教各家 Agent 当好 1v1 苏格拉底式手写私教。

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

将 [`skills/draftcast/SKILL.md`](skills/draftcast/SKILL.md) 放入你的 Agent Skill 目录，然后把课程 PPT、作业或历年真题放进工作区，直接对 Agent 说：

> *“结合我的课件和历年真题，开一个 DraftCast iPad 手写刷题会话，从基础题开始一步步带我练。”*

---

## 配对、会话与备份

- 启用 `--secure` 后，在电脑本机打开 `http://127.0.0.1:8765/qr`。每个二维码可配对一次，刷新配对页获取新码。扫码后浏览器通过 Cookie 连接，服务重启后重新配对。CLI 推送时通过 `--token` 传入终端 Desktop 地址中的 token。省略 `--secure` 时，局域网设备可直接访问会话。
- MCP 首次启动默认新建会话，同一进程再次调用可查看当前会话。传入 `resume: true` 继续上次练习，`reset_problems: true` 或加载新题包会归档当前记录。使用 `session_ids` 中的编号作为 `resume_id` 可恢复指定记录。CLI 的 `start` 默认继续上次练习，传入 `--pack` 时新建。
- 等待工具按顺序返回未读事件。将 `submission_id` 传给 `push_feedback` 以关联本次手写，同题多次作答时必填。选择“手写提问”或“自由书写”发送疑问，答疑独立于评分。
- 每次提交最多 24 页，JSON 请求最大 32 MiB，每页最多 1200 万像素，总计最多 4000 万像素。所有页面按顺序交给 Agent。Pillow 用于生成额外的纵向拼图。
- 网页导出或运行 `draftcast export --output review.zip` 生成包含复习册和原图的 ZIP，解压后打开 `review.md`。直接导出 `.md` 时图片引用本机原图。
- 备份整个 `.draftcast/` 目录，其中包含 SQLite 数据库和手写原图。首次升级自动导入旧 JSON，原文件保留。

## 开发与测试

```bash
python -m pip install -e ".[dev]" playwright zxing-cpp
python -m playwright install chromium
python -m pytest -q
```

仅运行 Python 测试时可省略 Playwright。iPad 真机验收项目包括压感、防误触、双指撤销和三指重做、旋转屏幕、切换前后台及 Wi-Fi 断线恢复。

## 路线图

- [x] **v0.1**：零依赖局域网服务 + SSE + 终端/PNG 二维码 + 双层压感无级调节 iPad 画板 + 防串珠垫底荧光笔 + 双/三指撤回重做 + KaTeX/SVG + 标准 MCP Server + Agent Skill + 错题本导出
- [ ] **v0.2**：独立 **BYOK 模式**（普通学生填自己的 Gemini / OpenAI / 通义千问 VL / Ollama Key，无需 Coding Agent 也能独立使用）+ 笔尖涂抹擦除（Scribble-to-Erase）
- [ ] **v0.3**：红笔坐标圈注（直接在学生手写原图上高亮出错步骤）
- [ ] **v0.4**：错题本一键导出 Typst PDF 与 Anki `.apkg`

---

## 开源协议

[MIT](LICENSE)
