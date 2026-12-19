// ==================== App State & Live SSE Sync ====================
let appState = null;
let sseConnected = false;
let lastAppliedVersion = -1;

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
    txt.textContent = t("waiting");
  } else if (sseConnected) {
    pill.classList.add("live");
    txt.textContent = t("live");
  } else {
    txt.textContent = t("offline");
  }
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

  const meta = document.getElementById("problemMeta");
  meta.innerHTML = "";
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
    const s = document.createElement("span");
    s.className = "tag neutral";
    s.textContent = `#${tg}`;
    meta.appendChild(s);
  }

  document.getElementById("problemTitle").textContent = prob.title;
  const subEl = document.getElementById("problemSubtitle");
  if (prob.subtitle) {
    subEl.style.display = "block";
    subEl.textContent = prob.subtitle;
  } else {
    subEl.style.display = "none";
  }

  const diagEl = document.getElementById("problemDiagram");
  if (prob.diagram_svg) {
    diagEl.style.display = "block";
    const image = new Image();
    image.alt = prob.title;
    image.src =
      "data:image/svg+xml;charset=utf-8," +
      encodeURIComponent(prob.diagram_svg);
    diagEl.replaceChildren(image);
  } else {
    diagEl.style.display = "none";
    diagEl.innerHTML = "";
  }

  document.getElementById("problemBody").innerHTML = renderMathText(prob.body);

  const hintBox = document.getElementById("hintBox");
  if (prob.hint) {
    hintBox.style.display = "block";
    document.getElementById("hintBody").innerHTML = renderMathText(prob.hint);
  } else {
    hintBox.style.display = "none";
  }
}

function renderFeedback(state) {
  const card = document.getElementById("feedbackCard");
  const fb =
    state.feedback_by_problem?.[activeProblemId] ||
    (state.feedback?.problem_id === activeProblemId ? state.feedback : null);
  const status =
    state.pending_problem_id === activeProblemId ? state.status : "ready";

  card.classList.remove("mastered", "needs_review", "retry", "waiting");

  if (status === "submitted" || status === "questioning") {
    card.style.display = "block";
    card.classList.add("waiting");
    document.getElementById("fbTitle").textContent =
      status === "questioning" ? t("aiAnswering") : t("aiReviewing");
    document.getElementById("fbScore").style.display = "none";
    document.getElementById("fbMastery").style.display = "none";
    document.getElementById("fbSummary").innerHTML = "";
    document.getElementById("fbSteps").innerHTML = "";
    document.getElementById("fbSubPreview").style.display = "none";
    return;
  }

  if (!fb) {
    card.style.display = "none";
    return;
  }

  card.style.display = "block";
  if (fb.mastery) card.classList.add(fb.mastery);
  document.getElementById("fbTitle").textContent =
    `${t("aiFeedback")} · ${fb.problem_id}`;

  const scoreEl = document.getElementById("fbScore");
  scoreEl.style.display = fb.score ? "inline-block" : "none";
  scoreEl.textContent = fb.score || "";

  const mEl = document.getElementById("fbMastery");
  if (fb.mastery) {
    mEl.style.display = "inline-block";
    mEl.className = `tag ${fb.mastery}`;
    mEl.textContent = t(fb.mastery);
  } else {
    mEl.style.display = "none";
  }

  document.getElementById("fbSummary").innerHTML = renderMathText(
    fb.summary || "",
  );

  const stepsEl = document.getElementById("fbSteps");
  stepsEl.innerHTML = "";
  const icons = { ok: "✅", wrong: "❌", warn: "⚠️", info: "💡" };
  for (const st of fb.steps || []) {
    const div = document.createElement("div");
    div.className = `step-item ${st.status || "info"}`;
    div.innerHTML =
      `<div class="step-label"><span>${icons[st.status] || "•"}</span><span>${escapeHtml(st.label)}</span></div>` +
      `<div class="md-content">${renderMathText(st.detail)}</div>`;
    stepsEl.appendChild(div);
  }

  const prevBox = document.getElementById("fbSubPreview");
  prevBox.style.display = addPreviews(
    document.getElementById("fbSubImages"),
    fb,
  )
    ? "block"
    : "none";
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
submitBtn.onclick = () =>
  sendInk(activeProblemId === "__scratch__" ? "question" : "submission");
askBtn.onclick = () => sendInk("question");
let sending = false;
async function sendInk(kind) {
  if (loadingDraft || sending || !appState) return;
  commitStroke();
  const nonEmptyPages = pages.filter((pg) => pg.strokes.length > 0);
  if (!nonEmptyPages.length) {
    showToast(t("emptyCanvasToast"));
    return;
  }
  const btn = document.getElementById("submitBtn");
  sending = submitBtn.disabled = askBtn.disabled = true;
  btn.querySelector("span").textContent = t("submitting");

  try {
    const rendered = nonEmptyPages.map((pg) => renderPageToPngDataUrl(pg));
    const probs = (appState && appState.problems) || [];
    const curProb = probs.find((p) => p.id === activeProblemId);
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
        note: "",
      }),
    });
    if (!res.ok) throw new Error((await res.json()).error || "Submit failed");
    showToast(t(kind === "question" ? "questionSentToast" : "submittedToast"));
  } catch (err) {
    showToast(`Error: ${err.message}`);
  } finally {
    sending = false;
    submitBtn.disabled = askBtn.disabled = loadingDraft;
    btn.querySelector("span").textContent = t("submit");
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
window.addEventListener("resize", () => requestAnimationFrame(resizeCanvas));
if (typeof ResizeObserver !== "undefined") {
  new ResizeObserver(() => requestAnimationFrame(resizeCanvas)).observe(stage);
}

syncSettingsUI();
applyI18n();
syncToolbarUI();
resizeCanvas();
window.addEventListener("pagehide", commitStroke);
fetchInitialState();
connectSSE();
