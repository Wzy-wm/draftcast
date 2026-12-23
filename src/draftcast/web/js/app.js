// ==================== App State & Live SSE Sync ====================
let appState = null;
let sseConnected = false;
let lastAppliedVersion = -1;
let lastRenderedLectureId = "";
let lastRenderedQuizId = "";
const lastSeenLectureFeedbackId = new Map();
const lastSeenQuizFeedbackId = new Map();

function syncModeActionLabels() {
  const submitEl = document.getElementById("submitBtn");
  const submitSpan = submitEl.querySelector("span");
  const lecturePendingDrill =
    isLectureMode &&
    appState &&
    appState.pending_problem_id === activeProblemId &&
    appState.status === "submitted";
  if (!sending) {
    submitSpan.textContent = isQuizMode
      ? t("quizSubmitBtn")
      : isLectureMode
        ? lecturePendingDrill
          ? t("waitingDrill")
          : t("lectureDoneBtn")
        : t("submit");
    submitEl.disabled = loadingDraft || !!lecturePendingDrill;
  }
  document.getElementById("askBtn").textContent = isLectureMode
    ? t("lectureAskBtn")
    : t("askBtn");
  document.getElementById("clearBtn").textContent = isLectureMode
    ? t("clearInk")
    : t("clearPage");
}

function updateWorkspaceMode(prob) {
  const nextQuiz = typeof isQuizProblem === "function" && isQuizProblem(prob);
  const nextLecture = !nextQuiz && isLectureProblem(prob);
  const modeChanged = nextLecture !== isLectureMode || nextQuiz !== isQuizMode;
  isQuizMode = nextQuiz;
  isLectureMode = nextLecture;
  if (!isLectureMode && currentTool === "lasso") {
    setTool(lastDrawTool || "pen");
  }
  if (isQuizMode && currentTool === "highlighter") {
    setTool("pen");
  }
  if (modeChanged && typeof clearLassoStrokes === "function") {
    clearLassoStrokes();
  }
  document.getElementById("app").classList.toggle("lecture-mode", isLectureMode);
  document.getElementById("app").classList.toggle("quiz-mode", isQuizMode);
  document
    .getElementById("workspace")
    .classList.toggle("lecture-mode", isLectureMode);
  document
    .getElementById("workspace")
    .classList.toggle("quiz-mode", isQuizMode);
  syncModeActionLabels();
  syncLectureScrollClasses();
  if (typeof syncQuizPencilClasses === "function") syncQuizPencilClasses();
  updateCanvasHints();
}

// ==================== Floating Lasso Ask Confirmation Popover ====================
const lassoAskPopover = document.getElementById("lassoAskPopover");
const lassoNoteInput = document.getElementById("lassoNoteInput");
const lassoCancelBtn = document.getElementById("lassoCancelBtn");
const lassoConfirmBtn = document.getElementById("lassoConfirmBtn");

function hideLassoAskPopover() {
  if (lassoAskPopover) lassoAskPopover.style.display = "none";
}

function showLassoAskPopover() {
  if (!lassoAskPopover || !isLectureMode) return;
  const bounds = getLassoBounds();
  if (!bounds) {
    hideLassoAskPopover();
    return;
  }
  const pg = pages[pageIndex];
  const wrapW = lectureWrap.clientWidth || 1;
  const wrapH = lectureWrap.clientHeight || 1;
  const sx = wrapW / Math.max(1, (pg && pg.width) || wrapW);
  const sy = wrapH / Math.max(1, (pg && pg.height) || wrapH);

  const minX = bounds.minX * sx;
  const maxX = bounds.maxX * sx;
  const minY = bounds.minY * sy;
  const maxY = bounds.maxY * sy;

  lassoAskPopover.style.display = "flex";
  const popW = lassoAskPopover.offsetWidth || 268;
  const popH = lassoAskPopover.offsetHeight || 118;

  // Place cleanly below the circled region (flip above if near bottom edge)
  const left = Math.max(
    12,
    Math.min(wrapW - popW - 12, (minX + maxX) / 2 - popW / 2),
  );
  let top;
  if (maxY + 12 + popH <= wrapH - 12) {
    top = maxY + 12;
  } else {
    top = Math.max(12, minY - popH - 12);
  }
  lassoAskPopover.style.left = `${Math.round(left)}px`;
  lassoAskPopover.style.top = `${Math.round(top)}px`;
}

if (lassoAskPopover) {
  ["pointerdown", "touchstart", "click"].forEach((evName) => {
    lassoAskPopover.addEventListener(evName, (e) => e.stopPropagation());
  });
}
if (lassoCancelBtn) {
  lassoCancelBtn.addEventListener("click", () => {
    if (lassoNoteInput) lassoNoteInput.value = "";
    clearLassoStrokes();
  });
}
if (lassoConfirmBtn) {
  lassoConfirmBtn.addEventListener("click", async () => {
    const extra = lassoNoteInput ? lassoNoteInput.value.trim() : "";
    hideLassoAskPopover();
    const ok = await sendInk("question", extra);
    if (ok) {
      if (lassoNoteInput) lassoNoteInput.value = "";
      clearLassoStrokes();
    } else if (lassoStrokes.length) {
      showLassoAskPopover();
    }
  });
}
if (lassoNoteInput) {
  lassoNoteInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) {
      e.preventDefault();
      lassoConfirmBtn.click();
    }
  });
}

function renderStatus() {
  const pill = document.getElementById("statusPill");
  const txt = document.getElementById("statusText");
  pill.classList.remove("live", "waiting");
  if (
    appState &&
    appState.pending_problem_id === activeProblemId &&
    (appState.status === "submitted" || appState.status === "questioning")
  ) {
    pill.classList.add("waiting");
    if (appState.status === "questioning") {
      txt.textContent = t("waitingAsk");
    } else if (isLectureMode) {
      txt.textContent = t("waitingDrill");
    } else {
      txt.textContent = t("waiting");
    }
  } else if (sseConnected) {
    pill.classList.add("live");
    txt.textContent = t("live");
  } else {
    txt.textContent = t("offline");
  }
  syncModeActionLabels();
}

function renderProblemsSelect(state) {
  const sel = document.getElementById("problemSelect");
  const probs = state.problems || [];
  const mastery = state.mastery || {};
  sel.innerHTML = "";
  for (const p of probs) {
    const opt = document.createElement("option");
    opt.value = p.id;
    const m = mastery[p.id];
    const prefix =
      m === "mastered"
        ? "✅ "
        : m === "retry"
          ? "❌ "
          : m === "needs_review"
            ? "⚠️ "
            : typeof isQuizProblem === "function" && isQuizProblem(p)
              ? "📝 "
              : isLectureProblem(p)
                ? "📖 "
                : "";
    opt.textContent = `${prefix}[${p.id}] ${p.title}`;
    sel.appendChild(opt);
  }
  sel.add(new Option(t("scratch"), "__scratch__"));
  if (activeProblemId) {
    sel.value = activeProblemId;
  }
}

function renderActiveProblem(state) {
  const probs = state.problems || [];
  const prob = probs.find((p) => p.id === activeProblemId);
  updateWorkspaceMode(prob);

  if (!prob) {
    document.getElementById("problemMeta").innerHTML = "";
    document.getElementById("problemTitle").textContent =
      t("emptyProblemTitle");
    document.getElementById("problemSubtitle").style.display = "none";
    document.getElementById("problemDiagram").style.display = "none";
    document.getElementById("hintBox").style.display = "none";
    document.getElementById("problemBody").innerHTML =
      `<p style="color:var(--muted)">${escapeHtml(t("emptyProblemBody"))}</p>`;
    return;
  }

  if (isQuizMode) {
    const meta = document.getElementById("quizMeta");
    meta.innerHTML = "";
    const qb = document.createElement("span");
    qb.className = "tag quiz-badge";
    qb.textContent = t("quizBadge");
    meta.appendChild(qb);
    if (prob.level) {
      const s = document.createElement("span");
      s.className = "tag";
      s.textContent = prob.level;
      meta.appendChild(s);
    }
    if (prob.points) {
      const s = document.createElement("span");
      s.className = "tag neutral";
      s.textContent = `${prob.points} pts`;
      meta.appendChild(s);
    }
    const m = (state.mastery || {})[prob.id];
    if (m) {
      const s = document.createElement("span");
      s.className = `tag ${m}`;
      s.textContent = t(m);
      meta.appendChild(s);
    }
    for (const tg of prob.tags || []) {
      if (/^(quiz|测验)$/i.test(String(tg).trim())) continue;
      const s = document.createElement("span");
      s.className = "tag neutral";
      s.textContent = `#${tg}`;
      meta.appendChild(s);
    }
    document.getElementById("quizTitle").textContent = prob.title;
    const subEl = document.getElementById("quizSubtitle");
    if (prob.subtitle) {
      subEl.style.display = "block";
      subEl.textContent = prob.subtitle;
    } else {
      subEl.style.display = "none";
    }
    const introEl = document.getElementById("quizIntro");
    if (prob.body) {
      introEl.style.display = "block";
      introEl.innerHTML = renderMathText(prob.body);
    } else {
      introEl.style.display = "none";
    }
    if (lastRenderedQuizId !== prob.id) {
      lastRenderedQuizId = prob.id;
      if (quizScroll) quizScroll.scrollTop = 0;
    }
    if (!loadingDraft && typeof renderQuizQuestions === "function") {
      renderQuizQuestions(prob);
    }
    return;
  }

  const els = isLectureMode
    ? {
        meta: document.getElementById("lectureMeta"),
        title: document.getElementById("lectureTitle"),
        subtitle: document.getElementById("lectureSubtitle"),
        diagram: document.getElementById("lectureDiagram"),
        body: document.getElementById("lectureBody"),
        hintBox: document.getElementById("lectureHintBox"),
        hintBody: document.getElementById("lectureHintBody"),
      }
    : {
        meta: document.getElementById("problemMeta"),
        title: document.getElementById("problemTitle"),
        subtitle: document.getElementById("problemSubtitle"),
        diagram: document.getElementById("problemDiagram"),
        body: document.getElementById("problemBody"),
        hintBox: document.getElementById("hintBox"),
        hintBody: document.getElementById("hintBody"),
      };

  els.meta.innerHTML = "";
  if (isLectureMode) {
    const b = document.createElement("span");
    b.className = "tag lecture-badge";
    b.textContent = t("lectureBadge");
    els.meta.appendChild(b);
  }
  if (prob.level) {
    const s = document.createElement("span");
    s.className = "tag";
    s.textContent = prob.level;
    els.meta.appendChild(s);
  }
  if (prob.points) {
    const s = document.createElement("span");
    s.className = "tag neutral";
    s.textContent = `${prob.points} pts`;
    els.meta.appendChild(s);
  }
  const m = (state.mastery || {})[prob.id];
  if (m) {
    const s = document.createElement("span");
    s.className = `tag ${m}`;
    s.textContent = t(m);
    els.meta.appendChild(s);
  }
  for (const tg of prob.tags || []) {
    if (isLectureMode && /^(lecture|讲义|notes?)$/i.test(String(tg).trim())) {
      continue;
    }
    const s = document.createElement("span");
    s.className = "tag neutral";
    s.textContent = `#${tg}`;
    els.meta.appendChild(s);
  }

  els.title.textContent = prob.title;
  if (prob.subtitle) {
    els.subtitle.style.display = "block";
    els.subtitle.textContent = prob.subtitle;
  } else {
    els.subtitle.style.display = "none";
  }

  if (prob.diagram_svg) {
    els.diagram.style.display = "block";
    const image = new Image();
    image.alt = prob.title;
    if (isLectureMode) {
      image.onload = () => requestAnimationFrame(resizeCanvas);
    }
    image.src =
      "data:image/svg+xml;charset=utf-8," +
      encodeURIComponent(prob.diagram_svg);
    els.diagram.replaceChildren(image);
  } else {
    els.diagram.style.display = "none";
    els.diagram.innerHTML = "";
  }

  els.body.innerHTML = renderMathText(prob.body);

  if (prob.hint) {
    els.hintBox.style.display = "block";
    els.hintBody.innerHTML = renderMathText(prob.hint);
  } else {
    els.hintBox.style.display = "none";
  }

  if (isLectureMode) {
    if (lastRenderedLectureId !== prob.id) {
      lastRenderedLectureId = prob.id;
      lectureScroll.scrollTop = 0;
    }
    requestAnimationFrame(resizeCanvas);
  }
}

function renderFeedbackCard(els, state, lectureCard = false) {
  const fb =
    state.feedback_by_problem?.[activeProblemId] ||
    (state.feedback?.problem_id === activeProblemId ? state.feedback : null);
  const status =
    state.pending_problem_id === activeProblemId ? state.status : "ready";

  els.card.classList.remove("mastered", "needs_review", "retry", "waiting");

  if (status === "submitted" || status === "questioning") {
    els.card.style.display = "block";
    els.card.classList.add("waiting");
    els.title.textContent =
      status === "questioning"
        ? t("aiAnswering")
        : lectureCard
          ? t("aiPreparingDrill")
          : t("aiReviewing");
    els.score.style.display = "none";
    els.mastery.style.display = "none";
    els.summary.innerHTML = "";
    els.steps.innerHTML = "";
    els.subPreview.style.display = "none";
    return { visible: true, fb: null };
  }

  if (!fb) {
    els.card.style.display = "none";
    return { visible: false, fb: null };
  }

  els.card.style.display = "block";
  if (fb.mastery) els.card.classList.add(fb.mastery);
  const headerLabel = lectureCard ? t("lectureFeedback") : t("aiFeedback");
  els.title.textContent = `${headerLabel} · ${fb.problem_id}`;

  els.score.style.display = fb.score ? "inline-block" : "none";
  els.score.textContent = fb.score || "";

  if (fb.mastery) {
    els.mastery.style.display = "inline-block";
    els.mastery.className = `tag ${fb.mastery}`;
    els.mastery.textContent = t(fb.mastery);
  } else {
    els.mastery.style.display = "none";
  }

  els.summary.innerHTML = renderMathText(fb.summary || "");

  els.steps.innerHTML = "";
  const icons = { ok: "✅", wrong: "❌", warn: "⚠️", info: "💡" };
  for (const st of fb.steps || []) {
    const div = document.createElement("div");
    div.className = `step-item ${st.status || "info"}`;
    div.innerHTML =
      `<div class="step-label"><span>${icons[st.status] || "•"}</span><span>${escapeHtml(st.label)}</span></div>` +
      `<div class="md-content">${renderMathText(st.detail)}</div>`;
    els.steps.appendChild(div);
  }

  els.subPreview.style.display = addPreviews(els.subImages, fb)
    ? "block"
    : "none";
  return { visible: true, fb };
}

function renderFeedback(state) {
  const probEls = {
    card: document.getElementById("feedbackCard"),
    title: document.getElementById("fbTitle"),
    score: document.getElementById("fbScore"),
    mastery: document.getElementById("fbMastery"),
    summary: document.getElementById("fbSummary"),
    steps: document.getElementById("fbSteps"),
    subPreview: document.getElementById("fbSubPreview"),
    subImages: document.getElementById("fbSubImages"),
  };
  const lecEls = {
    card: document.getElementById("lectureFeedbackCard"),
    title: document.getElementById("lecFbTitle"),
    score: document.getElementById("lecFbScore"),
    mastery: document.getElementById("lecFbMastery"),
    summary: document.getElementById("lecFbSummary"),
    steps: document.getElementById("lecFbSteps"),
    subPreview: document.getElementById("lecFbSubPreview"),
    subImages: document.getElementById("lecFbSubImages"),
  };
  const quizEls = {
    card: document.getElementById("quizFeedbackCard"),
    title: document.getElementById("quizFbTitle"),
    score: document.getElementById("quizFbScore"),
    mastery: document.getElementById("quizFbMastery"),
    summary: document.getElementById("quizFbSummary"),
    steps: document.getElementById("quizFbSteps"),
    subPreview: document.getElementById("quizFbSubPreview"),
    subImages: document.getElementById("quizFbSubImages"),
  };
  const jumpBtn = document.getElementById("jumpFeedbackBtn");
  const jumpQuizBtn = document.getElementById("jumpQuizFeedbackBtn");

  if (isQuizMode) {
    probEls.card.style.display = "none";
    lecEls.card.style.display = "none";
    if (jumpBtn) jumpBtn.style.display = "none";
    const { visible, fb } = renderFeedbackCard(quizEls, state, false);
    if (jumpQuizBtn) jumpQuizBtn.style.display = visible ? "" : "none";
    if (fb && fb.id && lastSeenQuizFeedbackId.get(activeProblemId) !== fb.id) {
      const hadPrev = lastSeenQuizFeedbackId.has(activeProblemId);
      lastSeenQuizFeedbackId.set(activeProblemId, fb.id);
      if (hadPrev || state.event_reason === "feedback") {
        showToast(t("quizGradedToast"));
        requestAnimationFrame(() =>
          quizEls.card.scrollIntoView({ behavior: "smooth", block: "nearest" }),
        );
      }
    }
  } else if (isLectureMode) {
    probEls.card.style.display = "none";
    quizEls.card.style.display = "none";
    if (jumpQuizBtn) jumpQuizBtn.style.display = "none";
    const { visible, fb } = renderFeedbackCard(lecEls, state, true);
    if (jumpBtn) jumpBtn.style.display = visible ? "" : "none";
    if (fb && fb.id && lastSeenLectureFeedbackId.get(activeProblemId) !== fb.id) {
      const hadPrev = lastSeenLectureFeedbackId.has(activeProblemId);
      lastSeenLectureFeedbackId.set(activeProblemId, fb.id);
      if (hadPrev || state.event_reason === "feedback") {
        showToast(t("lectureReplyToast"));
        requestAnimationFrame(() =>
          lecEls.card.scrollIntoView({ behavior: "smooth", block: "nearest" }),
        );
      }
    }
  } else {
    lecEls.card.style.display = "none";
    quizEls.card.style.display = "none";
    if (jumpBtn) jumpBtn.style.display = "none";
    if (jumpQuizBtn) jumpQuizBtn.style.display = "none";
    renderFeedbackCard(probEls, state, false);
  }
}

function addPreviews(node, item) {
  node.replaceChildren();
  const urls = item.submission_urls?.length
    ? item.submission_urls
    : [item.submission_url].filter(Boolean);
  for (const url of urls) {
    const img = new Image();
    img.className = "mistake-img";
    img.src = url;
    img.loading = "lazy";
    img.alt = item.problem_id;
    img.onclick = () => openLightbox(img.src);
    node.appendChild(img);
  }
  return urls.length;
}

function renderMistakes(mistakes) {
  const badge = document.getElementById("mistakeCount");
  badge.style.display = mistakes.length > 0 ? "inline-flex" : "none";
  badge.textContent = String(mistakes.length);

  const body = document.getElementById("drawerBody");
  if (!mistakes.length) {
    body.innerHTML = `<p style="color:var(--muted);text-align:center;margin-top:40px">${t("noMistakes")}</p>`;
    return;
  }
  body.innerHTML = "";
  for (const m of mistakes) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
        <div class="problem-meta">
          <span class="tag ${m.mastery}">${t(m.mastery)}</span>
          ${m.score ? `<span class="tag neutral">${escapeHtml(m.score)}</span>` : ""}
        </div>
        <div style="font-weight:700;margin-bottom:6px">[${escapeHtml(m.problem_id)}] ${escapeHtml(m.title)}</div>
        <div class="md-content" style="font-size:13px;margin-bottom:8px">${renderMathText(m.summary)}</div>
        <div class="pages"></div>
        <button class="btn btn-soft jump-btn">${t("jumpToProblem")}</button>
      `;
    card.querySelector(".jump-btn").dataset.pid = m.problem_id;
    addPreviews(card.querySelector(".pages"), m);
    body.appendChild(card);
  }

  body.querySelectorAll(".jump-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectProblem(btn.dataset.pid);
      document.getElementById("drawerBackdrop").classList.remove("open");
    });
  });
}

function applyState(state) {
  if (state.version <= lastAppliedVersion) return;
  const changed = appState?.session_id !== state.session_id;
  appState = state;
  lastAppliedVersion = state.version;
  const exists =
    activeProblemId === "__scratch__" ||
    state.problems.some((p) => p.id === activeProblemId);
  const pid =
    changed || !exists || state.force_problem_sync
      ? state.current_problem_id || state.problems[0]?.id || "__scratch__"
      : activeProblemId;
  if (draftKey(state, pid) !== activeDraftKey) loadDraftLocal(pid);
  renderProblemsSelect(state);
  renderActiveProblem(state);
  renderFeedback(state);
  renderMistakes(state.mistakes || []);
  renderStatus();
}

async function selectProblem(pid) {
  if (!pid) return;
  if (pid !== activeProblemId) loadDraftLocal(pid);
  if (appState) {
    renderProblemsSelect(appState);
    renderActiveProblem(appState);
    renderFeedback(appState);
  }
  try {
    const response = await fetch(apiUrl("/api/select"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        problem_id: pid,
        session_id: appState.session_id,
      }),
    });
    if (!response.ok) throw Error("Selection failed");
  } catch {
    showToast(t("offline"));
  }
}

document.getElementById("problemSelect").addEventListener("change", (e) => {
  selectProblem(e.target.value);
});

// ==================== Submit Handwriting & Follow-Up ====================
const submitBtn = document.getElementById("submitBtn");
const askBtn = document.getElementById("askBtn");
const jumpFeedbackBtn = document.getElementById("jumpFeedbackBtn");
if (jumpFeedbackBtn) {
  jumpFeedbackBtn.addEventListener("click", () => {
    document
      .getElementById("lectureFeedbackCard")
      .scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
}
const jumpQuizFeedbackBtn = document.getElementById("jumpQuizFeedbackBtn");
if (jumpQuizFeedbackBtn) {
  jumpQuizFeedbackBtn.addEventListener("click", () => {
    document
      .getElementById("quizFeedbackCard")
      .scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
}
submitBtn.onclick = () =>
  sendInk(activeProblemId === "__scratch__" ? "question" : "submission");
askBtn.onclick = () => {
  if (isLectureMode) {
    const pg = pages[0];
    if (!lassoStrokes.length && (!pg || !pg.strokes.length)) {
      setTool("lasso");
      showToast(t("lassoSwitchedToast"));
      return;
    }
    if (lassoStrokes.length) {
      lassoConfirmBtn.click();
      return;
    }
  }
  sendInk("question");
};
let sending = false;
async function sendInk(kind, extraNote = "") {
  if (loadingDraft || sending || !appState) return false;
  commitStroke();
  if (typeof commitBlankStroke === "function") commitBlankStroke();

  const probs = (appState && appState.problems) || [];
  const curProb = probs.find((p) => p.id === activeProblemId);

  let nonEmptyPages = [];
  let note = "";
  if (isQuizMode) {
    const { done } = countQuizProgress(curProb);
    if (done === 0) {
      showToast(t("quizEmptyToast"));
      return false;
    }
    note = buildQuizSummaryNote(curProb);
  } else if (isLectureMode) {
    const pg = pages[0];
    const hasLasso = lassoStrokes.length > 0;
    if (kind === "question") {
      if (!hasLasso && (!pg || !pg.strokes.length)) {
        showToast(t("lectureAskEmptyToast"));
        return false;
      }
      note = extraNote
        ? `[LECTURE_QUESTION] ${extraNote}`
        : "[LECTURE_QUESTION]";
    } else {
      note = "[LECTURE_DONE]";
    }
  } else {
    nonEmptyPages = pages.filter((pg) => pg.strokes.length > 0);
    if (!nonEmptyPages.length) {
      showToast(t("emptyCanvasToast"));
      return false;
    }
  }

  const btn = document.getElementById("submitBtn");
  sending = submitBtn.disabled = askBtn.disabled = true;
  if (lassoConfirmBtn) lassoConfirmBtn.disabled = true;
  btn.querySelector("span").textContent = t("submitting");

  try {
    let rendered;
    if (isQuizMode) {
      rendered = await renderLectureToPngDataUrls(quizCaptureWrap, null, {
        firstPageOnly: false,
        strokesOnly: false,
      });
    } else if (isLectureMode) {
      const pg = pages[0];
      const hasInk = (pg && pg.strokes.length > 0) || lassoStrokes.length > 0;
      rendered = await renderLectureToPngDataUrls(lectureWrap, pg, {
        firstPageOnly: kind === "submission" && !hasInk,
        strokesOnly: kind === "question",
        extraStrokes: lassoStrokes,
      });
    } else {
      rendered = nonEmptyPages.map((pg) => renderPageToPngDataUrl(pg));
    }
    const res = await fetch(apiUrl("/api/submit"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        problem_id: activeProblemId,
        kind,
        session_id: appState.session_id,
        revision: curProb?.revision,
        problem_title: curProb ? curProb.title : "",
        pages: rendered,
        note,
      }),
    });
    if (!res.ok) throw new Error((await res.json()).error || "Submit failed");
    showToast(
      t(
        kind === "question"
          ? "questionSentToast"
          : isLectureMode
            ? "lectureDoneToast"
            : "submittedToast",
      ),
    );
    return true;
  } catch (err) {
    showToast(`Error: ${err.message}`);
    return false;
  } finally {
    sending = false;
    submitBtn.disabled = askBtn.disabled = loadingDraft;
    if (lassoConfirmBtn) lassoConfirmBtn.disabled = loadingDraft;
    syncModeActionLabels();
  }
}
// ==================== Drawer, Lightbox & Language ====================
document.getElementById("mistakesBtn").addEventListener("click", () => {
  document.getElementById("drawerBackdrop").classList.add("open");
});
document.getElementById("closeDrawerBtn").addEventListener("click", () => {
  document.getElementById("drawerBackdrop").classList.remove("open");
});
document.getElementById("drawerBackdrop").addEventListener("click", () => {
  document.getElementById("drawerBackdrop").classList.remove("open");
});
document.getElementById("exportLink").href = apiUrl("/api/export.zip");

function openLightbox(src) {
  document.getElementById("lightboxImg").src = src;
  document.getElementById("lightbox").classList.add("open");
}
document
  .querySelectorAll(".drawer")
  .forEach((drawer) =>
    drawer.addEventListener("click", (e) => e.stopPropagation()),
  );
document.getElementById("lightbox").addEventListener("click", () => {
  document.getElementById("lightbox").classList.remove("open");
});

// ==================== Settings Drawer Bindings ====================
const settingsBackdrop = document.getElementById("settingsBackdrop");
const optTwoFingerUndo = document.getElementById("optTwoFingerUndo");
const optThreeFingerRedo = document.getElementById("optThreeFingerRedo");
const optStylusBtn = document.getElementById("optStylusBtn");
const optPencilOnly = document.getElementById("optPencilOnly");
const optWatermark = document.getElementById("optWatermark");

function syncSettingsUI() {
  optTwoFingerUndo.checked = settings.twoFingerUndo;
  optThreeFingerRedo.checked = settings.threeFingerRedo;
  optStylusBtn.checked = settings.stylusButtons;
  optPencilOnly.checked = pencilOnly;
  optWatermark.checked = settings.showWatermark;
  updateCanvasHints();
}

document.getElementById("settingsBtn").addEventListener("click", () => {
  syncSettingsUI();
  settingsBackdrop.classList.add("open");
});
document.getElementById("closeSettingsBtn").addEventListener("click", () => {
  settingsBackdrop.classList.remove("open");
});
settingsBackdrop.addEventListener("click", () => {
  settingsBackdrop.classList.remove("open");
});

optTwoFingerUndo.addEventListener("change", () => {
  settings.twoFingerUndo = optTwoFingerUndo.checked;
  saveSettings();
});
optThreeFingerRedo.addEventListener("change", () => {
  settings.threeFingerRedo = optThreeFingerRedo.checked;
  saveSettings();
});
optStylusBtn.addEventListener("change", () => {
  settings.stylusButtons = optStylusBtn.checked;
  saveSettings();
});
optPencilOnly.addEventListener("change", () => {
  pencilOnly = optPencilOnly.checked;
  settings.pencilOnly = pencilOnly;
  updateCanvasHints();
  saveSettings();
});
optWatermark.addEventListener("change", () => {
  settings.showWatermark = optWatermark.checked;
  updateCanvasHints();
  saveSettings();
});

document.getElementById("langZhBtn").addEventListener("click", () => {
  lang = "zh";
  saveSettings();
  applyI18n();
});
document.getElementById("langEnBtn").addEventListener("click", () => {
  lang = "en";
  saveSettings();
  applyI18n();
});

// ==================== SSE Connection with Auto-Fallback ====================
function connectSSE() {
  const es = new EventSource(apiUrl("/api/events"));
  es.addEventListener("state", (ev) => {
    sseConnected = true;
    try {
      applyState(JSON.parse(ev.data));
    } catch (err) {
      console.error(err);
    }
  });
  es.onopen = () => {
    sseConnected = true;
    renderStatus();
  };
  es.onerror = () => {
    sseConnected = false;
    if (es.readyState === EventSource.CLOSED) setTimeout(connectSSE, 3000);
    renderStatus();
  };
}

async function fetchInitialState() {
  try {
    const res = await fetch(apiUrl("/api/state"));
    if (res.ok) applyState(await res.json());
  } catch {}
}

// Wait for KaTeX deferred load to re-render math cleanly once ready
window.addEventListener("load", () => {
  resizeCanvas();
  if (appState) {
    renderActiveProblem(appState);
    renderFeedback(appState);
  }
});
window.addEventListener("resize", () => {
  requestAnimationFrame(() => {
    resizeCanvas();
    if (typeof resizeAllBlankCanvases === "function") resizeAllBlankCanvases();
  });
});
if (typeof ResizeObserver !== "undefined") {
  const ro = new ResizeObserver(() => {
    requestAnimationFrame(() => {
      resizeCanvas();
      if (typeof resizeAllBlankCanvases === "function")
        resizeAllBlankCanvases();
    });
  });
  ro.observe(stage);
  if (lectureWrap) ro.observe(lectureWrap);
  if (quizCaptureWrap) ro.observe(quizCaptureWrap);
}

syncSettingsUI();
applyI18n();
syncToolbarUI();
resizeCanvas();
window.addEventListener("pagehide", () => {
  commitStroke();
  if (typeof commitBlankStroke === "function") commitBlankStroke();
});
fetchInitialState();
connectSSE();
