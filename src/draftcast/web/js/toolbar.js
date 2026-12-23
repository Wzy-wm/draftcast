// ==================== Toolbar, Swatches & Stroke Settings Popover ====================
const strokePopover = document.getElementById("strokePopover");
const strokeSettingsBtn = document.getElementById("strokeSettingsBtn");
const sizeSlider = document.getElementById("sizeSlider");
const sizeSliderVal = document.getElementById("sizeSliderVal");
const pressureSlider = document.getElementById("pressureSlider");
const pressureSliderVal = document.getElementById("pressureSliderVal");
const pressureRow = document.getElementById("pressureRow");
const previewCanvas = document.getElementById("popoverPreview");
const previewCtx = previewCanvas.getContext("2d");

function closeStrokePopover() {
  strokePopover.classList.remove("open");
  strokeSettingsBtn.classList.remove("active");
}

function renderStrokePreviewCurve() {
  const w = previewCanvas.width;
  const h = previewCanvas.height;
  previewCtx.clearRect(0, 0, w, h);
  previewCtx.fillStyle = "#ffffff";
  previewCtx.fillRect(0, 0, w, h);

  // Subtle dot grid inside preview
  previewCtx.fillStyle = "#e2e8f0";
  for (let y = 16; y < h; y += 22) {
    for (let x = 20; x < w; x += 22) {
      previewCtx.beginPath();
      previewCtx.arc(x, y, 1.3, 0, Math.PI * 2);
      previewCtx.fill();
    }
  }

  // Build a smooth S-curve with synthetic light -> firm -> light Apple Pencil pressure ramp
  const pts = [];
  const N = 44;
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    const x = 36 + u * (w - 72);
    const y = h / 2 - Math.sin(u * Math.PI * 2) * 18;
    const p = 0.16 + 0.84 * Math.sin(u * Math.PI);
    pts.push([x, y, p]);
  }

  // Draw sample ink onto a tiny transparent canvas so highlighter/eraser preview accurately
  const tmp = document.createElement("canvas");
  tmp.width = w;
  tmp.height = h;
  const tctx = tmp.getContext("2d");

  if (currentTool === "highlighter") {
    // Draw a reference dark line first to show highlighter sitting cleanly behind ink!
    tctx.strokeStyle = "#0f172a";
    tctx.lineWidth = 3.2;
    tctx.lineCap = "round";
    tctx.beginPath();
    tctx.moveTo(42, h / 2);
    tctx.lineTo(w - 42, h / 2);
    tctx.stroke();
    drawStroke(tctx, {
      tool: "highlighter",
      color: activeColor(),
      size: Math.min(44, activeSize() * 1.45),
      pressure: 0,
      points: pts,
    });
  } else if (currentTool === "eraser") {
    tctx.strokeStyle = "#cbd5e1";
    tctx.lineWidth = Math.min(48, activeSize() * 1.5);
    tctx.lineCap = "round";
    traceContinuousSmoothPath(tctx, pts);
    tctx.stroke();
  } else if (currentTool === "lasso") {
    drawLassoStroke(tctx, {
      tool: "lasso",
      color: "#e11d48",
      size: activeSize() * 1.15,
      pressure: 0,
      points: pts,
    });
  } else {
    drawStroke(tctx, {
      tool: "pen",
      color: activeColor(),
      size: activeSize() * 1.7,
      pressure: pressureSensitivity,
      points: pts,
    });
  }
  previewCtx.drawImage(tmp, 0, 0);
}

function syncToolbarUI() {
  // 1. Update swatches palette (Pen vs Highlighter)
  const palette = currentTool === "highlighter" ? HI_COLORS : PEN_COLORS;
  const activeIdx = currentTool === "highlighter" ? hiColorIdx : penColorIdx;
  document.querySelectorAll("#swatchGroup .swatch").forEach((btn) => {
    const slot = Number(btn.dataset.slot);
    btn.style.background = palette[slot];
    btn.classList.toggle(
      "active",
      slot === activeIdx && currentTool !== "eraser" && currentTool !== "lasso",
    );
  });

  // 2. Update stroke trigger button + continuous sliders
  const lim = SIZE_LIMITS[currentTool];
  const sz = activeSize();
  sizeSlider.min = String(lim.min);
  sizeSlider.max = String(lim.max);
  sizeSlider.step = String(lim.step);
  sizeSlider.value = String(sz);

  const fmtSize =
    currentTool === "pen" || currentTool === "lasso"
      ? sz.toFixed(1)
      : String(Math.round(sz));
  document.getElementById("strokeSizeLabel").textContent = fmtSize;
  sizeSliderVal.textContent = `${fmtSize} px`;

  const dot = document.getElementById("strokePreviewDot");
  const norm = (sz - lim.min) / Math.max(0.01, lim.max - lim.min);
  const dotPx = Math.round(4 + norm * 11);
  dot.style.width = `${dotPx}px`;
  dot.style.height = `${dotPx}px`;
  dot.style.background = currentTool === "eraser" ? "#94a3b8" : activeColor();
  dot.style.opacity = currentTool === "highlighter" ? "0.6" : "1";

  const pPct = Math.round(pressureSensitivity * 100);
  pressureSlider.value = String(pPct);
  pressureSliderVal.textContent = `${pPct}%`;
  pressureRow.classList.toggle("disabled", currentTool !== "pen");

  renderStrokePreviewCurve();
}

strokeSettingsBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  const opened = strokePopover.classList.toggle("open");
  strokeSettingsBtn.classList.toggle("active", opened);
  if (opened) renderStrokePreviewCurve();
});

strokePopover.addEventListener("click", (e) => e.stopPropagation());
document.addEventListener("click", closeStrokePopover);

sizeSlider.addEventListener("input", () => {
  toolSizes[currentTool] = Number(sizeSlider.value);
  syncToolbarUI();
  savePenPrefs();
});

pressureSlider.addEventListener("input", () => {
  pressureSensitivity = Number(pressureSlider.value) / 100;
  syncToolbarUI();
  savePenPrefs();
});

document.querySelectorAll("#swatchGroup .swatch").forEach((btn) => {
  btn.addEventListener("click", () => {
    const slot = Number(btn.dataset.slot);
    if (currentTool === "highlighter") {
      hiColorIdx = slot;
    } else {
      penColorIdx = slot;
      if (currentTool === "eraser" || currentTool === "lasso") setTool("pen");
    }
    syncToolbarUI();
    savePenPrefs();
  });
});

function setTool(tool) {
  if (tool === "pen" || tool === "highlighter") {
    lastDrawTool = tool;
  }
  currentTool = tool;
  if (tool === "lasso" && isLectureMode && lectureInteractMode === "scroll") {
    setLectureInteractMode("annotate");
  }
  document.querySelectorAll("[data-tool]").forEach((b) => {
    b.classList.toggle("active", b.dataset.tool === tool);
  });
  syncToolbarUI();
  updateCanvasHints();
}

document.querySelectorAll("[data-tool]").forEach((btn) => {
  btn.addEventListener("click", () => setTool(btn.dataset.tool));
});

document.querySelectorAll("[data-paper]").forEach((btn) => {
  btn.addEventListener("click", () => {
    currentPaper = btn.dataset.paper;
    document.querySelectorAll("[data-paper]").forEach((b) => {
      b.classList.toggle("active", b.dataset.paper === currentPaper);
    });
    pages[pageIndex].paper = currentPaper;
    redrawPaper();
    saveDraftLocal();
  });
});

function syncLectureScrollClasses() {
  if (!lectureScroll) return;
  lectureScroll.classList.toggle("pencil-only", !!pencilOnly);
  lectureScroll.classList.toggle("scroll-only", lectureInteractMode === "scroll");
}

function setLectureInteractMode(mode) {
  lectureInteractMode = mode === "scroll" ? "scroll" : "annotate";
  document.querySelectorAll("[data-lecture-mode]").forEach((b) => {
    b.classList.toggle("active", b.dataset.lectureMode === lectureInteractMode);
  });
  syncLectureScrollClasses();
  updateCanvasHints();
}

document.querySelectorAll("[data-lecture-mode]").forEach((btn) => {
  btn.addEventListener("click", () =>
    setLectureInteractMode(btn.dataset.lectureMode),
  );
});

function updateCanvasHints() {
  const wm = document.getElementById("canvasWatermark");
  wm.style.display = settings.showWatermark ? "block" : "none";
  wm.textContent = pencilOnly ? t("watermarkPencil") : t("watermarkDesktop");

  const lwm = document.getElementById("lectureWatermark");
  if (lwm) {
    lwm.style.display = settings.showWatermark ? "block" : "none";
    lwm.textContent =
      currentTool === "lasso"
        ? t("watermarkLectureLasso")
        : lectureInteractMode === "scroll"
          ? t("watermarkLectureScroll")
          : pencilOnly
            ? t("watermarkLecturePencil")
            : t("watermarkLectureAnnotate");
  }
  syncLectureScrollClasses();
  if (typeof syncQuizPencilClasses === "function") syncQuizPencilClasses();
}

document
  .getElementById("undoBtn")
  .addEventListener("click", () => performUndo(false));
document
  .getElementById("redoBtn")
  .addEventListener("click", () => performRedo(false));

document.getElementById("clearBtn").addEventListener("click", () => {
  if (isLectureMode && lassoStrokes.length > 0) {
    clearLassoStrokes();
  }
  const pg = pages[pageIndex];
  if (pg.strokes.length === 0) return;
  pg.cleared = pg.strokes;
  pg.redo = [];
  pg.strokes = [];
  redraw();
  saveDraftLocal();
});

function updatePageControls() {
  document.getElementById("pageIndicator").textContent =
    `${pageIndex + 1} / ${pages.length}`;
  document.getElementById("prevPageBtn").disabled = pageIndex === 0;
  document.getElementById("nextPageBtn").disabled =
    pageIndex >= pages.length - 1;
}

document.getElementById("prevPageBtn").addEventListener("click", () => {
  commitStroke();
  if (pageIndex > 0) {
    pageIndex--;
    updatePageControls();
    resizeCanvas();
  }
});
document.getElementById("nextPageBtn").addEventListener("click", () => {
  commitStroke();
  if (pageIndex < pages.length - 1) {
    pageIndex++;
    updatePageControls();
    resizeCanvas();
  }
});
document.getElementById("addPageBtn").addEventListener("click", () => {
  commitStroke();
  if (pages.length >= 24) return;
  pages.push(newPage());
  pageIndex = pages.length - 1;
  updatePageControls();
  resizeCanvas();
  saveDraftLocal();
});

// ==================== Split-Pane Resizer & Toggle ====================
const leftPane = document.getElementById("leftPane");
const divider = document.getElementById("divider");

document.getElementById("togglePanelBtn").addEventListener("click", () => {
  const hidden = leftPane.classList.toggle("hidden");
  divider.classList.toggle("hidden", hidden);
  document.getElementById("togglePanelBtn").querySelector("span").textContent =
    hidden ? t("showPanel") : t("hidePanel");
  requestAnimationFrame(resizeCanvas);
});

let resizing = false;
divider.addEventListener("pointerdown", (e) => {
  resizing = true;
  divider.classList.add("dragging");
  divider.setPointerCapture(e.pointerId);
});
divider.addEventListener("pointermove", (e) => {
  if (!resizing) return;
  const newW = Math.max(280, Math.min(window.innerWidth * 0.58, e.clientX));
  document.documentElement.style.setProperty("--panel-w", `${newW}px`);
  resizeCanvas();
});
divider.addEventListener("pointerup", () => {
  resizing = false;
  divider.classList.remove("dragging");
});
