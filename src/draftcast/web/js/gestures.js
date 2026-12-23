// ==================== Multi-Finger Tap Gestures (Native TouchEvent for iPadOS) ====================
// Using native TouchEvent (`e.touches` + Safari `touch.touchType !== "stylus"`) guarantees
// zero dropped pointerup states and accurate palm filtering (fingertips on iPadOS report ~45px width!).
let lastPenActivityAt = 0;
let strokeStartedAt = 0;
const tg = {
  inProgress: false,
  startAt: 0,
  maxFingers: 0,
  moved: false,
  cancelled: false,
  starts: new Map(), // touch.identifier -> { x, y }
};

function resetTouchGesture() {
  tg.inProgress = false;
  tg.startAt = 0;
  tg.maxFingers = 0;
  tg.moved = false;
  tg.cancelled = false;
  tg.starts.clear();
}

function directFingerTouches(touchList) {
  const arr = [];
  for (let i = 0; i < touchList.length; i++) {
    const tItem = touchList[i];
    if (tItem.touchType !== "stylus") arr.push(tItem);
  }
  return arr;
}

function hasStylusTouch(touchList) {
  for (let i = 0; i < touchList.length; i++) {
    if (touchList[i].touchType === "stylus") return true;
  }
  return false;
}

function performUndo(showFeedback = false) {
  if (isQuizMode && typeof undoBlank === "function") {
    const ok = undoBlank();
    if (showFeedback) showToast(ok ? t("toastUndo") : t("toastUndoEmpty"));
    return;
  }
  if (isLectureMode && lassoStrokes.length > 0) {
    lassoStrokes.pop();
    paintActive();
    if (lassoStrokes.length > 0) {
      if (typeof showLassoAskPopover === "function") showLassoAskPopover();
    } else if (typeof hideLassoAskPopover === "function") {
      hideLassoAskPopover();
    }
    if (showFeedback) showToast(t("toastUndo"));
    return;
  }
  const pg = pages[pageIndex];
  if (pg && (pg.strokes.length || pg.cleared)) {
    if (pg.strokes.length) pg.redo.push(pg.strokes.pop());
    else {
      pg.redo.push({ clear: true });
      pg.strokes = pg.cleared;
      pg.cleared = null;
      resizeCanvas();
    }
    redraw();
    saveDraftLocal();
    if (showFeedback) showToast(t("toastUndo"));
  } else if (showFeedback) {
    showToast(t("toastUndoEmpty"));
  }
}

function performRedo(showFeedback = false) {
  if (isQuizMode && typeof redoBlank === "function") {
    const ok = redoBlank();
    if (showFeedback) showToast(ok ? t("toastRedo") : t("toastRedoEmpty"));
    return;
  }
  const pg = pages[pageIndex];
  if (pg && pg.redo.length > 0) {
    const action = pg.redo.pop();
    if (action.clear) {
      pg.cleared = pg.strokes;
      pg.strokes = [];
    } else pg.strokes.push(action);
    redraw();
    saveDraftLocal();
    if (showFeedback) showToast(t("toastRedo"));
  } else if (showFeedback) {
    showToast(t("toastRedoEmpty"));
  }
}

function toggleEraserTool(showFeedback = true) {
  if (currentTool === "eraser") {
    setTool(lastDrawTool || "pen");
    if (showFeedback) {
      showToast(
        lastDrawTool === "highlighter"
          ? t("toastSwitchedHi")
          : t("toastSwitchedPen"),
      );
    }
  } else {
    lastDrawTool = currentTool;
    setTool("eraser");
    if (showFeedback) showToast(t("toastSwitchedEraser"));
  }
}

// Native WKWebView bridge hook for Apple Pencil UIPencilInteraction double-tap
window.__draftcastPencilDoubleTap = () => {
  if (settings.stylusButtons) toggleEraserTool(true);
};

// Native TouchEvent listeners on stage: handles 2-finger Undo, 3-finger Redo, AND blocks iPadOS zoom
stage.addEventListener(
  "touchstart",
  (e) => {
    e.preventDefault();
    const now = Date.now();
    if (hasStylusTouch(e.touches) || hasStylusTouch(e.changedTouches)) {
      lastPenActivityAt = now;
      tg.cancelled = true;
      return;
    }
    const fingers = directFingerTouches(e.touches);
    if (fingers.length === 0) return;

    if (!tg.inProgress) {
      tg.inProgress = true;
      tg.startAt = now;
      tg.maxFingers = fingers.length;
      tg.moved = false;
      tg.cancelled = now - lastPenActivityAt < 180;
      tg.starts.clear();
    } else {
      tg.maxFingers = Math.max(tg.maxFingers, fingers.length);
    }

    for (const f of fingers) {
      if (!tg.starts.has(f.identifier)) {
        tg.starts.set(f.identifier, { x: f.clientX, y: f.clientY });
      }
      // Reject genuine huge palm contacts (> ~96px diameter), NEVER normal fingertips
      if ((f.radiusX || 0) > 48 || (f.radiusY || 0) > 48) {
        tg.cancelled = true;
      }
    }

    // Abort accidental single-finger ink dot if 2nd finger lands immediately in Pen+Touch mode
    if (fingers.length >= 2 && activeStroke && now - strokeStartedAt < 150) {
      activeStroke = null;
      activePointerId = null;
      redraw();
    }
  },
  { passive: false },
);

stage.addEventListener(
  "touchmove",
  (e) => {
    e.preventDefault();
    if (hasStylusTouch(e.touches)) {
      lastPenActivityAt = Date.now();
      tg.cancelled = true;
      return;
    }
    if (!tg.inProgress) return;
    const changed = directFingerTouches(e.changedTouches);
    for (const f of changed) {
      const start = tg.starts.get(f.identifier);
      if (start) {
        const dx = f.clientX - start.x;
        const dy = f.clientY - start.y;
        if (dx * dx + dy * dy > 28 * 28) {
          tg.moved = true;
        }
      }
    }
  },
  { passive: false },
);

stage.addEventListener(
  "touchend",
  (e) => {
    e.preventDefault();
    if (hasStylusTouch(e.changedTouches)) {
      lastPenActivityAt = Date.now();
    }
    if (!tg.inProgress) return;
    const remaining = directFingerTouches(e.touches).length;
    if (remaining === 0) {
      const elapsed = Date.now() - tg.startAt;
      const okTap =
        !tg.moved &&
        !tg.cancelled &&
        elapsed <= 450 &&
        Date.now() - lastPenActivityAt >= 180;
      const maxF = tg.maxFingers;
      resetTouchGesture();
      if (okTap) {
        if (maxF === 2 && settings.twoFingerUndo) {
          performUndo(true);
        } else if (maxF === 3 && settings.threeFingerRedo) {
          performRedo(true);
        }
      }
    }
  },
  { passive: false },
);

stage.addEventListener(
  "touchcancel",
  (e) => {
    e.preventDefault();
    if (directFingerTouches(e.touches).length === 0) {
      resetTouchGesture();
    } else {
      tg.cancelled = true;
    }
  },
  { passive: false },
);

let activeCanvasEl = null;

function handlePointerDown(targetCanvas, e) {
  closeStrokePopover();

  if (targetCanvas === lectureCanvas) {
    if (!isLectureMode) return;
    if (lectureInteractMode === "scroll" && currentTool !== "lasso") return;
  } else if (isLectureMode) {
    return;
  }

  if (e.pointerType === "pen") {
    lastPenActivityAt = Date.now();
    tg.cancelled = true;
    // Stylus barrel side-button click (button === 2) toggles pen/eraser
    if (settings.stylusButtons && e.button === 2) {
      e.preventDefault();
      toggleEraserTool(true);
      return;
    }
  }

  if (e.pointerType === "touch" && tg.maxFingers >= 2) {
    return;
  }

  if (activeStroke || loadingDraft || !appState || !pointerAllowed(e)) return;
  if (e.button !== 0 && e.button !== 5 && e.pointerType === "mouse") return;

  e.preventDefault();
  targetCanvas.setPointerCapture(e.pointerId);
  activeCanvasEl = targetCanvas;
  activePointerId = e.pointerId;
  strokeStartedAt = Date.now();

  // W3C stylus tail-eraser detection (button === 5 or buttons bit 32)
  const isTailEraser =
    settings.stylusButtons &&
    e.pointerType === "pen" &&
    (e.button === 5 || ((e.buttons || 0) & 32) !== 0);
  const strokeTool = isTailEraser ? "eraser" : currentTool;

  if (strokeTool === "lasso" && typeof hideLassoAskPopover === "function") {
    hideLassoAskPopover();
  }

  activeStroke = {
    tool: strokeTool,
    color: activeColor(),
    size: strokeTool === "eraser" ? toolSizes.eraser : activeSize(),
    pressure: pressureSensitivity,
    points: [getPoint(e)],
  };
  paintActive();
}

function handlePointerMove(e) {
  if (e.pointerType === "pen") {
    lastPenActivityAt = Date.now();
  }

  if (!activeStroke || e.pointerId !== activePointerId) return;
  e.preventDefault();
  const coalesced =
    typeof e.getCoalescedEvents === "function" ? e.getCoalescedEvents() : [e];
  const events = coalesced.length ? coalesced : [e];
  for (const ev of events) {
    const pt = getPoint(ev);
    const last = activeStroke.points[activeStroke.points.length - 1];
    const dx = pt[0] - last[0];
    const dy = pt[1] - last[1];
    if (dx * dx + dy * dy >= 1.6) {
      // Gentle EMA pressure smoothing to eliminate Apple Pencil lift jitter
      pt[2] = last[2] * 0.65 + pt[2] * 0.35;
      activeStroke.points.push(pt);
    }
  }
  if (!framePending) {
    framePending = true;
    requestAnimationFrame(paintActive);
  }
}

function finishStroke(e) {
  if (e.pointerType === "pen") {
    lastPenActivityAt = Date.now();
  }
  if (!activeStroke || e.pointerId !== activePointerId) return;
  e.preventDefault();
  commitStroke();
}

function commitStroke() {
  if (!activeStroke) return;
  const finished = activeStroke;
  const capTarget = activeCanvasEl || getActiveCanvas();
  if (
    capTarget &&
    activePointerId !== null &&
    capTarget.hasPointerCapture &&
    capTarget.hasPointerCapture(activePointerId)
  ) {
    capTarget.releasePointerCapture(activePointerId);
  }
  activeStroke = null;
  activePointerId = null;
  activeCanvasEl = null;

  if (finished.tool === "lasso" && isLectureMode) {
    lassoStrokes.push(finished);
    paintActive();
    if (typeof showLassoAskPopover === "function") showLassoAskPopover();
    return;
  }

  const pg = pages[pageIndex];
  pg.strokes.push(finished);
  drawStroke(cachedInk.getContext("2d"), finished);
  pg.redo = [];
  paintActive();
  saveDraftLocal();
}

for (const targetCanvas of [canvas, lectureCanvas]) {
  targetCanvas.addEventListener(
    "pointerdown",
    (e) => handlePointerDown(targetCanvas, e),
    { passive: false },
  );
  targetCanvas.addEventListener("pointermove", handlePointerMove, {
    passive: false,
  });
  targetCanvas.addEventListener("pointerup", finishStroke, { passive: false });
  targetCanvas.addEventListener("pointercancel", finishStroke, {
    passive: false,
  });
}

// Lecture Mode touch handling:
// - Apple Pencil touch always calls preventDefault() so drawing NEVER scrolls the page
// - In Pencil-Only mode or Scroll mode, 1-finger drag scrolls smoothly while 2/3-finger tap still Undo/Redos
lectureScroll.addEventListener(
  "touchstart",
  (e) => {
    const now = Date.now();
    if (hasStylusTouch(e.touches) || hasStylusTouch(e.changedTouches)) {
      if (lectureInteractMode !== "scroll") e.preventDefault();
      lastPenActivityAt = now;
      tg.cancelled = true;
      return;
    }
    const fingers = directFingerTouches(e.touches);
    if (fingers.length === 0) return;

    if (
      !pencilOnly &&
      lectureInteractMode === "annotate" &&
      e.target === lectureCanvas
    ) {
      e.preventDefault();
    }

    if (!tg.inProgress) {
      tg.inProgress = true;
      tg.startAt = now;
      tg.maxFingers = fingers.length;
      tg.moved = false;
      tg.cancelled = now - lastPenActivityAt < 180;
      tg.starts.clear();
    } else {
      tg.maxFingers = Math.max(tg.maxFingers, fingers.length);
    }

    for (const f of fingers) {
      if (!tg.starts.has(f.identifier)) {
        tg.starts.set(f.identifier, { x: f.clientX, y: f.clientY });
      }
      if ((f.radiusX || 0) > 48 || (f.radiusY || 0) > 48) {
        tg.cancelled = true;
      }
    }

    if (fingers.length >= 2 && activeStroke && now - strokeStartedAt < 150) {
      activeStroke = null;
      activePointerId = null;
      activeCanvasEl = null;
      redraw();
    }
  },
  { passive: false },
);

lectureScroll.addEventListener(
  "touchmove",
  (e) => {
    if (hasStylusTouch(e.touches)) {
      if (lectureInteractMode !== "scroll") e.preventDefault();
      lastPenActivityAt = Date.now();
      tg.cancelled = true;
      return;
    }
    if (activeStroke && !pencilOnly && lectureInteractMode === "annotate") {
      e.preventDefault();
    }
    if (!tg.inProgress) return;
    const changed = directFingerTouches(e.changedTouches);
    for (const f of changed) {
      const start = tg.starts.get(f.identifier);
      if (start) {
        const dx = f.clientX - start.x;
        const dy = f.clientY - start.y;
        if (dx * dx + dy * dy > 22 * 22) {
          tg.moved = true;
        }
      }
    }
  },
  { passive: false },
);

lectureScroll.addEventListener(
  "touchend",
  (e) => {
    if (hasStylusTouch(e.changedTouches)) {
      lastPenActivityAt = Date.now();
    }
    if (!tg.inProgress) return;
    const remaining = directFingerTouches(e.touches).length;
    if (remaining === 0) {
      const elapsed = Date.now() - tg.startAt;
      const okTap =
        !tg.moved &&
        !tg.cancelled &&
        elapsed <= 450 &&
        Date.now() - lastPenActivityAt >= 180;
      const maxF = tg.maxFingers;
      resetTouchGesture();
      if (okTap) {
        if (maxF === 2 && settings.twoFingerUndo) {
          performUndo(true);
        } else if (maxF === 3 && settings.threeFingerRedo) {
          performRedo(true);
        }
      }
    }
  },
  { passive: false },
);

lectureScroll.addEventListener(
  "touchcancel",
  (e) => {
    if (directFingerTouches(e.touches).length === 0) {
      resetTouchGesture();
    } else {
      tg.cancelled = true;
    }
  },
  { passive: false },
);

lectureCanvas.addEventListener(
  "contextmenu",
  (e) => {
    e.preventDefault();
  },
  { passive: false },
);

// Block iPadOS pinch gestures & context menu on canvas stage
[
  "gesturestart",
  "gesturechange",
  "gestureend",
  "dblclick",
  "contextmenu",
].forEach((evName) => {
  stage.addEventListener(
    evName,
    (e) => {
      e.preventDefault();
    },
    { passive: false },
  );
});

// Global iPadOS double-tap zoom killer on non-interactive regions
// (Interactive buttons rely on CSS `touch-action: manipulation` so rapid Undo/Redo taps never drop)
let lastTouchEndAt = 0;
document.addEventListener(
  "touchend",
  (e) => {
    if (
      e.target &&
      e.target.closest &&
      e.target.closest("button, a, summary, input, textarea, select, label")
    ) {
      return;
    }
    const now = Date.now();
    if (now - lastTouchEndAt <= 380) {
      e.preventDefault();
    }
    lastTouchEndAt = now;
  },
  { passive: false },
);

["gesturestart", "gesturechange", "gestureend"].forEach((evName) => {
  document.addEventListener(evName, (e) => e.preventDefault(), {
    passive: false,
  });
});

document.addEventListener(
  "dblclick",
  (e) => {
    const tag = e.target && e.target.tagName;
    if (tag !== "INPUT" && tag !== "TEXTAREA") {
      e.preventDefault();
    }
  },
  { passive: false },
);
