const MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const TYPES = {
  Todas: "",
  Candidaturas: "avanco_candidatura",
  Questionários: "questionario",
  Oportunidades: "vaga_nova",
};
const TAG_LABELS = {
  avanco_candidatura: "Candidatura",
  questionario: "Questionário",
  vaga_nova: "Oportunidade",
};

const state = {
  days: 1,
  kind: "Todas",
  includeRead: false,
  query: "",
  theme: "Branco",
  rows: [],
  scanned: 0,
  busy: false,
  searched: false,
  scope: "Aguardando",
  status: "Preparando a busca dos e-mails não lidos.",
  error: "",
  selectedKey: null,
  seq: -1,
};

let pollTimer = null;
let animateFeed = true;

const el = {
  html: document.documentElement,
  themeToggle: document.getElementById("themeToggle"),
  segIndicator: document.querySelector(".seg-indicator"),
  segButtons: [...document.querySelectorAll(".seg-btn")],
  catButtons: [...document.querySelectorAll(".cat-item")],
  includeReadToggle: document.getElementById("includeReadToggle"),
  scanBtn: document.getElementById("scanBtn"),
  scanBtnText: document.getElementById("scanBtnText"),
  scanBtnIcon: document.getElementById("scanBtnIcon"),
  demoBtn: document.getElementById("demoBtn"),
  statusCard: document.getElementById("statusCard"),
  statusTitle: document.getElementById("statusTitle"),
  statusDetail: document.getElementById("statusDetail"),
  searchInput: document.getElementById("searchInput"),
  clearSearch: document.getElementById("clearSearch"),
  statScanned: document.getElementById("statScanned"),
  statVisible: document.getElementById("statVisible"),
  scopeBadge: document.getElementById("scopeBadge"),
  cardsList: document.getElementById("cardsList"),
  readerPanel: document.getElementById("readerPanel"),
  readerBackdrop: document.getElementById("readerBackdrop"),
  readerEmpty: document.getElementById("readerEmpty"),
  readerContent: document.getElementById("readerContent"),
  closeReader: document.getElementById("closeReader"),
  readerBadges: document.getElementById("readerBadges"),
  readerSubject: document.getElementById("readerSubject"),
  readerDate: document.getElementById("readerDate"),
  readerAvatar: document.getElementById("readerAvatar"),
  readerSenderName: document.getElementById("readerSenderName"),
  readerSenderEmail: document.getElementById("readerSenderEmail"),
  readerBody: document.getElementById("readerBody"),
  linksSection: document.getElementById("linksSection"),
  readerLinks: document.getElementById("readerLinks"),
  openGmailBtn: document.getElementById("openGmailBtn"),
};

function rowKey(row, index) {
  return row.message_id || row.thread_id || `${row.data}|${row.assunto}|${index}`;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML.replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function parseSender(raw) {
  const text = String(raw || "").replace(/\s+/g, " ").trim();
  const match = text.match(/^(.*?)\s*<([^<>]+)>$/);
  const name = (match ? match[1].replace(/^["']|["']$/g, "").trim() : "") || (match ? match[2] : text) || "Remetente desconhecido";
  const email = match ? match[2].trim() : (text.includes("@") ? text : "");
  const parts = name.split(/\s+/).filter(Boolean);
  const initials = parts.length >= 2
    ? (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
    : name.slice(0, 2).toUpperCase();
  return { name, email, initials };
}

function formatDate(value, full = false) {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return String(value).slice(0, 10);

  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const target = new Date(parsed.getFullYear(), parsed.getMonth(), parsed.getDate());
  const diffDays = Math.round((today - target) / 86400000);
  const hh = String(parsed.getHours()).padStart(2, "0");
  const mm = String(parsed.getMinutes()).padStart(2, "0");
  const hasTime = String(value).includes("T") || String(value).includes(":");

  if (full) {
    const base = `${parsed.getDate()} de ${MONTHS[parsed.getMonth()]} de ${parsed.getFullYear()}`;
    return hasTime ? `${base} às ${hh}:${mm}` : base;
  }
  if (diffDays === 0) return hasTime ? `Hoje, ${hh}:${mm}` : "Hoje";
  if (diffDays === 1) return "Ontem";
  const short = `${parsed.getDate()} ${MONTHS[parsed.getMonth()]}`;
  return parsed.getFullYear() === now.getFullYear() ? short : `${short} ${parsed.getFullYear()}`;
}

function gmailUrl(row) {
  if (!row) return "";
  if (row.thread_id && /^\d+$/.test(String(row.thread_id))) {
    const hex = BigInt(row.thread_id).toString(16);
    return `https://mail.google.com/mail/u/${encodeURIComponent(row.account || "0")}/#all/${hex}`;
  }
  if (row.message_id) {
    const cleanId = String(row.message_id).replace(/^<|>$/g, "");
    return `https://mail.google.com/mail/u/${encodeURIComponent(row.account || "0")}/#search/${encodeURIComponent("rfc822msgid:" + cleanId)}`;
  }
  return "";
}

function applyTheme(name, persist = false) {
  const valid = name === "Preto" ? "Preto" : "Branco";
  state.theme = valid;
  el.html.setAttribute("data-theme", valid);
  el.themeToggle.setAttribute("aria-checked", valid === "Preto" ? "true" : "false");
  if (persist && window.pywebview?.api) {
    window.pywebview.api.set_theme(valid);
  }
}

function setPeriod(days) {
  state.days = Number(days);
  el.segButtons.forEach((btn, idx) => {
    const active = Number(btn.dataset.days) === state.days;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-checked", active ? "true" : "false");
    if (active) {
      el.segIndicator.style.transform = `translateX(${idx * 100}%)`;
    }
  });
}

function setCategory(kind) {
  state.kind = kind;
  el.catButtons.forEach((btn) => {
    const active = btn.dataset.kind === kind;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-checked", active ? "true" : "false");
  });
  animateFeed = false;
  renderFeed();
}

function setIncludeRead(val) {
  state.includeRead = Boolean(val);
  el.includeReadToggle.setAttribute("aria-checked", state.includeRead ? "true" : "false");
}

function updateStatusUI() {
  let cardState = "idle";
  let title = "Pronto";
  if (state.busy) {
    cardState = "busy";
    title = "Buscando na caixa...";
  } else if (state.error) {
    cardState = "error";
    title = "Falha na consulta";
  } else if (state.searched) {
    cardState = "done";
    title = "Concluído";
  }
  el.statusCard.dataset.state = cardState;
  el.statusTitle.textContent = title;
  el.statusDetail.textContent = state.error ? `Falha na busca: ${state.error}` : state.status;
  el.scopeBadge.textContent = state.scope || "Aguardando";

  el.scanBtn.disabled = state.busy;
  el.demoBtn.disabled = state.busy;
  el.scanBtnText.textContent = state.busy ? "Buscando..." : "Buscar e-mails";
  el.scanBtnIcon.classList.toggle("spin", state.busy);
  if (state.busy) {
    el.scanBtnIcon.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-6.22-8.56"></path></svg>`;
  } else {
    el.scanBtnIcon.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="4.5" width="19" height="15" rx="2.5"></rect><path d="M3.5 7l8.5 5.5L20.5 7"></path></svg>`;
  }
}

function matchesSearch(row, q) {
  if (!q) return true;
  const hay = `${row.assunto || ""} ${row.remetente || ""} ${row.informacao || ""}`.toLowerCase();
  return hay.includes(q);
}

function renderBadgesHtml(row, includeAreas = false) {
  const kinds = String(row.tipo || "").split(",").map((k) => k.trim()).filter(Boolean);
  let html = kinds.map((k) => {
    const label = TAG_LABELS[k] || k;
    return `<span class="badge ${escapeHtml(k)}">${escapeHtml(label)}</span>`;
  }).join("");
  if (includeAreas && Array.isArray(row.areas) && row.areas.length) {
    html += row.areas.map((a) => `<span class="badge area">${escapeHtml(a)}</span>`).join("");
  }
  return html;
}

function getVisibleRows() {
  const q = state.query.trim().toLowerCase();
  const typeFilter = TYPES[state.kind] || "";
  return state.rows.filter((r) => {
    const matchKind = !typeFilter || String(r.tipo || "").includes(typeFilter);
    return matchKind && matchesSearch(r, q);
  });
}

function updateCounts() {
  const q = state.query.trim().toLowerCase();
  const baseRows = state.rows.filter((r) => matchesSearch(r, q));
  for (const [kindName, filterVal] of Object.entries(TYPES)) {
    const count = filterVal
      ? baseRows.filter((r) => String(r.tipo || "").includes(filterVal)).length
      : baseRows.length;
    const node = document.getElementById(`count-${kindName}`);
    if (node) node.textContent = String(count);
  }
  el.statScanned.textContent = String(state.scanned);
  el.statVisible.textContent = String(getVisibleRows().length);
}

function renderFeed() {
  updateCounts();
  const visible = getVisibleRows();

  if (!visible.length) {
    const msg = state.rows.length
      ? { title: "Nenhum resultado neste filtro", text: "Tente limpar o termo de busca ou selecionar outra categoria no painel lateral." }
      : state.searched
        ? { title: "Nenhum e-mail relevante encontrado", text: "Nenhum retorno de candidatura, questionário ou vaga nova correspondeu aos critérios desta busca." }
        : { title: "Pronto para começar", text: "Use o botão Buscar e-mails ou Testar com exemplos no painel lateral para visualizar os cartões aqui." };

    el.cardsList.innerHTML = `
      <div class="feed-empty">
        <div class="feed-empty-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="11" cy="11" r="7"></circle>
            <path d="M20 20l-3.8-3.8"></path>
          </svg>
        </div>
        <h3>${escapeHtml(msg.title)}</h3>
        <p>${escapeHtml(msg.text)}</p>
      </div>
    `;
    renderReader(null);
    return;
  }

  let selectedRow = visible.find((r, i) => rowKey(r, i) === state.selectedKey);
  if (!selectedRow) {
    selectedRow = visible[0];
    state.selectedKey = rowKey(selectedRow, 0);
  }

  el.cardsList.innerHTML = visible.map((row, idx) => {
    const key = rowKey(row, idx);
    const sender = parseSender(row.remetente);
    const subject = (row.assunto || "").replace(/\s+/g, " ").trim() || "(Sem assunto)";
    const snippet = (row.informacao || "").replace(/\s+/g, " ").trim();
    const isSelected = key === state.selectedKey;
    const delay = animateFeed ? `style="animation-delay: ${Math.min(idx, 10) * 32}ms"` : `style="animation: none"`;

    return `
      <button class="msg-card ${isSelected ? "selected" : ""}" type="button" data-key="${escapeHtml(key)}" ${delay}>
        <div class="card-top">
          <div class="card-subject">${escapeHtml(subject)}</div>
          <span class="card-date">${escapeHtml(formatDate(row.data))}</span>
        </div>
        <div class="card-sender">
          <span class="card-sender-dot"></span>
          <span>${escapeHtml(sender.name)}</span>
        </div>
        ${snippet ? `<div class="card-snippet">${escapeHtml(snippet)}</div>` : ""}
        <div class="card-tags">${renderBadgesHtml(row, true)}</div>
      </button>
    `;
  }).join("");

  el.cardsList.querySelectorAll(".msg-card").forEach((card, idx) => {
    card.addEventListener("click", () => {
      state.selectedKey = card.dataset.key;
      el.cardsList.querySelectorAll(".msg-card").forEach((c) => c.classList.toggle("selected", c === card));
      renderReader(visible[idx], true);
    });
  });

  renderReader(selectedRow, false);
}

function renderReader(row, openDrawer = false) {
  if (!row) {
    el.readerEmpty.classList.remove("hidden");
    el.readerContent.classList.add("hidden");
    closeMobileReader();
    return;
  }

  el.readerEmpty.classList.add("hidden");
  el.readerContent.classList.remove("hidden");
  // Reativa a animação suave ao trocar de cartão
  el.readerContent.style.animation = "none";
  void el.readerContent.offsetWidth;
  el.readerContent.style.animation = "";

  const sender = parseSender(row.remetente);
  el.readerBadges.innerHTML = renderBadgesHtml(row, true);
  el.readerSubject.textContent = (row.assunto || "").trim() || "(Sem assunto)";
  el.readerDate.textContent = formatDate(row.data, true);
  el.readerAvatar.textContent = sender.initials;
  el.readerSenderName.textContent = sender.name;
  el.readerSenderEmail.textContent = sender.email || "Endereço não informado";
  el.readerBody.textContent = (row.informacao || "").trim() || "Nenhum resumo textual extraído deste e-mail.";

  const links = Array.isArray(row.links) ? row.links.filter(Boolean) : [];
  if (links.length) {
    el.linksSection.classList.remove("hidden");
    el.readerLinks.innerHTML = links.map((url) => `
      <button class="link-item" type="button" data-url="${escapeHtml(url)}" title="${escapeHtml(url)}">
        <span class="link-text">${escapeHtml(url)}</span>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M15 3h6v6M10 14L21 3"></path>
        </svg>
      </button>
    `).join("");
    el.readerLinks.querySelectorAll(".link-item").forEach((btn) => {
      btn.addEventListener("click", () => openExternal(btn.dataset.url));
    });
  } else {
    el.linksSection.classList.add("hidden");
    el.readerLinks.innerHTML = "";
  }

  const mailUrl = gmailUrl(row);
  el.openGmailBtn.disabled = !mailUrl;
  el.openGmailBtn.onclick = mailUrl ? () => openExternal(mailUrl) : null;

  if (openDrawer && window.innerWidth <= 1120) {
    el.readerPanel.classList.add("open");
    el.readerBackdrop.classList.remove("hidden");
  }
}

function closeMobileReader() {
  el.readerPanel.classList.remove("open");
  el.readerBackdrop.classList.add("hidden");
}

function openExternal(url) {
  if (!url) return;
  if (window.pywebview?.api) {
    window.pywebview.api.open_url(url);
  } else {
    window.open(url, "_blank", "noopener,noreferrer");
  }
}

function applyBackendSnapshot(snap) {
  if (!snap) return;
  const changedSeq = snap.seq !== state.seq;
  state.seq = snap.seq;
  state.busy = Boolean(snap.busy);
  state.searched = Boolean(snap.searched);
  state.status = snap.status || "";
  state.scope = snap.scope || "Aguardando";
  state.scanned = Number(snap.scanned || 0);
  state.error = snap.error || "";
  if (Array.isArray(snap.rows)) {
    state.rows = snap.rows;
  }

  updateStatusUI();
  if (changedSeq) {
    animateFeed = !state.busy;
    renderFeed();
  }
  if (!state.busy && pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function ensurePolling() {
  if (pollTimer) return;
  pollTimer = setInterval(async () => {
    if (!window.pywebview?.api) return;
    try {
      const snap = await window.pywebview.api.get_state();
      applyBackendSnapshot(snap);
    } catch {
      // ignora falha transitória de polling
    }
  }, 120);
}

async function startScan() {
  if (state.busy || !window.pywebview?.api) return;
  animateFeed = true;
  const snap = await window.pywebview.api.start_scan(state.days, state.includeRead, false);
  applyBackendSnapshot(snap);
  ensurePolling();
}

async function runDemo() {
  if (state.busy || !window.pywebview?.api) return;
  animateFeed = true;
  const snap = await window.pywebview.api.run_demo(state.days, state.includeRead);
  applyBackendSnapshot(snap);
}

const entry = document.getElementById("entryPage");
const shell = document.querySelector(".app-shell");
shell.addEventListener("cancel", event => event.preventDefault());

function presentEntry() {
  if (shell.open) shell.close();
  shell.hidden = true;
  entry.hidden = false;
  document.getElementById("accountPass").value = "";
  document.getElementById("accountFeedback").textContent = "";
  const resume = document.getElementById("resumeAccount");
  (resume.hidden ? document.getElementById("accountEmail") : resume).focus();
}
function presentDashboard() {
  entry.hidden = true;
  shell.hidden = false;
  if (!shell.open) shell.showModal();
  el.scanBtn.focus();
}
async function resumeAccount() {
  const snap = await window.pywebview.api.start_scan(1, false, true);
  applyBackendSnapshot(snap);
  presentDashboard();
  if (snap.busy) ensurePolling();
}

const dialog = document.getElementById("accountDialog");
const form = document.getElementById("accountForm");
const fields = document.getElementById("dialogFields");
const edit = document.getElementById("editAccount");
let activeAddress = "";
let saving = false;

function editCredentials(expanded) {
  fields.hidden = !expanded;
  edit.setAttribute("aria-expanded", String(expanded));
  edit.textContent = expanded ? "Cancelar alteração" : activeAddress ? "Trocar conta" : "Conectar Gmail";
  document.getElementById("accountPass").value = "";
  document.getElementById("accountEmail").value = activeAddress;
  document.getElementById("dialogFeedback").textContent = "";
  if (expanded) document.getElementById("accountEmail").focus();
}

function manageAccount() {
  fields.append(form);
  editCredentials(false);
  dialog.showModal();
}

function finishManagement() {
  document.getElementById("accountPass").value = "";
  document.getElementById("loginFields").append(form);
  dialog.close();
  if (!shell.hidden) document.getElementById("manageAccount").focus();
}

function showAccount(email) {
  activeAddress = email || "";
  document.getElementById("connectionLabel").textContent = email ? "Gmail conectado" : "Conta do Gmail";
  document.getElementById("dialogAddress").textContent = email || "Nenhuma conta conectada";
  document.getElementById("accountGlyph").textContent = email ? email[0].toUpperCase() : "@";
  const resume = document.getElementById("resumeAccount");
  resume.hidden = !email;
  resume.textContent = email ? "Continuar como " + email : "";
  document.getElementById("accountState").textContent = email || "Nenhuma conta conectada";
  document.getElementById("accountEmail").value = email || "";
  document.getElementById("accountDisconnect").hidden = !email;
}

async function configureAccount(disconnect) {
  if (saving) return;
  saving = true;
  const managing = dialog.open;
  const feedback = document.getElementById(managing ? "dialogFeedback" : "accountFeedback");
  const secret = document.getElementById("accountPass");
  const password = secret.value;
  secret.value = "";
  const controls = Array.from((managing ? dialog : entry).querySelectorAll("button,input"));
  controls.forEach(control => control.disabled = true);
  feedback.textContent = disconnect ? "Desconectando…" : "Verificando acesso ao Gmail…";
  try {
    const result = await window.pywebview.api.configure_account(document.getElementById("accountEmail").value, password, disconnect);
    if (result.error) { feedback.textContent = result.error; return; }
    showAccount(result.email);
    applyBackendSnapshot(result.snapshot);
    feedback.textContent = disconnect ? "Conta desconectada." : "Gmail conectado.";
    if (managing) finishManagement();
    if (!disconnect) await resumeAccount();
    else presentEntry();
  } catch {
    feedback.textContent = "Não foi possível concluir. Tente novamente.";
  } finally {
    saving = false;
    controls.forEach(control => control.disabled = false);
  }
}

function bindEvents() {
  document.getElementById("manageAccount").onclick = manageAccount;
  document.getElementById("closeAccount").onclick = finishManagement;
  edit.onclick = () => editCredentials(fields.hidden);
  dialog.oncancel = event => { event.preventDefault(); if (!saving) finishManagement(); };
  dialog.onclick = event => {
    if (saving || event.target !== dialog) return;
    const r = dialog.getBoundingClientRect();
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) finishManagement();
  };
  document.getElementById("resumeAccount").onclick = resumeAccount;
  document.getElementById("entryDemo").onclick = async () => { await runDemo(); presentDashboard(); };
  document.getElementById("appPasswordHelp").onclick = () => openExternal("https://myaccount.google.com/apppasswords");
  document.getElementById("accountForm").onsubmit = event => { event.preventDefault(); configureAccount(false); };
  document.getElementById("accountDisconnect").onclick = () => configureAccount(true);
  el.themeToggle.addEventListener("click", () => {
    applyTheme(state.theme === "Branco" ? "Preto" : "Branco", true);
  });

  el.segButtons.forEach((btn) => {
    btn.addEventListener("click", () => setPeriod(btn.dataset.days));
  });

  el.catButtons.forEach((btn) => {
    btn.addEventListener("click", () => setCategory(btn.dataset.kind));
  });

  el.includeReadToggle.addEventListener("click", () => {
    setIncludeRead(!state.includeRead);
  });

  el.scanBtn.addEventListener("click", startScan);
  el.demoBtn.addEventListener("click", runDemo);

  el.searchInput.addEventListener("input", () => {
    state.query = el.searchInput.value;
    el.clearSearch.classList.toggle("hidden", !state.query);
    animateFeed = false;
    renderFeed();
  });

  el.clearSearch.addEventListener("click", () => {
    el.searchInput.value = "";
    state.query = "";
    el.clearSearch.classList.add("hidden");
    el.searchInput.focus();
    animateFeed = false;
    renderFeed();
  });

  el.closeReader.addEventListener("click", closeMobileReader);
  el.readerBackdrop.addEventListener("click", closeMobileReader);

  document.addEventListener("keydown", (e) => {
    if (dialog.open || !entry.hidden || e.target.closest(".account-section")) return;
    if (e.key === "/" && document.activeElement !== el.searchInput) {
      e.preventDefault();
      el.searchInput.focus();
    } else if (e.key === "Escape") {
      if (el.readerPanel.classList.contains("open")) {
        closeMobileReader();
      } else if (document.activeElement === el.searchInput && state.query) {
        el.clearSearch.click();
      }
    } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && document.activeElement !== el.searchInput) {
      const visible = getVisibleRows();
      if (!visible.length) return;
      e.preventDefault();
      const currentIdx = Math.max(0, visible.findIndex((r, i) => rowKey(r, i) === state.selectedKey));
      const nextIdx = e.key === "ArrowDown"
        ? Math.min(visible.length - 1, currentIdx + 1)
        : Math.max(0, currentIdx - 1);
      state.selectedKey = rowKey(visible[nextIdx], nextIdx);
      animateFeed = false;
      renderFeed();
      const selectedCard = el.cardsList.querySelector(".msg-card.selected");
      selectedCard?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  });
}

let booted = false;

async function bootstrap() {
  if (booted) return;
  booted = true;
  bindEvents();
  setPeriod(1);
  if (!window.pywebview?.api) {
    renderFeed();
    return;
  }
  const boot = await window.pywebview.api.init();
  showAccount(await window.pywebview.api.account_email());
  applyTheme(boot.theme || "Branco", false);
  applyBackendSnapshot(boot.snapshot);
  if (boot.demo) { await runDemo(); presentDashboard(); }
  else presentEntry();
}

window.addEventListener("pywebviewready", bootstrap);
if (window.pywebview?.api) {
  bootstrap();
}
