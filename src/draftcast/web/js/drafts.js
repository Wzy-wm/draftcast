// A page and the index pointing to it are committed together.
let activeDraftKey = "";
let loadingDraft = true;
const draftCache = new Map();
const draftDB = new Promise((resolve) => {
  try {
    const request = indexedDB.open("draftcast-ink", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("pages");
    request.onsuccess = () => resolve(request.result);
    request.onerror = request.onblocked = () => resolve(null);
  } catch {
    resolve(null);
  }
});

function draftKey(state, pid) {
  const revision =
    state.problems.find((p) => p.id === pid)?.revision || "original";
  return JSON.stringify([state.session_id, pid, revision]);
}

function warnDraft() {
  const el = document.getElementById("saveAlert");
  el.hidden = false;
  el.textContent = t("saveError");
}

function saveDraftLocal() {
  if (!activeDraftKey || loadingDraft) return;
  const key = activeDraftKey;
  const index = pageIndex,
    count = pages.length;
  const { width, height, paper, strokes } = pages[index];
  draftCache.set(key, pages);
  const data = { width, height, paper, strokes };
  // Navigation can abort IndexedDB commits. Replay the last pending page on reload.
  const journal = "pending:" + key + ":" + index;
  let stamp;
  try {
    stamp = JSON.stringify({ data, count });
    sessionStorage.setItem(journal, stamp);
  } catch {
    /* IndexedDB remains the primary store. */
  }
  draftDB
    .then((db) => {
      if (!db) {
        try {
          localStorage.setItem(key, JSON.stringify(draftCache.get(key)));
        } catch {
          warnDraft();
        }
        return;
      }
      const tx = db.transaction("pages", "readwrite");
      const store = tx.objectStore("pages");
      store.put(data, [key, index]);
      store.put(count, key);
      tx.onabort = warnDraft;
      tx.oncomplete = () => {
        try {
          if (stamp && sessionStorage.getItem(journal) === stamp)
            sessionStorage.removeItem(journal);
        } catch {}
      };
    })
    .catch(warnDraft);
}

async function readPages(key, pid, legacy) {
  const db = await draftDB;
  if (db) {
    const saved = await new Promise((resolve, reject) => {
      const tx = db.transaction("pages");
      const store = tx.objectStore("pages");
      const result = [];
      const cursor = store.openCursor(IDBKeyRange.bound([key, 0], [key, 99999]));
      cursor.onsuccess = () => {
        const row = cursor.result;
        if (!row) return;
        result[row.key[1]] = row.value;
        row.continue();
      };
      tx.oncomplete = () => resolve(result);
      tx.onabort = () => reject(tx.error);
    });
    try {
      for (let i = 0; i < 24; i++) {
        const pending = sessionStorage.getItem("pending:" + key + ":" + i);
        if (pending) {
          const {data, count} = JSON.parse(pending);
          saved[i] = data;
          const tx = db.transaction("pages", "readwrite");
          tx.objectStore("pages").put(data, [key, i]);
          tx.objectStore("pages").put(count, key);
          tx.onabort = warnDraft;
          tx.oncomplete = () => {
            const name = "pending:" + key + ":" + i;
            if (sessionStorage.getItem(name) === pending) sessionStorage.removeItem(name);
          };
        }
      }
    } catch {
      warnDraft();
    }
    if (saved.length) return Array.from(saved, (pg) => pg || newPage());
  }
  const fallback =
    localStorage.getItem(key) ||
    (legacy && localStorage.getItem("draftcast_ink_v1_" + pid));
  if (fallback) {
    const saved = JSON.parse(fallback);
    for (const page of saved) {
      if (!page.width) {
        page.width = stage.clientWidth;
        page.height = stage.clientHeight;
        for (const stroke of page.strokes)
          for (const [x, y] of stroke.points) {
            page.width = Math.max(page.width, x + 12);
            page.height = Math.max(page.height, y + 12);
          }
      }
    }
    if (db) {
      const tx = db.transaction("pages", "readwrite");
      const store = tx.objectStore("pages");
      saved.forEach((pg, i) => store.put(pg, [key, i]));
      store.put(saved.length, key);
      tx.onabort = warnDraft;
    }
    return saved;
  }
  return [newPage()];
}

async function loadDraftLocal(pid) {
  commitStroke();
  if (typeof commitBlankStroke === "function") commitBlankStroke();
  if (typeof clearLassoStrokes === "function") clearLassoStrokes();
  activeProblemId = pid;
  const incomingProb = (appState?.problems || []).find((p) => p.id === pid);
  if (typeof updateWorkspaceMode === "function" && appState) {
    updateWorkspaceMode(incomingProb);
  }
  const key = (activeDraftKey = draftKey(appState, pid));
  pageIndex = 0;
  loadingDraft = true;
  stage.style.visibility = "hidden";
  if (lectureCanvas) lectureCanvas.style.visibility = "hidden";
  document
    .querySelectorAll(
      ".toolbar button,.page-controls button,#askBtn,#submitBtn",
    )
    .forEach((b) => (b.disabled = true));
  try {
    if (isQuizMode && typeof readQuizState === "function") {
      const savedQuiz = await readQuizState(key);
      if (key !== activeDraftKey) return;
      quizState = savedQuiz;
      quizDraftCache.set(key, quizState);
      pages = [newPage()];
    } else {
      const saved =
        draftCache.get(key) || (await readPages(key, pid, appState.legacy));
      if (key !== activeDraftKey) return;
      pages = saved.map((pg) => ({ ...newPage(), ...pg, redo: pg.redo || [] }));
      draftCache.set(key, pages);
    }
  } catch {
    if (key !== activeDraftKey) return;
    warnDraft();
    return;
  }
  loadingDraft = false;
  stage.style.visibility = "visible";
  if (lectureCanvas) lectureCanvas.style.visibility = "visible";
  document
    .querySelectorAll(
      ".toolbar button,.page-controls button,#askBtn,#submitBtn",
    )
    .forEach((b) => (b.disabled = false));
  updatePageControls();
  if (isQuizMode && typeof renderQuizQuestions === "function") {
    renderQuizQuestions(incomingProb);
  } else {
    resizeCanvas();
  }
}
