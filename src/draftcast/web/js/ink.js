// ==================== Vector Ink Canvas Engine ====================
const paperCanvas = document.getElementById("paperLayer");
const paperCtx = paperCanvas.getContext("2d");
const canvas = document.getElementById("pad");
const ctx = canvas.getContext("2d");
const stage = document.getElementById("canvasStage");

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
};
let pressureSensitivity =
  typeof savedPrefs.pressure === "number"
    ? Math.min(1, Math.max(0, savedPrefs.pressure))
    : 0.55;
let currentPaper = "dot"; // dot | grid | ruled | blank

function activeColor() {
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
  if (!pg || !stage.clientWidth || !stage.clientHeight) return;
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
  currentPaper = pg.paper || currentPaper;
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

function paintActive() {
  framePending = false;
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(cachedInk, 0, 0);
  ctx.restore();
  if (activeStroke) drawStroke(ctx, activeStroke);
}

function redraw() {
  const pg = pages[pageIndex];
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
  const rect = canvas.getBoundingClientRect();
  const x = (e.clientX - rect.left) / viewScale;
  const y = (e.clientY - rect.top) / viewScale;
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
