// ==================== Vector Ink Canvas Engine ====================
const paperCanvas = document.getElementById("paperLayer");
const paperCtx = paperCanvas.getContext("2d");
const canvas = document.getElementById("pad");
const ctx = canvas.getContext("2d");
const stage = document.getElementById("canvasStage");

const lectureStage = document.getElementById("lectureStage");
const lectureScroll = document.getElementById("lectureScroll");
const lectureWrap = document.getElementById("lectureAnnotateWrap");
const lectureCanvas = document.getElementById("lectureInk");
const lectureCtx = lectureCanvas.getContext("2d");

let isLectureMode = false;
let lectureInteractMode = "annotate"; // "annotate" | "scroll"

function isLectureProblem(prob) {
  if (!prob) return false;
  if (String(prob.kind || "").toLowerCase() === "lecture") return true;
  return (
    Array.isArray(prob.tags) &&
    prob.tags.some((tg) => /^(lecture|讲义|notes?)$/i.test(String(tg).trim()))
  );
}

function getActiveCanvas() {
  return isLectureMode ? lectureCanvas : canvas;
}

function getActiveCtx() {
  return isLectureMode ? lectureCtx : ctx;
}

const isTouchDevice = "ontouchstart" in window || navigator.maxTouchPoints > 0;

function loadSettings() {
  try {
    const raw = localStorage.getItem("draftcast_settings_v1");
    if (raw) return JSON.parse(raw);
  } catch {}
  return {};
}
const savedSettings = loadSettings();
const settings = {
  twoFingerUndo:
    savedSettings.twoFingerUndo !== undefined
      ? !!savedSettings.twoFingerUndo
      : true,
  threeFingerRedo:
    savedSettings.threeFingerRedo !== undefined
      ? !!savedSettings.threeFingerRedo
      : true,
  stylusButtons:
    savedSettings.stylusButtons !== undefined
      ? !!savedSettings.stylusButtons
      : true,
  showWatermark:
    savedSettings.showWatermark !== undefined
      ? !!savedSettings.showWatermark
      : true,
  pencilOnly: DESKTOP_MODE
    ? false
    : savedSettings.pencilOnly !== undefined
      ? !!savedSettings.pencilOnly
      : isTouchDevice,
};
if (savedSettings.lang === "zh" || savedSettings.lang === "en") {
  lang = savedSettings.lang;
}

function saveSettings() {
  try {
    localStorage.setItem(
      "draftcast_settings_v1",
      JSON.stringify({ ...settings, lang }),
    );
  } catch {}
}

let pencilOnly = settings.pencilOnly;
let lastDrawTool = "pen"; // remembers pen vs highlighter when toggling eraser

const PEN_COLORS = ["#0f172a", "#1d4ed8", "#dc2626", "#15803d"];
const HI_COLORS = ["#facc15", "#38bdf8", "#fb7185", "#4ade80"];
const SIZE_LIMITS = {
  pen: { min: 0.8, max: 12.0, step: 0.2 },
  highlighter: { min: 8, max: 38, step: 1 },
  eraser: { min: 8, max: 52, step: 1 },
  lasso: { min: 2.0, max: 6.0, step: 0.5 },
};

function loadPenPrefs() {
  try {
    const raw = localStorage.getItem("draftcast_pen_prefs_v1");
    if (raw) return JSON.parse(raw);
  } catch {}
  return {};
}
const savedPrefs = loadPenPrefs();

let currentTool = "pen"; // pen | highlighter | eraser
let penColorIdx = Number.isInteger(savedPrefs.penColorIdx)
  ? savedPrefs.penColorIdx
  : 0;
let hiColorIdx = Number.isInteger(savedPrefs.hiColorIdx)
  ? savedPrefs.hiColorIdx
  : 0;
let toolSizes = {
  pen: Number(savedPrefs.penSize) || 3.2,
  highlighter: Number(savedPrefs.hiSize) || 18,
  eraser: Number(savedPrefs.eraserSize) || 22,
  lasso: Number(savedPrefs.lassoSize) || 3.0,
};
let pressureSensitivity =
  typeof savedPrefs.pressure === "number"
    ? Math.min(1, Math.max(0, savedPrefs.pressure))
    : 0.55;
let currentPaper = "dot"; // dot | grid | ruled | blank

function activeColor() {
  if (currentTool === "lasso") return "#e11d48";
  return currentTool === "highlighter"
    ? HI_COLORS[hiColorIdx]
    : PEN_COLORS[penColorIdx];
}
function activeSize() {
  return toolSizes[currentTool];
}
function savePenPrefs() {
  try {
    localStorage.setItem(
      "draftcast_pen_prefs_v1",
      JSON.stringify({
        penColorIdx,
        hiColorIdx,
        penSize: toolSizes.pen,
        hiSize: toolSizes.highlighter,
        eraserSize: toolSizes.eraser,
        pressure: pressureSensitivity,
      }),
    );
  } catch {}
}

// Per-problem multi-page vector stroke storage
// pages = [ { strokes: [ { tool, color, size, pressure, points: [[x,y,p], ...] } ], redo: [] } ]
let pages = [{ strokes: [], redo: [] }];
let pageIndex = 0;
let activeProblemId = "";
let activeStroke = null;
let activePointerId = null;

let viewScale = 1;
const cachedInk = document.createElement("canvas");
let framePending = false;

function newPage() {
  if (
    isLectureMode &&
    lectureWrap &&
    lectureWrap.clientWidth &&
    lectureWrap.clientHeight
  ) {
    return {
      width: lectureWrap.clientWidth,
      height: lectureWrap.clientHeight,
      paper: "lecture",
      strokes: [],
      redo: [],
    };
  }
  return {
    width: stage.clientWidth || 640,
    height: stage.clientHeight || 480,
    paper: currentPaper,
    strokes: [],
    redo: [],
  };
}

function resizeCanvas() {
  const pg = pages[pageIndex];
  if (!pg) return;

  if (isLectureMode) {
    const w = lectureWrap.clientWidth;
    const h = lectureWrap.clientHeight;
    if (!w || !h) return;
    if (
      !pg.width ||
      !pg.height ||
      (!pg.strokes.length && !activeStroke && !pg.redo.length && !pg.cleared)
    ) {
      pg.width = w;
      pg.height = h;
      pg.paper = "lecture";
    }
    const dpr = Math.min(
      window.devicePixelRatio || 1,
      2.2,
      Math.sqrt(12000000 / Math.max(1, w * h)),
    );
    for (const layer of [lectureCanvas, cachedInk]) {
      layer.width = Math.max(1, Math.round(w * dpr));
      layer.height = Math.max(1, Math.round(h * dpr));
      layer
        .getContext("2d")
        .setTransform(
          layer.width / pg.width,
          0,
          0,
          layer.height / pg.height,
          0,
          0,
        );
    }
    lectureCanvas.style.width = w + "px";
    lectureCanvas.style.height = h + "px";
    redraw();
    return;
  }

  if (!stage.clientWidth || !stage.clientHeight) return;
  if (
    !pg.width ||
    (!pg.strokes.length && !activeStroke && !pg.redo.length && !pg.cleared)
  ) {
    pg.width = stage.clientWidth;
    pg.height = stage.clientHeight;
  }
  viewScale = Math.min(
    stage.clientWidth / pg.width,
    stage.clientHeight / pg.height,
  );
  const width = pg.width * viewScale,
    height = pg.height * viewScale;
  const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
  for (const layer of [paperCanvas, canvas, cachedInk]) {
    layer.width = Math.max(1, Math.round(width * dpr));
    layer.height = Math.max(1, Math.round(height * dpr));
    Object.assign(layer.style, {
      width: width + "px",
      height: height + "px",
      left: (stage.clientWidth - width) / 2 + "px",
      top: (stage.clientHeight - height) / 2 + "px",
    });
    layer
      .getContext("2d")
      .setTransform(
        layer.width / pg.width,
        0,
        0,
        layer.height / pg.height,
        0,
        0,
      );
  }
  currentPaper =
    pg.paper && pg.paper !== "lecture" ? pg.paper : currentPaper;
  document
    .querySelectorAll("[data-paper]")
    .forEach((b) =>
      b.classList.toggle("active", b.dataset.paper === currentPaper),
    );
  redrawPaper();
  redraw();
}

function redrawPaper() {
  const pg = pages[pageIndex];
  drawPaper(paperCtx, pg.width, pg.height, currentPaper);
}

function drawPaper(targetCtx, width, height, paper) {
  targetCtx.save();
  // Always wipe the entire backing bitmap in physical pixels to prevent any edge residue
  targetCtx.setTransform(1, 0, 0, 1, 0, 0);
  targetCtx.fillStyle = "#ffffff";
  targetCtx.fillRect(0, 0, targetCtx.canvas.width, targetCtx.canvas.height);
  targetCtx.restore();

  targetCtx.save();
  targetCtx.fillStyle = "#ffffff";
  targetCtx.fillRect(0, 0, width, height);

  if (paper === "dot") {
    targetCtx.fillStyle = "#cbd5e1";
    const step = 24;
    for (let y = step; y < height; y += step) {
      for (let x = step; x < width; x += step) {
        targetCtx.beginPath();
        targetCtx.arc(x, y, 1.05, 0, Math.PI * 2);
        targetCtx.fill();
      }
    }
  } else if (paper === "grid") {
    targetCtx.strokeStyle = "#e2e8f0";
    targetCtx.lineWidth = 0.85;
    const step = 26;
    targetCtx.beginPath();
    for (let x = step; x < width; x += step) {
      targetCtx.moveTo(x, 0);
      targetCtx.lineTo(x, height);
    }
    for (let y = step; y < height; y += step) {
      targetCtx.moveTo(0, y);
      targetCtx.lineTo(width, y);
    }
    targetCtx.stroke();
  } else if (paper === "ruled") {
    targetCtx.strokeStyle = "#e2e8f0";
    targetCtx.lineWidth = 1;
    const step = 34;
    targetCtx.beginPath();
    for (let y = 44; y < height; y += step) {
      targetCtx.moveTo(18, y);
      targetCtx.lineTo(width - 18, y);
    }
    targetCtx.stroke();
  }
  targetCtx.restore();
}

function traceContinuousSmoothPath(targetCtx, pts) {
  targetCtx.beginPath();
  targetCtx.moveTo(pts[0][0], pts[0][1]);
  if (pts.length === 2) {
    targetCtx.lineTo(pts[1][0], pts[1][1]);
    return;
  }
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i][0] + pts[i + 1][0]) / 2;
    const my = (pts[i][1] + pts[i + 1][1]) / 2;
    targetCtx.quadraticCurveTo(pts[i][0], pts[i][1], mx, my);
  }
  const last = pts[pts.length - 1];
  targetCtx.lineTo(last[0], last[1]);
}

function drawStroke(targetCtx, stroke) {
  const pts = stroke.points;
  if (!pts || pts.length === 0) return;

  targetCtx.save();

  // 1. Eraser: single smooth continuous destination-out path (never harms paper layer)
  if (stroke.tool === "eraser") {
    targetCtx.globalCompositeOperation = "destination-out";
    targetCtx.strokeStyle = "rgba(0,0,0,1)";
    targetCtx.fillStyle = "rgba(0,0,0,1)";
    targetCtx.globalAlpha = 1.0;
    targetCtx.lineCap = "round";
    targetCtx.lineJoin = "round";
    targetCtx.lineWidth = Math.max(4, stroke.size);
    if (pts.length === 1) {
      targetCtx.beginPath();
      targetCtx.arc(
        pts[0][0],
        pts[0][1],
        targetCtx.lineWidth / 2,
        0,
        Math.PI * 2,
      );
      targetCtx.fill();
    } else {
      traceContinuousSmoothPath(targetCtx, pts);
      targetCtx.stroke();
    }
    targetCtx.restore();
    return;
  }

  // 2. Highlighter: single continuous chisel path composited BEHIND pen ink (destination-over)
  //    -> 100% uniform translucent tint, ZERO beaded dot overlap, NEVER washes out black ink!
  if (stroke.tool === "highlighter") {
    targetCtx.globalCompositeOperation = "destination-over";
    targetCtx.strokeStyle = stroke.color;
    targetCtx.fillStyle = stroke.color;
    targetCtx.globalAlpha = 0.38;
    targetCtx.lineCap = "butt";
    targetCtx.lineJoin = "round";
    targetCtx.lineWidth = Math.max(6, stroke.size);
    if (pts.length === 1) {
      const w = targetCtx.lineWidth;
      targetCtx.fillRect(pts[0][0] - w * 0.35, pts[0][1] - w / 2, w * 0.7, w);
    } else {
      traceContinuousSmoothPath(targetCtx, pts);
      targetCtx.stroke();
    }
    targetCtx.restore();
    return;
  }

  // 3. Pen: smooth quadratic midpoint spline with tunable Apple Pencil pressure sensitivity
  targetCtx.globalCompositeOperation = "source-over";
  targetCtx.strokeStyle = stroke.color;
  targetCtx.fillStyle = stroke.color;
  targetCtx.globalAlpha = 1.0;
  targetCtx.lineCap = "round";
  targetCtx.lineJoin = "round";

  const sens = typeof stroke.pressure === "number" ? stroke.pressure : 0.55;
  const baseWidth = Math.max(0.6, stroke.size);
  const widthForP = (p) =>
    Math.max(0.6, baseWidth * (1 - sens + sens * (0.28 + 1.32 * p)));

  if (pts.length === 1) {
    const [x, y, p] = pts[0];
    targetCtx.beginPath();
    targetCtx.arc(x, y, widthForP(p) / 2, 0, Math.PI * 2);
    targetCtx.fill();
    targetCtx.restore();
    return;
  }

  // Fast path when pressure sensitivity == 0% (pure monoline single continuous path)
  if (sens <= 0.01) {
    targetCtx.lineWidth = baseWidth;
    traceContinuousSmoothPath(targetCtx, pts);
    targetCtx.stroke();
    targetCtx.restore();
    return;
  }

  for (let i = 1; i < pts.length; i++) {
    const prev = pts[i - 1];
    const curr = pts[i];
    const next = pts[Math.min(i + 1, pts.length - 1)];

    const mid1x = i === 1 ? prev[0] : (prev[0] + curr[0]) / 2;
    const mid1y = i === 1 ? prev[1] : (prev[1] + curr[1]) / 2;
    const mid2x = i === pts.length - 1 ? curr[0] : (curr[0] + next[0]) / 2;
    const mid2y = i === pts.length - 1 ? curr[1] : (curr[1] + next[1]) / 2;

    targetCtx.lineWidth = widthForP(curr[2]);
    targetCtx.beginPath();
    targetCtx.moveTo(mid1x, mid1y);
    targetCtx.quadraticCurveTo(curr[0], curr[1], mid2x, mid2y);
    targetCtx.stroke();
  }
  targetCtx.restore();
}

// Temporary freehand question-lasso strokes in Lecture Mode (kept separate from saved notes)
let lassoStrokes = [];

function clearLassoStrokes() {
  lassoStrokes = [];
  if (typeof hideLassoAskPopover === "function") hideLassoAskPopover();
  if (isLectureMode) paintActive();
}

function getLassoBounds() {
  if (!lassoStrokes.length) return null;
  let minX = Infinity,
    minY = Infinity,
    maxX = -Infinity,
    maxY = -Infinity;
  for (const s of lassoStrokes) {
    for (const pt of s.points) {
      if (pt[0] < minX) minX = pt[0];
      if (pt[1] < minY) minY = pt[1];
      if (pt[0] > maxX) maxX = pt[0];
      if (pt[1] > maxY) maxY = pt[1];
    }
  }
  if (!Number.isFinite(minX)) return null;
  return { minX, minY, maxX, maxY };
}

function drawLassoStroke(targetCtx, stroke) {
  const pts = stroke.points;
  if (!pts || pts.length === 0) return;
  const baseW = Math.max(2, stroke.size || 3.0);

  targetCtx.save();
  targetCtx.globalCompositeOperation = "source-over";
  targetCtx.lineCap = "round";
  targetCtx.lineJoin = "round";

  // 1. Soft rose translucent halo so circled area stands out vividly without obscuring text
  targetCtx.strokeStyle = "rgba(225, 29, 72, 0.16)";
  targetCtx.lineWidth = baseW * 3.4;
  if (pts.length === 1) {
    targetCtx.beginPath();
    targetCtx.arc(pts[0][0], pts[0][1], baseW * 1.8, 0, Math.PI * 2);
    targetCtx.fillStyle = "rgba(225, 29, 72, 0.2)";
    targetCtx.fill();
  } else {
    traceContinuousSmoothPath(targetCtx, pts);
    targetCtx.stroke();
  }

  // 2. Crisp dashed crimson contour
  targetCtx.strokeStyle = "#e11d48";
  targetCtx.lineWidth = baseW;
  targetCtx.setLineDash([8, 5]);
  if (pts.length === 1) {
    targetCtx.setLineDash([]);
    targetCtx.beginPath();
    targetCtx.arc(pts[0][0], pts[0][1], baseW * 0.7, 0, Math.PI * 2);
    targetCtx.fillStyle = "#e11d48";
    targetCtx.fill();
  } else {
    traceContinuousSmoothPath(targetCtx, pts);
    targetCtx.stroke();
  }
  targetCtx.restore();
}

function paintActive() {
  framePending = false;
  const targetCanvas = getActiveCanvas();
  const targetCtx = getActiveCtx();
  targetCtx.save();
  targetCtx.setTransform(1, 0, 0, 1, 0, 0);
  targetCtx.clearRect(0, 0, targetCanvas.width, targetCanvas.height);
  targetCtx.drawImage(cachedInk, 0, 0);
  targetCtx.restore();
  if (isLectureMode && lassoStrokes.length) {
    for (const ls of lassoStrokes) drawLassoStroke(targetCtx, ls);
  }
  if (activeStroke) {
    if (activeStroke.tool === "lasso") drawLassoStroke(targetCtx, activeStroke);
    else drawStroke(targetCtx, activeStroke);
  }
}

function redraw() {
  const pg = pages[pageIndex];
  if (!pg) return;
  const cache = cachedInk.getContext("2d");
  cache.clearRect(0, 0, pg.width, pg.height);
  for (const stroke of pg.strokes) drawStroke(cache, stroke);
  paintActive();
}

function pointerAllowed(e) {
  if (pencilOnly) {
    return e.pointerType === "pen";
  }
  return true;
}

function getPoint(e) {
  let x, y;
  if (isLectureMode) {
    const rect = lectureCanvas.getBoundingClientRect();
    const pg = pages[pageIndex];
    x = ((e.clientX - rect.left) / Math.max(1, rect.width)) * pg.width;
    y = ((e.clientY - rect.top) / Math.max(1, rect.height)) * pg.height;
  } else {
    const rect = canvas.getBoundingClientRect();
    x = (e.clientX - rect.left) / viewScale;
    y = (e.clientY - rect.top) / viewScale;
  }
  let p = typeof e.pressure === "number" && e.pressure > 0 ? e.pressure : 0.5;
  if (e.pointerType !== "pen") p = 0.52;
  return [x, y, Math.min(1, Math.max(0.15, p))];
}

function renderPageToPngDataUrl(pg) {
  const w = pg.width,
    h = pg.height;
  const scale = Math.min(1.6, Math.sqrt(11000000 / (w * h)));
  const out = document.createElement("canvas");
  out.width = Math.round(w * scale);
  out.height = Math.round(h * scale);
  const octx = out.getContext("2d");
  octx.scale(scale, scale);
  drawPaper(octx, w, h, pg.paper || "dot");

  const ink = document.createElement("canvas");
  ink.width = out.width;
  ink.height = out.height;
  const ictx = ink.getContext("2d");
  ictx.scale(scale, scale);
  for (const s of pg.strokes) {
    drawStroke(ictx, s);
  }
  octx.setTransform(1, 0, 0, 1, 0, 0);
  octx.drawImage(ink, 0, 0);
  const url = out.toDataURL("image/png");
  ink.width = out.width = 0;
  if (!url.startsWith("data:image/png")) throw Error("Image export failed");
  return url;
}

// ==================== High-Fidelity Pure-Canvas Lecture + Ink Composite Exporter ====================
function _isVisibleColor(color) {
  if (!color || color === "transparent") return false;
  const m = color.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,/\s]+([\d.]+))?/i);
  if (!m) return true;
  if (m[4] !== undefined && parseFloat(m[4]) <= 0.001) return false;
  return true;
}

function _fillRoundedRect(targetCtx, x, y, w, h, r) {
  const rad = Math.min(r || 0, w / 2, h / 2);
  if (rad <= 0.5) {
    targetCtx.fillRect(x, y, w, h);
    return;
  }
  targetCtx.beginPath();
  if (typeof targetCtx.roundRect === "function") {
    targetCtx.roundRect(x, y, w, h, rad);
  } else {
    targetCtx.moveTo(x + rad, y);
    targetCtx.arcTo(x + w, y, x + w, y + h, rad);
    targetCtx.arcTo(x + w, y + h, x, y + h, rad);
    targetCtx.arcTo(x, y + h, x, y, rad);
    targetCtx.arcTo(x, y, x + w, y, rad);
    targetCtx.closePath();
  }
  targetCtx.fill();
}

async function _preloadInlineSvgs(rootEl) {
  const map = new Map();
  const svgs = Array.from(rootEl.querySelectorAll("svg"));
  await Promise.all(
    svgs.map(async (svg) => {
      if (svg.closest(".katex-mathml")) return;
      const rect = svg.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      try {
        const clone = svg.cloneNode(true);
        const cs = getComputedStyle(svg);
        clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
        clone.setAttribute("width", String(rect.width));
        clone.setAttribute("height", String(rect.height));
        if (!clone.getAttribute("fill") && cs.color) {
          clone.setAttribute("fill", cs.color);
        }
        const serialized = new XMLSerializer().serializeToString(clone);
        const img = new Image();
        img.src =
          "data:image/svg+xml;charset=utf-8," + encodeURIComponent(serialized);
        await img.decode();
        map.set(svg, img);
      } catch {}
    }),
  );
  return map;
}

function _extractTextLines(textNode, cs, wrapRect) {
  const raw = textNode.nodeValue || "";
  if (!/\S/.test(raw)) return [];
  const isPre = cs.whiteSpace === "pre" || cs.whiteSpace === "pre-wrap";
  const range = document.createRange();

  if (isPre) {
    const lines = [];
    let offset = 0;
    const parts = raw.split("\n");
    for (const part of parts) {
      const end = offset + part.length;
      if (part.length > 0 && /\S/.test(part)) {
        range.setStart(textNode, offset);
        range.setEnd(textNode, end);
        const r = range.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          lines.push({
            text: part,
            rx: r.left - wrapRect.left,
            ry: r.top - wrapRect.top,
            rw: r.width,
            rh: r.height,
          });
        }
      }
      offset = end + 1;
    }
    return lines;
  }

  range.selectNodeContents(textNode);
  const allRects = range.getClientRects();
  if (!allRects.length) return [];
  if (allRects.length === 1) {
    const r = allRects[0];
    if (r.width <= 0 || r.height <= 0) return [];
    const txt = raw.replace(/\s+/g, " ");
    if (!txt.trim()) return [];
    return [
      {
        text: txt,
        rx: r.left - wrapRect.left,
        ry: r.top - wrapRect.top,
        rw: r.width,
        rh: r.height,
      },
    ];
  }

  const lines = [];
  let pos = 0;
  const len = raw.length;
  while (pos < len) {
    while (pos < len && /\s/.test(raw[pos]) && raw[pos] !== "\u00a0") pos++;
    if (pos >= len) break;
    range.setStart(textNode, pos);
    range.setEnd(textNode, Math.min(len, pos + 1));
    const firstRect = range.getClientRects()[0];
    if (!firstRect) {
      pos++;
      continue;
    }
    const lineTop = firstRect.top;
    const tol = Math.max(4, firstRect.height * 0.45);
    let lo = pos + 1,
      hi = len,
      best = pos + 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      range.setStart(textNode, pos);
      range.setEnd(textNode, mid);
      const rects = range.getClientRects();
      const sameLine =
        rects.length <= 1 || Math.abs(rects[rects.length - 1].top - lineTop) < tol;
      if (sameLine) {
        best = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    range.setStart(textNode, pos);
    range.setEnd(textNode, best);
    const r = range.getBoundingClientRect();
    const chunk = raw.slice(pos, best).replace(/\s+/g, " ").trimEnd();
    if (chunk && r.width > 0 && r.height > 0) {
      lines.push({
        text: chunk,
        rx: r.left - wrapRect.left,
        ry: r.top - wrapRect.top,
        rw: r.width,
        rh: r.height,
      });
    }
    pos = best;
  }
  return lines;
}

async function renderLectureToPngDataUrls(wrapEl, pg, opts = {}) {
  const wrapRect = wrapEl.getBoundingClientRect();
  const w = Math.max(1, Math.round(wrapRect.width));
  const h = Math.max(1, Math.round(wrapRect.height));

  // Ensure diagram images & inline KaTeX SVGs are decoded before drawing
  const imgs = Array.from(wrapEl.querySelectorAll("img"));
  await Promise.all(
    imgs.map((img) =>
      img.complete ? Promise.resolve() : img.decode().catch(() => {}),
    ),
  );
  const inlineSvgMap = await _preloadInlineSvgs(wrapEl);

  // Build vertical slices (≤ 1400 logical px each, max 24 pages)
  const SLICE_H = 1400;
  const allSlices = [];
  for (let y0 = 0; y0 < h && allSlices.length < 24; y0 += SLICE_H) {
    allSlices.push({ y0, y1: Math.min(h, y0 + SLICE_H) });
  }
  if (!allSlices.length) allSlices.push({ y0: 0, y1: h });

  const extraStrokes = Array.isArray(opts.extraStrokes) ? opts.extraStrokes : [];
  let activeSlices = allSlices;
  if (opts.firstPageOnly) {
    activeSlices = [allSlices[0]];
  } else if (opts.strokesOnly && allSlices.length > 2) {
    const focusStrokes = extraStrokes.length
      ? extraStrokes
      : (pg && pg.strokes) || [];
    if (focusStrokes.length > 0) {
      const scaleY = h / Math.max(1, (pg && pg.height) || h);
      let minY = Infinity,
        maxY = -Infinity;
      for (const s of focusStrokes) {
        for (const pt of s.points) {
          const py = pt[1] * scaleY;
          if (py < minY) minY = py;
          if (py > maxY) maxY = py;
        }
      }
      const filtered = allSlices.filter(
        (sl) => sl.y1 >= minY - 160 && sl.y0 <= maxY + 160,
      );
      if (filtered.length) activeSlices = filtered;
    }
  }

  // Collect visible DOM boxes, list markers, and text runs once
  const boxes = [];
  const markers = [];
  const olCounters = new Map();
  for (const el of wrapEl.querySelectorAll("*")) {
    if (
      el.id === "lectureInk" ||
      el.id === "lassoAskPopover" ||
      el.closest("#lassoAskPopover") ||
      el.closest(".quiz-blank-actions") ||
      el.closest(".katex-mathml") ||
      (el.tagName !== "svg" && el.closest("svg"))
    ) {
      continue;
    }
    const cs = getComputedStyle(el);
    if (
      cs.display === "none" ||
      cs.visibility === "hidden" ||
      parseFloat(cs.opacity) <= 0.01
    ) {
      continue;
    }
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const rx = r.left - wrapRect.left;
    const ry = r.top - wrapRect.top;
    boxes.push({ el, cs, rx, ry, rw: r.width, rh: r.height });

    if (el.tagName === "LI") {
      const parent = el.parentElement;
      const isOl = parent && parent.tagName === "OL";
      let label = "•";
      if (isOl) {
        const base = parseInt(parent.getAttribute("start") || "1", 10) || 1;
        const idx = olCounters.has(parent) ? olCounters.get(parent) + 1 : base;
        olCounters.set(parent, idx);
        label = `${idx}.`;
      }
      const fs = parseFloat(cs.fontSize) || 15;
      const lh = parseFloat(cs.lineHeight) || fs * 1.5;
      markers.push({
        text: label,
        x: rx - (isOl ? 18 : 13),
        y: ry + Math.min(lh * 0.52, fs * 0.85),
        font: `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`,
        color: cs.color || "#0f172a",
      });
    }
  }

  const textRuns = [];
  const walker = document.createTreeWalker(wrapEl, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const parent = node.parentElement;
    if (
      !parent ||
      parent.closest(".katex-mathml, #lassoAskPopover, .quiz-blank-actions, script, style, svg") ||
      parent.id === "lectureInk"
    ) {
      continue;
    }
    const cs = getComputedStyle(parent);
    if (
      cs.display === "none" ||
      cs.visibility === "hidden" ||
      parseFloat(cs.opacity) <= 0.01
    ) {
      continue;
    }
    const font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const color = cs.color || "#0f172a";
    const lines = _extractTextLines(node, cs, wrapRect);
    for (const ln of lines) {
      textRuns.push({ ...ln, font, color });
    }
  }

  const maxSliceH = Math.max(...activeSlices.map((sl) => sl.y1 - sl.y0));
  const totalSliceH = activeSlices.reduce((sum, sl) => sum + (sl.y1 - sl.y0), 0);
  const scale = Math.min(
    1.6,
    Math.sqrt(10000000 / Math.max(1, w * maxSliceH)),
    Math.sqrt(36000000 / Math.max(1, w * totalSliceH)),
  );

  const urls = [];
  for (const sl of activeSlices) {
    const sliceH = Math.max(1, sl.y1 - sl.y0);
    const out = document.createElement("canvas");
    out.width = Math.max(1, Math.round(w * scale));
    out.height = Math.max(1, Math.round(sliceH * scale));
    const octx = out.getContext("2d");

    octx.fillStyle = "#ffffff";
    octx.fillRect(0, 0, out.width, out.height);

    octx.save();
    octx.scale(scale, scale);
    octx.translate(0, -sl.y0);

    // 1. Paint backgrounds, borders, diagram <img>, and KaTeX inline <svg>
    for (const b of boxes) {
      if (b.ry + b.rh < sl.y0 - 4 || b.ry > sl.y1 + 4) continue;
      const { el, cs, rx, ry, rw, rh } = b;

      if (_isVisibleColor(cs.backgroundColor)) {
        octx.fillStyle = cs.backgroundColor;
        _fillRoundedRect(
          octx,
          rx,
          ry,
          rw,
          rh,
          parseFloat(cs.borderTopLeftRadius) || 0,
        );
      }

      const bt = parseFloat(cs.borderTopWidth) || 0;
      const br = parseFloat(cs.borderRightWidth) || 0;
      const bb = parseFloat(cs.borderBottomWidth) || 0;
      const bl = parseFloat(cs.borderLeftWidth) || 0;
      if (bt > 0 && _isVisibleColor(cs.borderTopColor)) {
        octx.fillStyle = cs.borderTopColor;
        octx.fillRect(rx, ry, rw, Math.max(0.8, bt));
      }
      if (bb > 0 && _isVisibleColor(cs.borderBottomColor)) {
        octx.fillStyle = cs.borderBottomColor;
        octx.fillRect(rx, ry + rh - Math.max(0.8, bb), rw, Math.max(0.8, bb));
      }
      if (bl > 0 && _isVisibleColor(cs.borderLeftColor)) {
        octx.fillStyle = cs.borderLeftColor;
        octx.fillRect(rx, ry, Math.max(0.8, bl), rh);
      }
      if (br > 0 && _isVisibleColor(cs.borderRightColor)) {
        octx.fillStyle = cs.borderRightColor;
        octx.fillRect(rx + rw - Math.max(0.8, br), ry, Math.max(0.8, br), rh);
      }

      if (el.tagName === "IMG" && el.complete && el.naturalWidth > 0) {
        try {
          octx.drawImage(el, rx, ry, rw, rh);
        } catch {}
      } else if (el.tagName === "CANVAS" && el.width > 0 && el.height > 0) {
        try {
          octx.drawImage(el, rx, ry, rw, rh);
        } catch {}
      } else if (el.tagName === "svg" && inlineSvgMap.has(el)) {
        try {
          octx.drawImage(inlineSvgMap.get(el), rx, ry, rw, rh);
        } catch {}
      }
    }

    // 2. Paint list markers & visible text lines
    octx.textBaseline = "middle";
    for (const mk of markers) {
      if (mk.y < sl.y0 - 20 || mk.y > sl.y1 + 20) continue;
      octx.font = mk.font;
      octx.fillStyle = mk.color;
      octx.fillText(mk.text, mk.x, mk.y);
    }
    for (const tr of textRuns) {
      if (tr.ry + tr.rh < sl.y0 - 4 || tr.ry > sl.y1 + 4) continue;
      octx.font = tr.font;
      octx.fillStyle = tr.color;
      octx.fillText(tr.text, tr.rx, tr.ry + tr.rh * 0.52);
    }
    octx.restore();

    // 3. Composite user's Apple Pencil annotations + question lasso with multiply blend
    if ((pg && pg.strokes.length > 0) || extraStrokes.length > 0) {
      const ink = document.createElement("canvas");
      ink.width = out.width;
      ink.height = out.height;
      const ictx = ink.getContext("2d");
      ictx.scale(scale, scale);
      ictx.translate(0, -sl.y0);
      ictx.scale(
        w / Math.max(1, (pg && pg.width) || w),
        h / Math.max(1, (pg && pg.height) || h),
      );
      if (pg && pg.strokes.length > 0) {
        for (const s of pg.strokes) {
          drawStroke(ictx, s);
        }
      }
      for (const ls of extraStrokes) {
        drawLassoStroke(ictx, ls);
      }
      octx.save();
      octx.setTransform(1, 0, 0, 1, 0, 0);
      octx.globalCompositeOperation = "multiply";
      octx.drawImage(ink, 0, 0);
      octx.restore();
      ink.width = 0;
    }

    const url = out.toDataURL("image/png");
    out.width = 0;
    if (!url.startsWith("data:image/png")) throw Error("Lecture export failed");
    urls.push(url);
  }
  return urls;
}
