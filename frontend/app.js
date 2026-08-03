// ============================================================================
// Dialèt de Brèsa - Frontend logic
// ============================================================================
// Configurazione: modifica API_BASE se il backend gira su un host/porta diversi.
const API_BASE = window.API_BASE_URL || "http://127.0.0.1:8000";

// ---------------------------------------------------------------------------
// Stato applicazione
// ---------------------------------------------------------------------------
const state = {
  direction: "bs_to_it", // oppure "it_to_bs"
  lastResult: null,      // ultima risposta di /api/translate
  lastSourceText: "",
};

// ---------------------------------------------------------------------------
// Elementi DOM
// ---------------------------------------------------------------------------
const el = {
  sourceText: document.getElementById("sourceText"),
  sourceCount: document.getElementById("sourceCount"),
  sourceLangLabel: document.getElementById("sourceLangLabel"),
  targetLangLabel: document.getElementById("targetLangLabel"),
  outputArea: document.getElementById("outputArea"),
  translateBtn: document.getElementById("translateBtn"),
  swapBtn: document.getElementById("swapBtn"),
  correctBtn: document.getElementById("correctBtn"),
  fallbackBadge: document.getElementById("fallbackBadge"),

  statsToggle: document.getElementById("statsToggle"),
  panelOverlay: document.getElementById("panelOverlay"),
  dictPanel: document.getElementById("dictPanel"),
  closePanel: document.getElementById("closePanel"),
  tabBtns: document.querySelectorAll(".tab-btn"),
  tabContents: document.querySelectorAll(".tab-content"),

  dictSearchInput: document.getElementById("dictSearchInput"),
  dictResults: document.getElementById("dictResults"),
  dictStats: document.getElementById("dictStats"),

  addWordForm: document.getElementById("addWordForm"),
  addWordFeedback: document.getElementById("addWordFeedback"),

  pendingList: document.getElementById("pendingList"),

  wordTooltip: document.getElementById("wordTooltip"),
  wordTooltipText: document.getElementById("wordTooltipText"),
  wordTooltipAdd: document.getElementById("wordTooltipAdd"),

  correctModalOverlay: document.getElementById("correctModalOverlay"),
  correctForm: document.getElementById("correctForm"),
  cancelCorrect: document.getElementById("cancelCorrect"),
  correctFeedback: document.getElementById("correctFeedback"),
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
async function apiFetch(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`Errore API (${res.status}): ${body}`);
  }
  return res.json();
}

function debounce(fn, delay) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), delay);
  };
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ---------------------------------------------------------------------------
// Traduzione
// ---------------------------------------------------------------------------
function updateLangLabels() {
  if (state.direction === "bs_to_it") {
    el.sourceLangLabel.textContent = "Bresciano";
    el.targetLangLabel.textContent = "Italiano";
    el.sourceText.placeholder = "Es: Mé encö gó de na a ciapà 'l tréno...";
  } else {
    el.sourceLangLabel.textContent = "Italiano";
    el.targetLangLabel.textContent = "Bresciano";
    el.sourceText.placeholder = "Es: Oggi devo andare a prendere il treno...";
  }
}

el.swapBtn.addEventListener("click", () => {
  state.direction = state.direction === "bs_to_it" ? "it_to_bs" : "bs_to_it";
  updateLangLabels();
  // Se c'era già una traduzione, scambia anche i testi per comodità
  if (state.lastResult) {
    el.sourceText.value = state.lastResult.translated_text;
  }
  el.outputArea.innerHTML = '<span class="text-ink/30 italic">La traduzione comparirà qui...</span>';
  el.correctBtn.disabled = true;
  updateCharCount();
});

function updateCharCount() {
  const n = el.sourceText.value.length;
  el.sourceCount.textContent = `${n} caratter${n === 1 ? "e" : "i"}`;
}
el.sourceText.addEventListener("input", updateCharCount);

async function translate() {
  const text = el.sourceText.value.trim();
  if (!text) return;

  el.translateBtn.disabled = true;
  el.translateBtn.textContent = "Traduzione...";

  try {
    const result = await apiFetch("/api/translate", {
      method: "POST",
      body: JSON.stringify({ text, direction: state.direction }),
    });
    state.lastResult = result;
    state.lastSourceText = text;
    renderOutput(result);
    el.correctBtn.disabled = false;
  } catch (err) {
    el.outputArea.innerHTML = `<span class="text-brick">⚠️ Impossibile contattare il server di traduzione. (${escapeHtml(err.message)})</span>`;
  } finally {
    el.translateBtn.disabled = false;
    el.translateBtn.innerHTML = `
      <svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 8l6 6"/><path d="M4 14l6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="M22 22l-5-10-5 10"/><path d="M14 18h6"/></svg>
      Traduci`;
  }
}
el.translateBtn.addEventListener("click", translate);
el.sourceText.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") translate();
});

function renderOutput(result) {
  const { tokens, untranslated_count, total_words } = result;

  if (untranslated_count > 0) {
    el.fallbackBadge.classList.remove("hidden");
    el.fallbackBadge.textContent = `${untranslated_count}/${total_words} parole non trovate`;
  } else {
    el.fallbackBadge.classList.add("hidden");
  }

  const html = tokens
    .map((t, idx) => {
      if (t.is_space) return escapeHtml(t.translated);
      if (t.fallback) {
        return `<span class="fallback-word" data-idx="${idx}" data-word="${escapeHtml(t.original)}">${escapeHtml(t.translated)}</span>`;
      }
      return `<span class="matched-word" title="${escapeHtml(t.original)}">${escapeHtml(t.translated)}</span>`;
    })
    .join("");

  el.outputArea.innerHTML = html || '<span class="text-ink/30 italic">Nessun testo.</span>';

  // Collega i listener alle parole fallback per il tooltip
  el.outputArea.querySelectorAll(".fallback-word").forEach((span) => {
    span.addEventListener("click", (e) => showWordTooltip(e, span.dataset.word));
  });
}

// ---------------------------------------------------------------------------
// Tooltip parola non tradotta -> "Aggiungi la traduzione bresciana per questa parola"
// ---------------------------------------------------------------------------
let tooltipWord = null;

function showWordTooltip(e, word) {
  tooltipWord = word;
  const label =
    state.direction === "bs_to_it"
      ? `"${word}" non è nel dizionario bresciano.`
      : `Aggiungi la traduzione bresciana per "${word}".`;
  el.wordTooltipText.textContent = label;

  const rect = e.target.getBoundingClientRect();
  el.wordTooltip.style.top = `${rect.bottom + window.scrollY + 6}px`;
  el.wordTooltip.style.left = `${Math.min(rect.left + window.scrollX, window.innerWidth - 240)}px`;
  el.wordTooltip.classList.remove("hidden");
}

document.addEventListener("click", (e) => {
  if (
    !el.wordTooltip.contains(e.target) &&
    !e.target.classList.contains("fallback-word")
  ) {
    el.wordTooltip.classList.add("hidden");
  }
});

el.wordTooltipAdd.addEventListener("click", () => {
  el.wordTooltip.classList.add("hidden");
  openPanel("add");
  if (tooltipWord) {
    const bsField = el.addWordForm.elements["bs"];
    const itField = el.addWordForm.elements["it"];
    if (state.direction === "bs_to_it") {
      bsField.value = tooltipWord;
      itField.value = "";
      itField.focus();
    } else {
      itField.value = tooltipWord;
      bsField.value = "";
      bsField.focus();
    }
  }
});

// ---------------------------------------------------------------------------
// Pannello laterale: Dizionario / Aggiungi parola / In revisione
// ---------------------------------------------------------------------------
function openPanel(tab = "search") {
  el.panelOverlay.classList.remove("hidden");
  el.dictPanel.classList.remove("hidden");
  switchTab(tab);
  if (tab === "pending") loadPending();
  if (tab === "search") loadStats();
}
function closePanelFn() {
  el.panelOverlay.classList.add("hidden");
  el.dictPanel.classList.add("hidden");
}
el.statsToggle.addEventListener("click", () => openPanel("search"));
el.closePanel.addEventListener("click", closePanelFn);
el.panelOverlay.addEventListener("click", closePanelFn);

function switchTab(tabName) {
  el.tabBtns.forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("border-gold", active);
    btn.classList.toggle("text-forest", active);
    btn.classList.toggle("border-transparent", !active);
    btn.classList.toggle("text-ink/50", !active);
  });
  el.tabContents.forEach((c) => {
    c.classList.toggle("hidden", c.id !== `tab-${tabName}`);
  });
}
el.tabBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    switchTab(btn.dataset.tab);
    if (btn.dataset.tab === "pending") loadPending();
    if (btn.dataset.tab === "search") loadStats();
  });
});

// ---- Ricerca dizionario ----
const doDictSearch = debounce(async (q) => {
  if (!q.trim()) {
    el.dictResults.innerHTML = "";
    return;
  }
  try {
    const data = await apiFetch(`/api/dictionary/search?q=${encodeURIComponent(q)}`);
    if (data.results.length === 0) {
      el.dictResults.innerHTML = `<p class="text-ink/40 italic">Nessun risultato per "${escapeHtml(q)}".</p>`;
      return;
    }
    el.dictResults.innerHTML = data.results
      .map(
        (r) => `
        <div class="border border-paperdark rounded-lg p-2.5 bg-white">
          <div class="flex items-baseline justify-between">
            <span class="font-display font-semibold text-forest">${escapeHtml(r.bs)}</span>
            <span class="text-xs text-ink/40 font-mono">${escapeHtml(r.pos || "")}</span>
          </div>
          <div class="text-ink/70">→ ${escapeHtml(r.it)}</div>
          ${r.notes ? `<div class="text-xs text-ink/40 mt-1">${escapeHtml(r.notes)}</div>` : ""}
        </div>`
      )
      .join("");
  } catch (err) {
    el.dictResults.innerHTML = `<p class="text-brick">Errore nella ricerca.</p>`;
  }
}, 300);

el.dictSearchInput.addEventListener("input", (e) => doDictSearch(e.target.value));

async function loadStats() {
  try {
    const stats = await apiFetch("/api/dictionary/stats");
    el.dictStats.textContent = `${stats.total_entries} voci totali · ${stats.community_entries} dalla community · ${stats.pending_contributions} in revisione`;
  } catch {
    el.dictStats.textContent = "";
  }
}

// ---- Aggiungi parola ----
el.addWordForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(el.addWordForm);
  const payload = {
    bs: formData.get("bs").trim(),
    it: formData.get("it").trim(),
    notes: formData.get("notes")?.trim() || null,
    author: formData.get("author")?.trim() || "anonimo",
  };
  try {
    await apiFetch("/api/contributions/word", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    el.addWordFeedback.classList.remove("hidden");
    el.addWordFeedback.className = "text-sm rounded-lg p-3 bg-forest/10 text-forest";
    el.addWordFeedback.textContent = "Grazie! Il tuo contributo è stato inviato ed è in attesa di revisione. 🌱";
    el.addWordForm.reset();
  } catch (err) {
    el.addWordFeedback.classList.remove("hidden");
    el.addWordFeedback.className = "text-sm rounded-lg p-3 bg-brick/10 text-brick";
    el.addWordFeedback.textContent = "Errore nell'invio. Riprova più tardi.";
  }
});

// ---- Lista contributi in revisione ----
async function loadPending() {
  el.pendingList.innerHTML = `<p class="text-ink/40 italic">Caricamento...</p>`;
  try {
    const data = await apiFetch("/api/contributions?status=pending");
    if (data.length === 0) {
      el.pendingList.innerHTML = `<p class="text-ink/40 italic">Nessun contributo in attesa. 🎉</p>`;
      return;
    }
    el.pendingList.innerHTML = data
      .map((c) => {
        if (c.type === "new_word") {
          return `
          <div class="border border-paperdark rounded-lg p-2.5 bg-white">
            <div class="flex items-center justify-between">
              <span class="text-xs uppercase tracking-wide text-gold font-semibold">Nuova parola</span>
              <span class="text-xs text-ink/30">${new Date(c.created_at).toLocaleDateString("it-IT")}</span>
            </div>
            <div class="mt-1"><strong class="text-forest">${escapeHtml(c.bs)}</strong> → ${escapeHtml(c.it)}</div>
            ${c.notes ? `<div class="text-xs text-ink/40 mt-1">${escapeHtml(c.notes)}</div>` : ""}
            <div class="text-xs text-ink/30 mt-1">da ${escapeHtml(c.author || "anonimo")}</div>
          </div>`;
        }
        return `
        <div class="border border-paperdark rounded-lg p-2.5 bg-white">
          <div class="flex items-center justify-between">
            <span class="text-xs uppercase tracking-wide text-brick font-semibold">Correzione frase</span>
            <span class="text-xs text-ink/30">${new Date(c.created_at).toLocaleDateString("it-IT")}</span>
          </div>
          <div class="text-xs text-ink/40 mt-1">Originale: ${escapeHtml(c.original_text)}</div>
          <div class="text-xs text-ink/40">Sistema: ${escapeHtml(c.machine_translation)}</div>
          <div class="mt-1 text-forest">Proposta: ${escapeHtml(c.proposed_translation)}</div>
          <div class="text-xs text-ink/30 mt-1">da ${escapeHtml(c.author || "anonimo")}</div>
        </div>`;
      })
      .join("");
  } catch (err) {
    el.pendingList.innerHTML = `<p class="text-brick">Errore nel caricamento.</p>`;
  }
}

// ---------------------------------------------------------------------------
// Modale: correggi frase
// ---------------------------------------------------------------------------
el.correctBtn.addEventListener("click", () => {
  if (!state.lastResult) return;
  el.correctForm.elements["original_text"].value = state.lastSourceText;
  el.correctForm.elements["machine_translation"].value = state.lastResult.translated_text;
  el.correctForm.elements["proposed_translation"].value = "";
  el.correctFeedback.classList.add("hidden");
  el.correctModalOverlay.classList.remove("hidden");
});
el.cancelCorrect.addEventListener("click", () => el.correctModalOverlay.classList.add("hidden"));
el.correctModalOverlay.addEventListener("click", (e) => {
  if (e.target === el.correctModalOverlay) el.correctModalOverlay.classList.add("hidden");
});

el.correctForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(el.correctForm);
  const payload = {
    original_text: formData.get("original_text"),
    machine_translation: formData.get("machine_translation"),
    proposed_translation: formData.get("proposed_translation").trim(),
    direction: state.direction,
    author: formData.get("author")?.trim() || "anonimo",
  };
  try {
    await apiFetch("/api/contributions/correction", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    el.correctFeedback.classList.remove("hidden");
    el.correctFeedback.className = "mt-3 text-sm rounded-lg p-3 bg-forest/10 text-forest";
    el.correctFeedback.textContent = "Grazie per il tuo contributo! La correzione è in revisione. 🌱";
    setTimeout(() => el.correctModalOverlay.classList.add("hidden"), 1600);
  } catch (err) {
    el.correctFeedback.classList.remove("hidden");
    el.correctFeedback.className = "mt-3 text-sm rounded-lg p-3 bg-brick/10 text-brick";
    el.correctFeedback.textContent = "Errore nell'invio. Riprova più tardi.";
  }
});

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------
updateLangLabels();
updateCharCount();
