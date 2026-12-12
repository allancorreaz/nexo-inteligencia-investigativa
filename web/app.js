const API_BASE = document.querySelector('meta[name="nexo-api-base"]')?.content || "http://127.0.0.1:8001/api";
const TOKEN_KEY = "nexo_api_token";
const apiStatus = document.querySelector("#api-status");
const dataMode = document.querySelector("#data-mode");
const userButton = document.querySelector("#user-button");
const loginDialog = document.querySelector("#login-dialog");
const loginForm = document.querySelector("#login-form");
const loginError = document.querySelector("#login-error");
const loginSubmit = document.querySelector("#login-submit");
const alertDialog = document.querySelector("#alert-detail-dialog");
let token = null;
let currentAlerts = [];
let activeFilter = "todos";

const number = (value) => new Intl.NumberFormat("pt-BR").format(Number(value || 0));
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const dateLabel = (value) => {
  if (!value) return "Data não informada";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Data não informada" : new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(date);
};
const statusLabel = {
  new: "Novo",
  under_review: "Em revisão",
  follow_up: "Acompanhamento",
  dismissed: "Descartado",
};
const severityLabel = { high: "Alta", medium: "Média", low: "Baixa", info: "Informativa" };

function getStoredToken() {
  try { return sessionStorage.getItem(TOKEN_KEY); } catch { return null; }
}
function storeToken(value) {
  token = value;
  try {
    if (value) sessionStorage.setItem(TOKEN_KEY, value);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch { /* A sessão atual continua funcionando em memória. */ }
}
async function api(path, options = {}) {
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  if (options.body && typeof options.body !== "string") {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  if (token) headers.Authorization = `Token ${token}`;
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = payload.detail || payload.non_field_errors?.[0] || `Falha HTTP ${response.status}`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return payload;
}

async function checkApiHealth() {
  if (!apiStatus) return false;
  try {
    const response = await fetch(`${API_BASE}/health/`, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const health = await response.json();
    const connected = health.application === "NEXO" && health.status === "ok" && health.database === "ok";
    apiStatus.textContent = connected ? "API e banco conectados" : "API com degradação";
    apiStatus.dataset.state = connected ? "online" : "warning";
    apiStatus.title = "API: " + health.status + " · Banco: " + health.database;
    return connected;
  } catch {
    apiStatus.textContent = "API indisponível";
    apiStatus.dataset.state = "offline";
    apiStatus.title = "Não foi possível consultar " + API_BASE;
    return false;
  }
}

function setSignedOut(message = "Entre para carregar os dados reais.") {
  currentAlerts = [];
  document.querySelector("#metric-sources").textContent = "—";
  document.querySelector("#metric-sources-detail").textContent = "Aguardando autenticação";
  document.querySelector("#metric-evidence").textContent = "—";
  document.querySelector("#metric-entities").textContent = "—";
  document.querySelector("#metric-alerts").textContent = "—";
  document.querySelector("#nav-alert-count").textContent = "0";
  document.querySelector("#source-active-count").innerHTML = "—<span>/—</span>";
  document.querySelector("#source-progress").style.width = "0%";
  document.querySelector("#alert-list").innerHTML = `<div class="empty-state">${escapeHtml(message)}</div>`;
  document.querySelector("#source-list").innerHTML = `<div class="empty-state">${escapeHtml(message)}</div>`;
  document.querySelector("#evidence-list").innerHTML = `<div class="empty-state">${escapeHtml(message)}</div>`;
  document.querySelector("#relationship-list").innerHTML = `<div class="empty-state">${escapeHtml(message)}</div>`;
  document.querySelector("#filter-all").textContent = "0";
  ["high", "medium", "low"].forEach((key) => { document.querySelector(`#filter-${key}`).textContent = "0"; });
  document.querySelector("#empty-state").hidden = true;
  dataMode.innerHTML = "<i></i> SEM SESSÃO";
  userButton.textContent = "Entrar";
  userButton.title = "Entrar";
  userButton.dataset.authenticated = "false";
}

function renderAlerts(alerts) {
  currentAlerts = Array.isArray(alerts) ? alerts : [];
  const counts = { high: 0, medium: 0, low: 0 };
  currentAlerts.forEach((alert) => { if (counts[alert.severity] !== undefined) counts[alert.severity] += 1; });
  document.querySelector("#filter-all").textContent = number(currentAlerts.length);
  Object.keys(counts).forEach((key) => { document.querySelector(`#filter-${key}`).textContent = number(counts[key]); });
  const visible = currentAlerts.filter((alert) => activeFilter === "todos" || alert.severity === activeFilter);
  document.querySelector("#alert-list").innerHTML = visible.map((alert) => {
    const severity = ["high", "medium", "low"].includes(alert.severity) ? alert.severity : "low";
    return `<article class="alert-row" data-priority="${severity}">
      <div class="severity ${severity}"></div>
      <div class="alert-main"><strong>${escapeHtml(alert.title)}</strong>
        <p>${escapeHtml(alert.summary)}</p>
        <small>${escapeHtml(alert.rule_key || "Regra não informada")} · ${dateLabel(alert.created_at)}</small>
      </div>
      <span class="priority ${severity}-text">${severityLabel[alert.severity] || "Informativa"}</span>
      <button class="open-alert" data-alert-id="${escapeHtml(alert.id)}" aria-label="Ver detalhes do alerta">↗</button>
    </article>`;
  }).join("");
  document.querySelector("#empty-state").hidden = visible.length > 0;
  document.querySelector("#empty-state").textContent = currentAlerts.length ? "Nenhum alerta nesta prioridade." : "Nenhum alerta registrado.";
}

function renderSources(payload, counts = {}) {
  const sources = payload.results || [];
  const active = Number(counts.active_sources ?? sources.filter((source) => source.status === "active").length);
  const total = Number(counts.sources ?? payload.count ?? sources.length);
  document.querySelector("#metric-sources").textContent = number(total);
  document.querySelector("#metric-sources-detail").textContent = `${number(active)} ativas · cadastro no NEXO`;
  document.querySelector("#source-active-count").innerHTML = `${number(active)}<span>/${number(total)}</span>`;
  document.querySelector("#source-progress").style.width = total ? `${Math.min(100, active / total * 100)}%` : "0%";
  document.querySelector("#source-list").innerHTML = sources.length ? sources.slice(0, 6).map((source) => {
    const state = source.status === "active" ? "online" : "pending";
    const label = { active: "Ativa", preparation: "Preparação", paused: "Pausada", disabled: "Desativada" }[source.status] || source.status;
    const initials = escapeHtml((source.publisher || source.name || "N").split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase());
    return `<div class="source-row"><span class="source-logo gray-logo">${initials}</span><div><strong>${escapeHtml(source.name)}</strong><small>${escapeHtml(source.publisher || "Publicador não informado")}</small></div><span class="source-state ${state}">● ${label}</span></div>`;
  }).join("") : '<div class="empty-state">Nenhuma fonte cadastrada.</div>';
}

function renderEvidence(payload) {
  const items = payload.results || [];
  document.querySelector("#metric-evidence").textContent = number(payload.count ?? items.length);
  document.querySelector("#evidence-list").innerHTML = items.length ? items.slice(0, 5).map((item) => {
    const name = item.external_id || `Evidência ${String(item.id).slice(0, 8)}`;
    return `<div class="evidence-row"><span class="file-icon json">SHA</span><div><strong>${escapeHtml(name)}</strong><small>${escapeHtml(item.source_name || "Fonte não informada")} · ${dateLabel(item.collected_at)}</small></div><span class="hash-ok" title="${escapeHtml(item.sha256)}">SHA-256</span></div>`;
  }).join("") : '<div class="empty-state">Nenhuma evidência armazenada.</div>';
}

function renderRelationships(payload) {
  const items = payload.results || [];
  document.querySelector("#metric-entities").textContent = number(window.nexoEntityCount || 0);
  document.querySelector("#relationship-list").innerHTML = items.length ? items.slice(0, 6).map((item) =>
    `<div class="relationship-row"><strong>${escapeHtml(item.source_entity_name)}</strong><span>${escapeHtml(item.relationship_type)}</span><strong>${escapeHtml(item.target_entity_name)}</strong><small>${escapeHtml(item.description || "Relação registrada na fonte.")}</small></div>`
  ).join("") : '<div class="empty-state">Nenhum relacionamento documentado.</div>';
}

async function loadDashboard() {
  const [dashboard, sources, evidence, entities, relationships] = await Promise.all([
    api("/dashboard/"),
    api("/sources/?page_size=6"),
    api("/evidence/?page_size=5"),
    api("/entities/?page_size=1"),
    api("/relationships/?page_size=6"),
  ]);
  const counts = dashboard.counts || {};
  document.querySelector("#metric-alerts").textContent = number(counts.alerts_pending_review);
  document.querySelector("#nav-alert-count").textContent = number(counts.alerts_pending_review);
  window.nexoEntityCount = Number(entities.count || 0);
  renderSources(sources, counts);
  renderEvidence(evidence);
  renderRelationships(relationships);
  renderAlerts(dashboard.recent_alerts || []);
  dataMode.innerHTML = "<i></i> DADOS DO NEXO";
  dataMode.title = "Indicadores e registros carregados do banco NEXO";
}

async function showAuthenticatedUser() {
  const user = await api("/auth/me/");
  userButton.textContent = user.username.slice(0, 2).toUpperCase();
  userButton.title = `${user.username}${user.is_staff ? " · Administrador" : ""} · Clique para sair`;
  userButton.dataset.authenticated = "true";
  return user;
}

async function signOut() {
  try { await api("/auth/logout/", { method: "POST", body: {} }); } catch { /* Token pode já ter expirado. */ }
  storeToken(null);
  setSignedOut();
  await checkApiHealth();
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginError.hidden = true;
  loginSubmit.disabled = true;
  loginSubmit.textContent = "Autenticando…";
  const form = new FormData(loginForm);
  try {
    const result = await api("/auth/token/", {
      method: "POST",
      body: { username: form.get("username"), password: form.get("password") },
    });
    storeToken(result.token);
    await showAuthenticatedUser();
    await loadDashboard();
    loginDialog.close();
    loginForm.reset();
  } catch (error) {
    storeToken(null);
    loginError.textContent = error.status === 400 || error.status === 401
      ? "Usuário ou senha inválidos."
      : error.message;
    loginError.hidden = false;
  } finally {
    loginSubmit.disabled = false;
    loginSubmit.textContent = "Entrar";
  }
});

userButton.addEventListener("click", async () => {
  if (userButton.dataset.authenticated === "true") {
    await signOut();
  } else {
    loginDialog.showModal();
  }
});
document.querySelector("#close-login").addEventListener("click", () => loginDialog.close());
document.querySelector("#close-alert").addEventListener("click", () => alertDialog.close());

document.querySelectorAll(".filter").forEach((filter) => {
  filter.addEventListener("click", () => {
    document.querySelectorAll(".filter").forEach((item) => item.classList.remove("active"));
    filter.classList.add("active");
    activeFilter = filter.dataset.filter;
    renderAlerts(currentAlerts);
  });
});

document.querySelector("#dismiss-notice").addEventListener("click", () => {
  document.querySelector(".notice").remove();
});

document.querySelector("#refresh-sources").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.textContent = "…";
  try {
    await checkApiHealth();
    if (token) await loadDashboard();
  } catch (error) {
    button.title = error.message;
  } finally {
    button.textContent = "↻";
  }
});

document.querySelector("#show-all").addEventListener("click", () => {
  document.querySelector('[data-filter="todos"]').click();
  document.querySelector("#alert-list").scrollIntoView({ behavior: "smooth", block: "center" });
});

document.querySelector("#alert-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-alert-id]");
  if (!button) return;
  const alert = currentAlerts.find((item) => item.id === button.dataset.alertId);
  if (!alert) return;
  document.querySelector("#alert-detail-title").textContent = alert.title;
  document.querySelector("#alert-detail-content").innerHTML = `
    <p><strong>Status:</strong> ${escapeHtml(statusLabel[alert.status] || alert.status)}</p>
    <p><strong>Severidade:</strong> ${escapeHtml(severityLabel[alert.severity] || alert.severity)}</p>
    <p><strong>Resumo:</strong> ${escapeHtml(alert.summary)}</p>
    <p><strong>Fundamentação:</strong> ${escapeHtml(alert.rationale)}</p>
    <p><strong>Limitações:</strong> ${escapeHtml(alert.limitations)}</p>
    <p><strong>Regra:</strong> ${escapeHtml(alert.rule_key || "Não informada")}</p>
    <p><strong>Evidências vinculadas:</strong> ${number((alert.evidence || []).length)}</p>
    <p class="panel-footnote">Alerta é uma hipótese analítica para revisão humana; não constitui conclusão de irregularidade.</p>`;
  alertDialog.showModal();
});

document.querySelector("#evidence-info").addEventListener("click", () => {
  window.alert("O NEXO armazena a origem, a data de coleta e um hash SHA-256 da representação canônica dos campos públicos selecionados. Esse hash não comprova, isoladamente, autoria ou veracidade.");
});

async function initialize() {
  await checkApiHealth();
  token = getStoredToken();
  if (!token) {
    setSignedOut();
    return;
  }
  try {
    await showAuthenticatedUser();
    await loadDashboard();
  } catch (error) {
    storeToken(null);
    setSignedOut(error.status === 401 ? "Sessão expirada. Entre novamente." : error.message);
  }
}
initialize();
