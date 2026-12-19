// ==================== i18n ====================
const I18N = {
  zh: {
    hidePanel: "收起题目",
    showPanel: "展开题目",
    mistakes: "错题本",
    submit: "提交手写批改",
    submitting: "正在上传…",
    hintSummary: "💡 思路提示 / 公式速查",
    aiFeedback: "AI 红笔批改",
    aiReviewing: "AI 正在阅读你的手写步骤并批改…",
    aiAnswering: "AI 正在回答你的追问…",
    compareInk: "查看本次提交的手写原图（点击放大）",
    askTitle: "原地追问（支持 iPad 语音听写）",
    askPlaceholder: "哪一步没懂？直接问 AI…",
    askBtn: "手写提问",
    saveError: "草稿保存失败，请先提交或保留此页面",
    scratch: "自由书写",
    toolPen: "✏️ 钢笔",
    toolHi: "🖍️ 荧光",
    toolErase: "🧹 橡皮",
    strokeWidthLabel: "笔迹粗细",
    pressureLabel: "压感灵敏度",
    paperDot: "点阵",
    paperGrid: "方格",
    paperRuled: "横线",
    paperBlank: "空白",
    pencilOn: "✏️ 仅 Pencil",
    pencilOff: "🖱️ 笔+触控",
    clearPage: "清页",
    addPage: "+ 加一页",
    notePlaceholder: "可选：给 AI 留一句话（例如：第 2 问不太确定）",
    mistakeTitle: "错题与待复习清单",
    noMistakes: "太棒了！目前没有待复习错题。",
    exportHint: "含原题、手写扫描与 AI 批改",
    exportBtn: "下载复习册 (ZIP)",
    live: "实时已连线",
    offline: "重连中…",
    waiting: "等待 AI 批改…",
    mastered: "✅ 已掌握",
    needs_review: "⚠️ 需复盘",
    retry: "❌ 建议重做",
    emptyCanvasToast: "当前画板还是空白，先写几笔再提交吧",
    submittedToast: "已发送给 AI，请稍候查看红笔批改",
    questionSentToast: "追问已发给 AI，请稍候",
    jumpToProblem: "跳到此题重练",
    watermarkPencil: "Apple Pencil 压感已开启 · 防手掌误触",
    watermarkDesktop: "桌面/触控模式 · 鼠标或手指均可书写",
    emptyProblemTitle: "已连接到 AI Agent",
    emptyProblemBody:
      "等待电脑端 AI 为你推送第一道练习题……你也可以直接把疑问写在右侧画布上提交。",
    settingsTitle: "设置",
    secGestures: "触控手势与手写笔",
    optTwoFingerUndo: "双指轻敲撤回",
    optTwoFingerUndoDesc: "双指轻点画布快速撤回上一笔（带防手掌误触过滤）",
    optThreeFingerRedo: "三指轻敲重做",
    optThreeFingerRedoDesc: "三指轻点画布恢复刚撤回的笔迹",
    optStylusBtn: "手写笔侧键 / 笔尾橡皮",
    optStylusBtnDesc: "自动响应笔尾橡皮端、侧键切换及原生壳 App 桥接双击",
    pencilApiNote:
      "说明：iPadOS Safari 暂未向网页开放 Apple Pencil 笔身轻点两下（UIPencilInteraction）系统接口，浏览器内无法直接捕获笔身双击；已预留原生壳 App 桥接接口，其他带侧键/笔尾橡皮的手写笔开箱可用。",
    secCanvas: "书写与显示",
    optPencilOnly: "仅 Apple Pencil 书写",
    optPencilOnlyDesc: "忽略手指涂写以彻底防手掌误触（桌面端可关闭用鼠标写）",
    optWatermark: "显示画布状态提示",
    optWatermarkDesc: "在画布右上角显示压感与防误触状态",
    secInterface: "界面",
    optLang: "界面语言",
    toastUndo: "↶ 已撤回",
    toastUndoEmpty: "已到最初步骤",
    toastRedo: "↷ 已重做",
    toastRedoEmpty: "没有可重做的笔迹",
    toastSwitchedEraser: "🧹 已切换为橡皮",
    toastSwitchedPen: "✏️ 已切回钢笔",
    toastSwitchedHi: "🖍️ 已切回荧光笔",
  },
  en: {
    hidePanel: "Hide Problem",
    showPanel: "Show Problem",
    mistakes: "Mistakes",
    submit: "Submit Ink",
    submitting: "Uploading…",
    hintSummary: "💡 Hint / Formula Sheet",
    aiFeedback: "AI Red-Pen Grading",
    aiReviewing: "AI is inspecting your handwritten steps…",
    aiAnswering: "AI is answering your question…",
    compareInk: "Inspect submitted handwriting (tap to zoom)",
    askTitle: "Follow-up Question (supports iPad dictation)",
    askPlaceholder: "Stuck on a step? Ask your AI tutor…",
    askBtn: "Ask in ink",
    saveError: "Draft not saved. Submit or keep this page open.",
    scratch: "Scratchpad",
    toolPen: "✏️ Pen",
    toolHi: "🖍️ Highlight",
    toolErase: "🧹 Eraser",
    strokeWidthLabel: "Stroke Width",
    pressureLabel: "Pressure Sensitivity",
    paperDot: "Dots",
    paperGrid: "Grid",
    paperRuled: "Ruled",
    paperBlank: "Blank",
    pencilOn: "✏️ Pencil Only",
    pencilOff: "🖱️ Pen + Touch",
    clearPage: "Clear",
    addPage: "+ Page",
    notePlaceholder: "Optional note for AI (e.g. unsure about step 2)",
    mistakeTitle: "Mistake Notebook",
    noMistakes: "All clear! No mistakes queued for review.",
    exportHint: "Includes problems, scans & critiques",
    exportBtn: "Download ZIP",
    live: "Live SSE",
    offline: "Reconnecting…",
    waiting: "AI Grading…",
    mastered: "✅ Mastered",
    needs_review: "⚠️ Needs Review",
    retry: "❌ Retry",
    emptyCanvasToast: "Canvas is blank — write your steps before submitting.",
    submittedToast: "Handwriting sent to AI for grading!",
    questionSentToast: "Follow-up sent to AI!",
    jumpToProblem: "Practice Again",
    watermarkPencil: "Apple Pencil Pressure Ink · Palm Rejection ON",
    watermarkDesktop: "Pointer + Touch Mode · Draw with mouse or stylus",
    emptyProblemTitle: "Connected to AI Agent",
    emptyProblemBody:
      "Waiting for your AI agent to cast the first problem… You can also handwrite anything on the canvas and tap Submit.",
    settingsTitle: "Settings",
    secGestures: "Touch Gestures & Stylus",
    optTwoFingerUndo: "Two-Finger Tap to Undo",
    optTwoFingerUndoDesc: "Tap canvas with two fingers to undo (palm-filtered)",
    optThreeFingerRedo: "Three-Finger Tap to Redo",
    optThreeFingerRedoDesc: "Tap canvas with three fingers to redo",
    optStylusBtn: "Stylus Barrel Button / Tail Eraser",
    optStylusBtnDesc:
      "Supports W3C stylus eraser tips, side buttons & native WKWebView bridge",
    pencilApiNote:
      "Note: iPadOS Safari does not expose Apple Pencil's barrel double-tap (UIPencilInteraction) to web pages. Stylus side buttons/tail erasers and native WKWebView bridge hooks are supported.",
    secCanvas: "Canvas & Input",
    optPencilOnly: "Apple Pencil Only",
    optPencilOnlyDesc:
      "Ignore finger ink for strict palm rejection (disable on desktop)",
    optWatermark: "Show Canvas Status Hint",
    optWatermarkDesc: "Display input mode hint at top-right corner of canvas",
    secInterface: "Interface",
    optLang: "Language",
    toastUndo: "↶ Undo",
    toastUndoEmpty: "Nothing to undo",
    toastRedo: "↷ Redo",
    toastRedoEmpty: "Nothing to redo",
    toastSwitchedEraser: "🧹 Eraser",
    toastSwitchedPen: "✏️ Pen",
    toastSwitchedHi: "🖍️ Highlighter",
  },
};

const urlParams = new URLSearchParams(location.search);

const DESKTOP_MODE = urlParams.get("desktop") === "1";

let lang = (navigator.language || "").toLowerCase().startsWith("zh")
  ? "zh"
  : "en";
const t = (k) => (I18N[lang] && I18N[lang][k]) || I18N.en[k] || k;

function applyI18n() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key) el.textContent = t(key);
  });
  document
    .getElementById("langZhBtn")
    .classList.toggle("active", lang === "zh");
  document
    .getElementById("langEnBtn")
    .classList.toggle("active", lang === "en");
  document.getElementById("togglePanelBtn").querySelector("span").textContent =
    document.getElementById("leftPane").classList.contains("hidden")
      ? t("showPanel")
      : t("hidePanel");
  updateCanvasHints();
  renderStatus();
  if (appState) {
    renderProblemsSelect(appState);
    renderActiveProblem(appState);
    renderFeedback(appState);
    renderMistakes(appState.mistakes || []);
  }
}

function apiUrl(path) {
  return path;
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.remove("show"), 2600);
}

// ==================== Markdown + KaTeX Renderer ====================
function escapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function renderMathText(raw) {
  if (!raw) return "";
  const placeholders = [];
  const stash = (html) => {
    const idx = placeholders.length;
    placeholders.push(html);
    return `\u0000MATH${idx}\u0000`;
  };

  let src = String(raw);

  // 1. Stash fenced code blocks first so $ inside code isn't touched
  src = src.replace(/```([\w-]*)\n([\s\S]*?)```/g, (_, _lang, code) =>
    stash(`<pre><code>${escapeHtml(code.trimEnd())}</code></pre>`),
  );

  src = src.replace(/`([^`\n]+)`/g, (_, code) =>
    stash(`<code>${escapeHtml(code)}</code>`),
  );
  // 2. Display math $$...$$
  src = src.replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => {
    if (window.katex) {
      try {
        return stash(
          window.katex.renderToString(tex.trim(), {
            displayMode: true,
            throwOnError: false,
          }),
        );
      } catch {}
    }
    return stash(`<pre><code>${escapeHtml(tex.trim())}</code></pre>`);
  });

  // 3. Inline math $...$
  src = src.replace(/(^|[^\\])\$([^\n$]+?)\$/g, (m, pre, tex) => {
    if (window.katex) {
      try {
        return (
          pre +
          stash(
            window.katex.renderToString(tex.trim(), {
              displayMode: false,
              throwOnError: false,
            }),
          )
        );
      } catch {}
    }
    return pre + stash(`<code>${escapeHtml(tex.trim())}</code>`);
  });

  // Escape remaining HTML safely
  src = escapeHtml(src);

  // Bold & italic
  src = src.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  src = src.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");

  // Split paragraphs & lists
  const lines = src.split("\n");
  const out = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      out.push("</ul>");
      inUl = false;
    }
    if (inOl) {
      out.push("</ol>");
      inOl = false;
    }
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      closeLists();
      continue;
    }
    const ulMatch = trimmed.match(/^[-*]\s+(.*)$/);
    const olMatch = trimmed.match(/^\d+\.\s+(.*)$/);
    const bqMatch = trimmed.match(/^&gt;\s?(.*)$/);
    if (ulMatch) {
      if (inOl) {
        out.push("</ol>");
        inOl = false;
      }
      if (!inUl) {
        out.push("<ul>");
        inUl = true;
      }
      out.push(`<li>${ulMatch[1]}</li>`);
    } else if (olMatch) {
      if (inUl) {
        out.push("</ul>");
        inUl = false;
      }
      if (!inOl) {
        out.push("<ol>");
        inOl = true;
      }
      out.push(`<li>${olMatch[1]}</li>`);
    } else if (bqMatch) {
      closeLists();
      out.push(`<blockquote>${bqMatch[1]}</blockquote>`);
    } else {
      closeLists();
      out.push(`<p>${trimmed}</p>`);
    }
  }
  closeLists();

  let html = out.join("");
  html = html.replace(
    /\u0000MATH(\d+)\u0000/g,
    (_, idx) => placeholders[Number(idx)] || "",
  );
  return html;
}
