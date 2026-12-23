// ==================== Interactive Concept Quiz Mode (Choice / Judge / Handwritten Blank) ====================
const quizStage = document.getElementById("quizStage");
const quizScroll = document.getElementById("quizScroll");
const quizSheet = document.getElementById("quizSheet");
const quizCaptureWrap = document.getElementById("quizCaptureWrap");
const quizListEl = document.getElementById("quizList");

let isQuizMode = false;
let quizState = { answers: {}, blanks: {} }; // answers[qid] = string | string[], blanks[qid] = { width, height, strokes, redo }
let quizBlankMap = new Map(); // qid -> { canvas, ctx, q, wrap }
let activeBlankQid = null;
let activeBlankStroke = null;
let activeBlankPointerId = null;
let lastActiveBlankQid = null;
const quizDraftCache = new Map();

function isQuizProblem(prob) {
  if (!prob) return false;
  return (
    String(prob.kind || "").toLowerCase() === "quiz" ||
    (Array.isArray(prob.questions) && prob.questions.length > 0)
  );
}

function defaultQuizState() {
  return { answers: {}, blanks: {} };
}

function saveQuizStateLocal() {
  if (!activeDraftKey || loadingDraft || !isQuizMode) return;
  const key = activeDraftKey;
  const serializedBlanks = {};
  for (const [qid, b] of Object.entries(quizState.blanks || {})) {
    serializedBlanks[qid] = {
      width: b.width,
      height: b.height,
      strokes: b.strokes || [],
    };
  }
  const snapshot = {
    answers: JSON.parse(JSON.stringify(quizState.answers || {})),
    blanks: serializedBlanks,
  };
  quizDraftCache.set(key, snapshot);
  const storeKey = key + ":quiz";
  const journal = "pending_quiz:" + key;
  let stamp = "";
  try {
    stamp = JSON.stringify(snapshot);
    sessionStorage.setItem(journal, stamp);
  } catch {}
  draftDB
    .then((db) => {
      if (!db) {
        try {
          localStorage.setItem(storeKey, stamp || JSON.stringify(snapshot));
        } catch {
          warnDraft();
        }
        return;
      }
      const tx = db.transaction("pages", "readwrite");
      tx.objectStore("pages").put(snapshot, [key, "quiz"]);
      tx.onabort = warnDraft;
      tx.oncomplete = () => {
        try {
          if (stamp && sessionStorage.getItem(journal) === stamp) {
            sessionStorage.removeItem(journal);
          }
        } catch {}
      };
    })
    .catch(warnDraft);
}

async function readQuizState(key) {
  if (quizDraftCache.has(key)) {
    return quizDraftCache.get(key);
  }
  const db = await draftDB;
  const journal = "pending_quiz:" + key;
  try {
    const pending = sessionStorage.getItem(journal);
    if (pending) {
      const parsed = JSON.parse(pending);
      const restored = {
        answers: parsed.answers || {},
        blanks: parsed.blanks || {},
      };
      if (db) {
        const tx = db.transaction("pages", "readwrite");
        tx.objectStore("pages").put(restored, [key, "quiz"]);
        tx.onabort = warnDraft;
        tx.oncomplete = () => {
          try {
            if (sessionStorage.getItem(journal) === pending) {
              sessionStorage.removeItem(journal);
            }
          } catch {}
        };
      }
      return restored;
    }
  } catch {}
  if (db) {
    const saved = await new Promise((resolve) => {
      try {
        const tx = db.transaction("pages");
        const req = tx.objectStore("pages").get([key, "quiz"]);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
    if (saved && typeof saved === "object") {
      return {
        answers: saved.answers || {},
        blanks: saved.blanks || {},
      };
    }
  }
  try {
    const raw = localStorage.getItem(key + ":quiz");
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        answers: parsed.answers || {},
        blanks: parsed.blanks || {},
      };
    }
  } catch {}
  return defaultQuizState();
}

function countQuizProgress(prob) {
  const qs = (prob && prob.questions) || [];
  let done = 0;
  for (const q of qs) {
    if (q.type === "choice") {
      const val = quizState.answers[q.id];
      if (q.multi ? Array.isArray(val) && val.length > 0 : !!val) done++;
    } else if (q.type === "judge") {
      if (quizState.answers[q.id] === "true" || quizState.answers[q.id] === "false") {
        done++;
      }
    } else if (q.type === "blank") {
      const b = quizState.blanks[q.id];
      if (b && Array.isArray(b.strokes) && b.strokes.length > 0) done++;
    }
  }
  return { done, total: qs.length };
}

function updateQuizProgressUI() {
  const pill = document.getElementById("quizProgressPill");
  if (!pill || !isQuizMode || !appState) return;
  const prob = (appState.problems || []).find((p) => p.id === activeProblemId);
  const { done, total } = countQuizProgress(prob);
  pill.textContent = `${t("quizProgress")} ${done} / ${total}`;
  pill.classList.toggle("complete", total > 0 && done === total);
}

function _drawBlankGuides(targetCtx, width, height, blanks) {
  targetCtx.save();
  targetCtx.fillStyle = "#ffffff";
  targetCtx.fillRect(0, 0, width, height);

  // Subtle dot background
  targetCtx.fillStyle = "#e2e8f0";
  for (let y = 20; y < height; y += 22) {
    for (let x = 20; x < width; x += 22) {
      targetCtx.beginPath();
      targetCtx.arc(x, y, 0.9, 0, Math.PI * 2);
      targetCtx.fill();
    }
  }

  const labels = Array.isArray(blanks) ? blanks.filter(Boolean) : [];
  if (labels.length >= 2) {
    const cols = labels.length === 2 ? 2 : labels.length <= 4 ? 2 : 3;
    const rows = Math.ceil(labels.length / cols);
    const cellW = width / cols;
    const cellH = height / rows;
    targetCtx.strokeStyle = "#cbd5e1";
    targetCtx.lineWidth = 1;
    targetCtx.setLineDash([4, 4]);
    for (let c = 1; c < cols; c++) {
      targetCtx.beginPath();
      targetCtx.moveTo(c * cellW, 8);
      targetCtx.lineTo(c * cellW, height - 8);
      targetCtx.stroke();
    }
    for (let r = 1; r < rows; r++) {
      targetCtx.beginPath();
      targetCtx.moveTo(10, r * cellH);
      targetCtx.lineTo(width - 10, r * cellH);
      targetCtx.stroke();
    }
    targetCtx.setLineDash([]);
    targetCtx.font =
      '600 11.5px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
    targetCtx.fillStyle = "#64748b";
    targetCtx.strokeStyle = "#e2e8f0";
    labels.forEach((lbl, idx) => {
      const c = idx % cols;
      const r = Math.floor(idx / cols);
      const x0 = c * cellW + 12;
      const y0 = r * cellH + 18;
      targetCtx.fillText(lbl, x0, y0);
      const lineY = (r + 1) * cellH - 16;
      targetCtx.beginPath();
      targetCtx.moveTo(x0, lineY);
      targetCtx.lineTo((c + 1) * cellW - 14, lineY);
      targetCtx.stroke();
    });
  } else {
    // Single wide ruled writing box
    if (labels.length === 1) {
      targetCtx.font =
        '600 11.5px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
      targetCtx.fillStyle = "#64748b";
      targetCtx.fillText(labels[0], 14, 18);
    }
    targetCtx.strokeStyle = "#e2e8f0";
    targetCtx.lineWidth = 1;
    for (let y = height >= 130 ? 52 : height - 22; y < height - 10; y += 38) {
      targetCtx.beginPath();
      targetCtx.moveTo(14, y);
      targetCtx.lineTo(width - 14, y);
      targetCtx.stroke();
    }
  }
  targetCtx.restore();
}

function redrawBlankCanvas(qid) {
  const entry = quizBlankMap.get(qid);
  if (!entry) return;
  const { canvas: c, ctx: cctx, q } = entry;
  const b = quizState.blanks[qid];
  if (!b || !c.width || !c.height) return;

  cctx.save();
  cctx.setTransform(1, 0, 0, 1, 0, 0);
  cctx.clearRect(0, 0, c.width, c.height);
  cctx.restore();

  cctx.save();
  cctx.setTransform(c.width / b.width, 0, 0, c.height / b.height, 0, 0);
  _drawBlankGuides(cctx, b.width, b.height, q.blanks);

  // Draw vector strokes on a transparent temp layer so eraser never damages guide lines
  const hasAny =
    (b.strokes && b.strokes.length > 0) ||
    (activeBlankQid === qid && activeBlankStroke);
  if (hasAny) {
    const tmp = document.createElement("canvas");
    tmp.width = c.width;
    tmp.height = c.height;
    const tctx = tmp.getContext("2d");
    tctx.setTransform(c.width / b.width, 0, 0, c.height / b.height, 0, 0);
    for (const s of b.strokes || []) drawStroke(tctx, s);
    if (activeBlankQid === qid && activeBlankStroke) {
      drawStroke(tctx, activeBlankStroke);
    }
    cctx.setTransform(1, 0, 0, 1, 0, 0);
    cctx.drawImage(tmp, 0, 0);
    tmp.width = 0;
  }
  cctx.restore();
}

function resizeAllBlankCanvases() {
  if (!isQuizMode) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2.2);
  for (const [qid, entry] of quizBlankMap.entries()) {
    const { canvas: c, wrap, q } = entry;
    const w = wrap.clientWidth;
    const h = q.canvas_height || 136;
    if (!w || !h) continue;
    let b = quizState.blanks[qid];
    if (!b) {
      b = quizState.blanks[qid] = {
        width: w,
        height: h,
        strokes: [],
        redo: [],
      };
    } else if (!b.width || !b.height || (!b.strokes.length && !b.redo?.length)) {
      b.width = w;
      b.height = h;
      b.redo = b.redo || [];
    }
    c.width = Math.max(1, Math.round(w * dpr));
    c.height = Math.max(1, Math.round(h * dpr));
    c.style.width = w + "px";
    c.style.height = h + "px";
    redrawBlankCanvas(qid);
  }
}

function commitBlankStroke() {
  if (!activeBlankStroke || !activeBlankQid) return;
  const qid = activeBlankQid;
  const entry = quizBlankMap.get(qid);
  const b = quizState.blanks[qid];
  if (b) {
    b.strokes.push(activeBlankStroke);
    b.redo = [];
  }
  if (
    entry &&
    activeBlankPointerId !== null &&
    entry.canvas.hasPointerCapture &&
    entry.canvas.hasPointerCapture(activeBlankPointerId)
  ) {
    entry.canvas.releasePointerCapture(activeBlankPointerId);
  }
  activeBlankStroke = null;
  activeBlankQid = null;
  activeBlankPointerId = null;
  lastActiveBlankQid = qid;
  redrawBlankCanvas(qid);
  updateQuizProgressUI();
  saveQuizStateLocal();
}

function undoBlank(qid) {
  const target = qid || lastActiveBlankQid;
  if (!target) return false;
  const b = quizState.blanks[target];
  if (!b || !b.strokes.length) return false;
  b.redo = b.redo || [];
  b.redo.push(b.strokes.pop());
  redrawBlankCanvas(target);
  updateQuizProgressUI();
  saveQuizStateLocal();
  return true;
}

function redoBlank(qid) {
  const target = qid || lastActiveBlankQid;
  if (!target) return false;
  const b = quizState.blanks[target];
  if (!b || !b.redo || !b.redo.length) return false;
  b.strokes.push(b.redo.pop());
  redrawBlankCanvas(target);
  updateQuizProgressUI();
  saveQuizStateLocal();
  return true;
}

function clearBlank(qid) {
  const b = quizState.blanks[qid];
  if (!b || !b.strokes.length) return;
  b.strokes = [];
  b.redo = [];
  redrawBlankCanvas(qid);
  updateQuizProgressUI();
  saveQuizStateLocal();
}

function _bindBlankCanvasEvents(qid, c) {
  const getBlankPt = (e) => {
    const rect = c.getBoundingClientRect();
    const b = quizState.blanks[qid];
    const x = ((e.clientX - rect.left) / Math.max(1, rect.width)) * b.width;
    const y = ((e.clientY - rect.top) / Math.max(1, rect.height)) * b.height;
    let p = typeof e.pressure === "number" && e.pressure > 0 ? e.pressure : 0.5;
    if (e.pointerType !== "pen") p = 0.52;
    return [x, y, Math.min(1, Math.max(0.15, p))];
  };

  c.addEventListener(
    "touchstart",
    (e) => {
      if (hasStylusTouch(e.touches) || hasStylusTouch(e.changedTouches)) {
        e.preventDefault();
      } else if (!pencilOnly) {
        e.preventDefault();
      }
    },
    { passive: false },
  );
  c.addEventListener(
    "touchmove",
    (e) => {
      if (hasStylusTouch(e.touches) || (activeBlankStroke && !pencilOnly)) {
        e.preventDefault();
      }
    },
    { passive: false },
  );

  c.addEventListener(
    "pointerdown",
    (e) => {
      closeStrokePopover();
      if (!isQuizMode || loadingDraft || !appState) return;
      if (pencilOnly && e.pointerType !== "pen") return;
      if (e.button !== 0 && e.button !== 5 && e.pointerType === "mouse") return;
      if (activeBlankStroke) commitBlankStroke();

      e.preventDefault();
      c.setPointerCapture(e.pointerId);
      activeBlankQid = qid;
      activeBlankPointerId = e.pointerId;
      lastActiveBlankQid = qid;

      const isTailEraser =
        settings.stylusButtons &&
        e.pointerType === "pen" &&
        (e.button === 5 || ((e.buttons || 0) & 32) !== 0);
      const strokeTool =
        isTailEraser || currentTool === "eraser" ? "eraser" : "pen";

      activeBlankStroke = {
        tool: strokeTool,
        color: strokeTool === "eraser" ? "#000000" : PEN_COLORS[penColorIdx],
        size: strokeTool === "eraser" ? toolSizes.eraser : toolSizes.pen,
        pressure: pressureSensitivity,
        points: [getBlankPt(e)],
      };
      redrawBlankCanvas(qid);
    },
    { passive: false },
  );

  c.addEventListener(
    "pointermove",
    (e) => {
      if (
        !activeBlankStroke ||
        activeBlankQid !== qid ||
        e.pointerId !== activeBlankPointerId
      ) {
        return;
      }
      e.preventDefault();
      const coalesced =
        typeof e.getCoalescedEvents === "function" ? e.getCoalescedEvents() : [e];
      const events = coalesced.length ? coalesced : [e];
      for (const ev of events) {
        const pt = getBlankPt(ev);
        const last = activeBlankStroke.points[activeBlankStroke.points.length - 1];
        const dx = pt[0] - last[0];
        const dy = pt[1] - last[1];
        if (dx * dx + dy * dy >= 1.5) {
          pt[2] = last[2] * 0.65 + pt[2] * 0.35;
          activeBlankStroke.points.push(pt);
        }
      }
      redrawBlankCanvas(qid);
    },
    { passive: false },
  );

  const finish = (e) => {
    if (
      !activeBlankStroke ||
      activeBlankQid !== qid ||
      e.pointerId !== activeBlankPointerId
    ) {
      return;
    }
    e.preventDefault();
    commitBlankStroke();
  };
  c.addEventListener("pointerup", finish, { passive: false });
  c.addEventListener("pointercancel", finish, { passive: false });
  c.addEventListener("contextmenu", (e) => e.preventDefault(), { passive: false });
}

function syncQuizPencilClasses() {
  if (!quizScroll) return;
  quizScroll.classList.toggle("pencil-only", !!pencilOnly);
}

function renderQuizQuestions(prob) {
  commitBlankStroke();
  quizBlankMap.clear();
  quizListEl.innerHTML = "";
  const qs = (prob && prob.questions) || [];

  qs.forEach((q, idx) => {
    const card = document.createElement("section");
    card.className = "quiz-item";
    card.dataset.qid = q.id;

    const typeLabel =
      q.type === "choice"
        ? q.multi
          ? t("quizTypeMulti")
          : t("quizTypeChoice")
        : q.type === "judge"
          ? t("quizTypeJudge")
          : t("quizTypeBlank");

    const head = document.createElement("div");
    head.className = "quiz-item-head";
    head.innerHTML =
      `<span class="quiz-num">${idx + 1}</span>` +
      `<span class="tag quiz-type-tag ${q.type}">${escapeHtml(typeLabel)}</span>` +
      (q.points
        ? `<span class="tag neutral">${escapeHtml(String(q.points))} ${t("quizPtsUnit")}</span>`
        : "");
    card.appendChild(head);

    const prompt = document.createElement("div");
    prompt.className = "md-content quiz-prompt";
    prompt.innerHTML = renderMathText(q.prompt || "");
    card.appendChild(prompt);

    if (q.type === "choice") {
      const optsWrap = document.createElement("div");
      optsWrap.className = "quiz-options";
      const curVal = quizState.answers[q.id];
      for (const opt of q.options || []) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "quiz-opt-btn";
        btn.dataset.key = opt.key;
        const selected = q.multi
          ? Array.isArray(curVal) && curVal.includes(opt.key)
          : curVal === opt.key;
        if (selected) btn.classList.add("selected");
        btn.innerHTML =
          `<span class="quiz-opt-key">${escapeHtml(opt.key)}</span>` +
          `<span class="quiz-opt-text md-content">${renderMathText(opt.text)}</span>`;
        btn.addEventListener("click", () => {
          if (q.multi) {
            const set = new Set(
              Array.isArray(quizState.answers[q.id]) ? quizState.answers[q.id] : [],
            );
            if (set.has(opt.key)) set.delete(opt.key);
            else set.add(opt.key);
            const arr = Array.from(set).sort();
            quizState.answers[q.id] = arr;
            optsWrap.querySelectorAll(".quiz-opt-btn").forEach((b) => {
              b.classList.toggle("selected", set.has(b.dataset.key));
            });
          } else {
            quizState.answers[q.id] = opt.key;
            optsWrap.querySelectorAll(".quiz-opt-btn").forEach((b) => {
              b.classList.toggle("selected", b.dataset.key === opt.key);
            });
          }
          updateQuizProgressUI();
          saveQuizStateLocal();
        });
        optsWrap.appendChild(btn);
      }
      card.appendChild(optsWrap);
    } else if (q.type === "judge") {
      const row = document.createElement("div");
      row.className = "quiz-judge-row";
      const curVal = quizState.answers[q.id];
      const items = [
        { val: "true", label: t("quizJudgeTrue"), cls: "judge-true" },
        { val: "false", label: t("quizJudgeFalse"), cls: "judge-false" },
      ];
      for (const it of items) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `quiz-judge-btn ${it.cls}`;
        btn.dataset.val = it.val;
        if (curVal === it.val) btn.classList.add("selected");
        btn.textContent = it.label;
        btn.addEventListener("click", () => {
          quizState.answers[q.id] = it.val;
          row.querySelectorAll(".quiz-judge-btn").forEach((b) => {
            b.classList.toggle("selected", b.dataset.val === it.val);
          });
          updateQuizProgressUI();
          saveQuizStateLocal();
        });
        row.appendChild(btn);
      }
      card.appendChild(row);
    } else if (q.type === "blank") {
      const box = document.createElement("div");
      box.className = "quiz-blank-box";

      const actions = document.createElement("div");
      actions.className = "quiz-blank-actions";
      const hintLbl = document.createElement("span");
      hintLbl.className = "quiz-blank-hint";
      hintLbl.textContent = t("quizBlankHint");
      const undoB = document.createElement("button");
      undoB.type = "button";
      undoB.className = "quiz-mini-btn";
      undoB.textContent = t("quizBlankUndo");
      undoB.addEventListener("click", () => undoBlank(q.id));
      const clearB = document.createElement("button");
      clearB.type = "button";
      clearB.className = "quiz-mini-btn";
      clearB.textContent = t("quizBlankClear");
      clearB.addEventListener("click", () => clearBlank(q.id));
      actions.append(hintLbl, undoB, clearB);

      const canvasWrap = document.createElement("div");
      canvasWrap.className = "quiz-blank-canvas-wrap";
      const c = document.createElement("canvas");
      c.className = "quiz-blank-canvas";
      c.dataset.qid = q.id;
      canvasWrap.appendChild(c);
      box.append(actions, canvasWrap);
      card.appendChild(box);

      quizBlankMap.set(q.id, {
        canvas: c,
        ctx: c.getContext("2d"),
        q,
        wrap: canvasWrap,
      });
      _bindBlankCanvasEvents(q.id, c);
    }

    quizListEl.appendChild(card);
  });

  syncQuizPencilClasses();
  updateQuizProgressUI();
  requestAnimationFrame(resizeAllBlankCanvases);
}

function buildQuizSummaryNote(prob) {
  const qs = (prob && prob.questions) || [];
  const summary = {};
  for (const q of qs) {
    if (q.type === "choice" || q.type === "judge") {
      summary[q.id] = quizState.answers[q.id] ?? null;
    } else if (q.type === "blank") {
      const b = quizState.blanks[q.id];
      const cnt = b && b.strokes ? b.strokes.length : 0;
      summary[q.id] = cnt > 0 ? `[handwritten:${cnt}]` : null;
    }
  }
  return "[QUIZ_ANSWERS] " + JSON.stringify(summary);
}
