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
let currentCases = [];
let currentCase = null;
let currentResolutionCandidates = [];
let currentResolutionCandidate = null;
let currentUser = null;
let activeFilter = "todos";
let explorerPage = 1;
let explorerHasNext = false;
let explorerHasPrevious = false;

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
function linkOficial(url) {
  try {
    const u = new URL(url);
    const ok = /\.(gov|leg|jus|mp)\.br$/i.test(u.hostname) && u.protocol === "https:" || /\.leg\.br$/i.test(u.hostname) && u.protocol === "http:";
    return ok ? u.href : "";
  } catch { return ""; }
}

function rastroHtml(dados) {
  const itens = (dados.registros || []).map((r) => {
    const href = linkOficial(r.link_principal);
    const rotulo = r.tipo_link === "pagina" ? "Abrir na fonte oficial ↗" : "Abrir dado técnico na fonte ↗";
    const link = href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${rotulo}</a>` : `<em>Sem endereço individual na fonte.</em>`;
    const tec = r.dado_url && r.dado_url !== r.link_principal && linkOficial(r.dado_url)
      ? ` · <a href="${escapeHtml(linkOficial(r.dado_url))}" target="_blank" rel="noopener noreferrer">dado técnico ↗</a>` : "";
    const campos = (r.campos || []).map((c) => `<li><span>${escapeHtml(c.campo)}</span> ${escapeHtml(c.valor)}</li>`).join("");
    const arquivo = r.arquivo ? `<p class="rastro-arquivo">Arquivo: ${escapeHtml(r.arquivo)}${r.linha_no_arquivo ? `, linha ${escapeHtml(r.linha_no_arquivo)}` : ""}</p>` : "";
    return `<li class="rastro-item"><strong>${escapeHtml(r.fonte)}</strong>
      <p class="rastro-links">${link}${tec}</p>
      <p class="rastro-aviso">${escapeHtml(r.aviso)}</p>
      <p class="rastro-selo ${r.conferido ? "ok" : "pendente"}">${escapeHtml(r.aviso_conferencia || "")}</p>${arquivo}
      <details><summary>O que está registrado ali</summary><ul class="rastro-campos">${campos || "<li>Sem campos públicos guardados.</li>"}</ul></details>
      <p class="rastro-hash">Coletado em ${escapeHtml(new Date(r.coletado_em).toLocaleString("pt-BR"))} · SHA-256 ${escapeHtml((r.sha256 || "").slice(0, 16))}…</p></li>`;
  }).join("");
  return `<h3>De onde vem este alerta</h3>
    <p class="panel-footnote">${escapeHtml(dados.aviso || "")} Mostrando ${number(dados.exibidas)} de ${number(dados.total_evidencias)} registros.</p>
    <ol class="rastro-lista">${itens || "<li>Nenhum registro vinculado.</li>"}</ol>`;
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
    if (health.application !== "NEXO" || health.status !== "ok") {
      throw new Error("Resposta de liveness inválida");
    }

    try {
      const readyResponse = await fetch(`${API_BASE}/health/ready/`, { headers: { Accept: "application/json" } });
      const readiness = await readyResponse.json().catch(() => ({}));
      const ready = readyResponse.ok && readiness.status === "ok" && readiness.database === "ok";
      apiStatus.textContent = ready ? "API e banco conectados" : "API online · banco indisponível";
      apiStatus.dataset.state = ready ? "online" : "warning";
      apiStatus.title = ready
        ? "API e PostgreSQL disponíveis"
        : `API: online · Banco: ${readiness.database || "indisponível"}`;
      return ready;
    } catch {
      apiStatus.textContent = "API online · banco não verificado";
      apiStatus.dataset.state = "warning";
      apiStatus.title = "A API respondeu, mas não foi possível verificar a prontidão do banco.";
      return false;
    }
  } catch {
    apiStatus.textContent = "API indisponível";
    apiStatus.dataset.state = "offline";
    apiStatus.title = "Não foi possível consultar " + API_BASE;
    return false;
  }
}

function setSignedOut(message = "Entre para carregar os dados reais.") {
  currentAlerts = [];
  currentCases = [];
  currentCase = null;
  currentResolutionCandidates = [];
  currentResolutionCandidate = null;
  currentUser = null;
  document.querySelector("#new-case").hidden = true;
  document.querySelector("#case-update-form").hidden = true;
  document.querySelector("#case-note-form").hidden = true;
  document.querySelector("#case-list").innerHTML = `<div class="empty-state">${escapeHtml(message)}</div>`;
  document.querySelector("#case-count").textContent = "0 casos";
  document.querySelector("#explorer-table").innerHTML = `<div class="empty-state">${escapeHtml(message)}</div>`;
  document.querySelector("#explorer-total").textContent = "0 registros";
  document.querySelector("#explorer-page").textContent = "Página 1";
  document.querySelector("#explorer-prev").disabled = true;
  document.querySelector("#explorer-next").disabled = true;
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
  document.querySelector("#alert-review-form").hidden = true;
  ["#chart-severity", "#chart-source", "#chart-city", "#chart-party", "#chart-cases-city", "#chart-cases-party", "#spending-election", "#spending-public", "#camara-list"].forEach((selector) => {
    const el = document.querySelector(selector);
    if (el) el.innerHTML = `<div class="empty-state">${escapeHtml(message)}</div>`;
  });
}

let alertLimit = window.matchMedia("(max-width: 560px)").matches ? 6 : 12;
let alertLimitFilter = null;
const ALERT_PAGE = window.matchMedia("(max-width: 560px)").matches ? 6 : 12;

function moreButton(id, remaining) {
  return `<button type="button" class="secondary-button" id="${id}" style="grid-column:1/-1;width:100%;margin-top:12px;height:44px">Ver mais (${number(remaining)} restantes)</button>`;
}

function renderAlerts(alerts) {
  currentAlerts = Array.isArray(alerts) ? alerts : [];
  const counts = { high: 0, medium: 0, low: 0 };
  currentAlerts.forEach((alert) => { if (counts[alert.severity] !== undefined) counts[alert.severity] += 1; });
  document.querySelector("#filter-all").textContent = number(currentAlerts.length);
  Object.keys(counts).forEach((key) => { document.querySelector(`#filter-${key}`).textContent = number(counts[key]); });
  const visible = currentAlerts.filter((alert) => activeFilter === "todos" || alert.severity === activeFilter);
  if (alertLimitFilter !== activeFilter) { alertLimit = ALERT_PAGE; alertLimitFilter = activeFilter; }
  const shown = visible.slice(0, alertLimit);
  document.querySelector("#alert-list").innerHTML = shown.map((alert) => {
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
  }).join("") + (visible.length > shown.length ? moreButton("alerts-more", visible.length - shown.length) : "");
  const alertsMore = document.querySelector("#alerts-more");
  if (alertsMore) alertsMore.addEventListener("click", () => { alertLimit += ALERT_PAGE; renderAlerts(currentAlerts); });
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

const explorerConfig = {
  entities: { endpoint: "entities", title: "Entidades" },
  "public-roles": { endpoint: "public-roles", title: "Cargos e vínculos públicos" },
  "entity-resolution-candidates": { endpoint: "entity-resolution-candidates", title: "Revisão de identidade" },
  relationships: { endpoint: "relationships", title: "Relacionamentos" },
  sources: { endpoint: "sources", title: "Fontes" },
  evidence: { endpoint: "evidence", title: "Evidências" },
  "ingestion-runs": { endpoint: "ingestion-runs", title: "Execuções de coleta" },
  alerts: { endpoint: "alerts", title: "Alertas" },
};

function renderExplorer(payload, view) {
  const rows = payload.results || [];
  currentResolutionCandidates = view === "entity-resolution-candidates" ? rows : currentResolutionCandidates;
  const columns = {
    entities: {
      headers: ["Nome", "Tipo", "Localidade", "Situação"],
      values: (item) => [
        escapeHtml(item.name),
        escapeHtml(({ person: "Pessoa", company: "Empresa", public_body: "Órgão público", contract: "Contrato", other: "Outro" })[item.entity_type] || item.entity_type),
        escapeHtml([item.municipality_name, item.state_abbreviation].filter(Boolean).join(" / ") || "Não informada"),
        item.is_active ? "Ativa" : "Inativa",
      ],
    },
    "public-roles": {
      headers: ["Pessoa", "Cargo / função", "Categoria", "Órgão", "Vigência", "Evidências"],
      values: (item) => [
        escapeHtml(item.person_name),
        escapeHtml(item.role_name),
        escapeHtml(({
          elected_mandate: "Mandato eletivo",
          political_appointment: "Cargo político",
          commissioned_position: "Cargo comissionado",
          career_position: "Cargo efetivo/de carreira",
          temporary_position: "Vínculo temporário",
          military_link: "Vínculo militar",
          public_function: "Função pública",
          outsourced_service: "Vínculo terceirizado publicado",
          candidacy: "Candidatura",
          elected_result: "Resultado: eleito",
          substitute_result: "Resultado: suplente",
          pep_classification: "Classificação PEP",
          contract_manager: "Gestor de contrato",
          contract_inspector: "Fiscal de contrato",
          budget_authority: "Ordenador de despesa",
          board_member: "Membro de conselho",
          other: "Outro vínculo",
        })[item.category] || item.category),
        escapeHtml(item.organization_name || "Não informado"),
        escapeHtml([item.valid_from, item.valid_to].filter(Boolean).join(" – ") || "Período não informado"),
        number((item.evidence_hashes || []).length),
      ],
    },
    "entity-resolution-candidates": {
      headers: ["Entidade A", "Entidade B", "Identificador", "Confiança", "Status", "Decisão"],
      values: (item) => [
        escapeHtml(item.entity_a_name),
        escapeHtml(item.entity_b_name),
        `${escapeHtml(item.identifier_type)}: ${escapeHtml(item.identifier_value)}`,
        `${number(item.confidence)}%`,
        escapeHtml(({ pending: "Pendente", same_entity: "Mesma entidade", distinct_entities: "Entidades distintas" })[item.status] || item.status),
        currentUser?.is_staff && item.status === "pending"
          ? `<button type="button" class="resolution-review-button" data-resolution-id="${escapeHtml(item.id)}">Revisar</button>`
          : "—",
      ],
    },
    relationships: {
      headers: ["Origem", "Relação", "Destino", "Vigência", "Evidências"],
      values: (item) => [
        escapeHtml(item.source_entity_name),
        escapeHtml(item.relationship_type),
        escapeHtml(item.target_entity_name),
        escapeHtml([item.valid_from, item.valid_to].filter(Boolean).join(" – ") || "Não informada"),
        number((item.evidence_hashes || []).length),
      ],
    },
    sources: {
      headers: ["Fonte", "Publicador", "Status", "Última coleta"],
      values: (item) => [
        escapeHtml(item.name),
        escapeHtml(item.publisher || "Não informado"),
        escapeHtml(({ active: "Ativa", preparation: "Em preparação", paused: "Pausada", disabled: "Desativada" })[item.status] || item.status),
        dateLabel(item.last_success_at),
      ],
    },
    evidence: {
      headers: ["Identificador", "Fonte", "Coletada em", "SHA-256"],
      values: (item) => [
        escapeHtml(item.external_id || String(item.id).slice(0, 12)),
        escapeHtml(item.source_name || "Não informada"),
        dateLabel(item.collected_at),
        `<code title="${escapeHtml(item.sha256)}">${escapeHtml(String(item.sha256 || "").slice(0, 16))}…</code>`,
      ],
    },
    "ingestion-runs": {
      headers: ["Fonte", "Status", "Início", "Recebidos", "Novos"],
      values: (item) => [
        escapeHtml(item.source_name),
        escapeHtml(({ pending: "Pendente", running: "Em execução", succeeded: "Concluída", failed: "Falhou" })[item.status] || item.status),
        dateLabel(item.started_at || item.created_at),
        number(item.records_seen),
        number(item.records_created),
      ],
    },
    alerts: {
      headers: ["Alerta", "Regra", "Severidade", "Status", "Criado em"],
      values: (item) => [
        escapeHtml(item.title),
        escapeHtml(item.rule_key || "Não informada"),
        escapeHtml(severityLabel[item.severity] || item.severity),
        escapeHtml(statusLabel[item.status] || item.status),
        dateLabel(item.created_at),
      ],
    },
  }[view];
  if (!rows.length) {
    document.querySelector("#explorer-table").innerHTML = '<div class="empty-state">Nenhum registro encontrado nesta coleção.</div>';
  } else {
    const head = columns.headers.map((value) => `<th>${value}</th>`).join("");
    const body = rows.map((item) => `<tr>${columns.values(item).map((value) => `<td>${value}</td>`).join("")}</tr>`).join("");
    document.querySelector("#explorer-table").innerHTML = `<table class="data-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  }
  document.querySelector("#explorer-total").textContent = `${number(payload.count)} registros`;
  document.querySelector("#explorer-page").textContent = `Página ${explorerPage}`;
  explorerHasNext = Boolean(payload.next);
  explorerHasPrevious = Boolean(payload.previous);
  document.querySelector("#explorer-prev").disabled = !explorerHasPrevious;
  document.querySelector("#explorer-next").disabled = !explorerHasNext;
}

async function loadExplorer() {
  if (!token) return;
  const view = document.querySelector("#dataset-select").value;
  const config = explorerConfig[view];
  const search = document.querySelector("#explorer-search").value.trim();
  const params = new URLSearchParams({ page: String(explorerPage), page_size: "25" });
  if (search) params.set("search", search);
  const payload = await api(`/${config.endpoint}/?${params.toString()}`);
  renderExplorer(payload, view);
}

function renderCases(items) {
  currentCases = Array.isArray(items) ? items : [];
  const query = document.querySelector("#case-search").value.trim().toLocaleLowerCase("pt-BR");
  const filtered = currentCases.filter((item) =>
    [item.reference, item.title, item.objective, item.hypothesis]
      .some((value) => String(value || "").toLocaleLowerCase("pt-BR").includes(query))
  );
  document.querySelector("#case-count").textContent = `${number(currentCases.length)} casos`;
  document.querySelector("#case-list").innerHTML = filtered.length ? filtered.map((item) => {
    const status = { draft: "Rascunho", open: "Aberto", under_review: "Em análise", closed: "Encerrado", archived: "Arquivado" }[item.status] || item.status;
    const priority = { low: "Baixa", normal: "Normal", high: "Alta", urgent: "Urgente" }[item.priority] || item.priority;
    return `<button type="button" class="case-row" data-case-id="${escapeHtml(item.id)}">
      <span class="case-reference">${escapeHtml(item.reference)}</span>
      <strong>${escapeHtml(item.title)}</strong>
      <small>${escapeHtml(item.objective)}</small>
      <span class="case-meta">${status} · Prioridade ${priority} · ${item.classification === "restricted" ? "Restrito" : "Interno"}</span>
    </button>`;
  }).join("") : '<div class="empty-state">Nenhum caso encontrado.</div>';
}

function showCaseDetail(item) {
  currentCase = item;
  const statusLabels = { draft: "Rascunho", open: "Aberto", under_review: "Em análise", closed: "Encerrado", archived: "Arquivado" };
  const priorityLabels = { low: "Baixa", normal: "Normal", high: "Alta", urgent: "Urgente" };
  const classificationLabels = { internal: "Interno", restricted: "Restrito" };
  document.querySelector("#case-detail-title").textContent = `${item.reference} — ${item.title}`;
  const notes = item.notes || [];
  const events = item.events || [];
  document.querySelector("#case-detail-content").innerHTML = `
    <div class="case-detail-actions"><button type="button" class="case-report-button" data-case-report="${escapeHtml(item.id)}">Baixar dossiê PDF</button></div>

    <div class="case-detail-grid">
      <p><strong>Situação:</strong> ${escapeHtml(statusLabels[item.status] || item.status)}</p>
      <p><strong>Prioridade:</strong> ${escapeHtml(priorityLabels[item.priority] || item.priority)}</p>
      <p><strong>Classificação:</strong> ${escapeHtml(classificationLabels[item.classification] || item.classification)}</p>
      <p><strong>Responsável:</strong> ${escapeHtml(item.assigned_to_username || "Não atribuído")}</p>
      <p><strong>Criado por:</strong> ${escapeHtml(item.created_by_username || "Não informado")}</p>
      <p><strong>Atualizado:</strong> ${dateLabel(item.updated_at)}</p>
    </div>
    <p><strong>Objetivo</strong><br>${escapeHtml(item.objective)}</p>
    <p><strong>Hipótese a verificar</strong><br>${escapeHtml(item.hypothesis || "Não registrada")}</p>
    <p><strong>Escopo</strong><br>${escapeHtml(item.scope || "Não registrado")}</p>
    <p><strong>Metodologia</strong><br>${escapeHtml(item.methodology || "Não registrada")}</p>
    <p><strong>Conclusão</strong><br>${escapeHtml(item.conclusion || "Ainda não registrada")}</p>
    <p><strong>Limitações</strong><br>${escapeHtml(item.limitations || "Não registradas")}</p>
    <p><strong>Vínculos:</strong> ${number((item.entities || []).length)} entidades · ${number((item.relationships || []).length)} relacionamentos · ${number((item.alerts || []).length)} alertas · ${number((item.evidence || []).length)} evidências</p>
    <h3>Notas do caso</h3>
    ${notes.length ? notes.map((note) => `<div class="case-history"><strong>${escapeHtml(note.author_username)}</strong><small>${dateLabel(note.created_at)}</small><p>${escapeHtml(note.body)}</p></div>`).join("") : '<p class="subtle-copy">Nenhuma nota registrada.</p>'}
    <h3>Histórico de eventos</h3>
    ${events.length ? events.slice(0, 20).map((entry) => `<div class="case-history"><strong>${escapeHtml(entry.event_type)}</strong><small>${escapeHtml(entry.actor_username)} · ${dateLabel(entry.created_at)}</small><p>${escapeHtml(JSON.stringify(entry.details || {}))}</p></div>`).join("") : '<p class="subtle-copy">Nenhum evento registrado.</p>'}
  `;
  const updateForm = document.querySelector("#case-update-form");
  const noteForm = document.querySelector("#case-note-form");
  updateForm.hidden = !currentUser?.is_staff;
  noteForm.hidden = !currentUser?.is_staff;
  updateForm.elements.status.value = item.status;
  updateForm.elements.priority.value = item.priority;
  document.querySelector("#case-note-body").value = "";
  const detailDialog = document.querySelector("#case-detail-dialog");
  if (!detailDialog.open) detailDialog.showModal();
}


const money = (value) => new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 }).format(Number(value || 0));

function renderBarChart(selector, items, emptyMessage) {
  const el = document.querySelector(selector);
  if (!el) return;
  const rows = (Array.isArray(items) ? items : []).filter((item) => Number(item.value) > 0);
  if (!rows.length) {
    el.innerHTML = `<div class="empty-state">${escapeHtml(emptyMessage)}</div>`;
    return;
  }
  const max = Math.max(...rows.map((item) => Number(item.value)));
  el.innerHTML = rows.map((item) => `
    <div class="bar-row">
      <label title="${escapeHtml(item.label)}">${escapeHtml(item.label)}</label><b>${number(item.value)}</b>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.max(3, Number(item.value) / max * 100)}%"></div></div>
    </div>`).join("");
}

const MIN_COTA_COVERAGE = 50; // % de deputados com dados para liberar o ranking de partidos

function renderSpending(selector, series, emptyMessage, coverage) {
  const el = document.querySelector(selector);
  if (!el) return;
  const rows = Array.isArray(series) ? series : [];
  if (coverage && rows.length && Number(coverage.percent) < MIN_COTA_COVERAGE) {
    const ufs = (coverage.ufs || []).join(", ") || "poucos estados";
    el.innerHTML = `<div class="coverage-warning" role="note"><strong>Ranking indisponível: amostra pequena demais.</strong>
      <p>Só ${number(coverage.deputies_with_data)} de ${number(coverage.deputies_total)} deputados (${escapeHtml(coverage.percent)}%) têm despesas coletadas, apenas de: ${escapeHtml(ufs)}.</p>
      <p>Comparar partidos assim mostraria quantos deputados caíram na amostra, não quem gastou mais. Quando a cobertura passar de ${MIN_COTA_COVERAGE}%, o ranking aparece aqui.</p></div>`;
    return;
  }
  if (!rows.length) {
    el.innerHTML = `<div class="empty-state">${escapeHtml(emptyMessage)}</div>`;
    return;
  }
  el.innerHTML = rows.map((party) => `
    <div class="spending-party"><strong>${escapeHtml(party.party)}</strong>
      ${(party.points || []).map((point) => {
        const growth = point.growth_percent_vs_previous_year;
        const growthHtml = growth === null || growth === undefined ? "" :
          ` <span class="${Number(growth) >= 0 ? "growth-up" : "growth-down"}">(${Number(growth) >= 0 ? "+" : ""}${escapeHtml(growth)}% vs. ano anterior coletado)</span>`;
        const avgHtml = point.average_per_deputy
          ? `<small class="spending-avg"> · média de ${money(point.average_per_deputy)} por deputado (${number(point.deputies)} deputados)</small>` : "";
        return `<div class="spending-point"><span>${escapeHtml(point.year)}</span><span><b>${money(point.total)}</b>${avgHtml}${growthHtml}</span></div>`;
      }).join("")}
    </div>`).join("");
}

let camaraLimit = 4;

function renderCamara(items, note) {
  const el = document.querySelector("#camara-list");
  if (!el) return;
  const rows = Array.isArray(items) ? items : [];
  document.querySelector("#camara-note").textContent = note || "";
  if (!rows.length) {
    el.innerHTML = '<div class="empty-state">Nenhuma proposição coletada ainda. Rode o coletor da Câmara com --include-proposicoes (ou coletar_camara_bulk) para este painel mostrar o que está tramitando.</div>';
    return;
  }
  const shownRows = rows.slice(0, camaraLimit);
  el.innerHTML = shownRows.map((item) => {
    const explanation = item.plain_explanation || {};
    const link = item.source_url ? `<a href="${escapeHtml(item.source_url)}" target="_blank" rel="noreferrer">Ver na fonte oficial ↗</a>` : "";
    return `<article class="camara-card">
      <h3>${escapeHtml(item.title)} — ${escapeHtml(item.type_name || "")}</h3>
      <div class="camara-meta">${escapeHtml(item.status || "Situação não coletada")}${item.author ? ` · Autoria registrada: ${escapeHtml(item.author)}` : ""}</div>
      <p><strong>O que é:</strong> ${escapeHtml(explanation.what_it_is || item.ementa || "")}</p>
      <p><strong>O que muda se aprovar:</strong> ${escapeHtml(explanation.what_changes_if_approved || "")}</p>
      <p><strong>Quem pode ser afetado:</strong> ${escapeHtml(explanation.who_is_affected || "")}</p>
      <p><strong>Próximo passo:</strong> ${escapeHtml(explanation.next_step || "")}</p>
      ${link}
    </article>`;
  }).join("") + (rows.length > shownRows.length ? moreButton("camara-more", rows.length - shownRows.length) : "");
  const camaraMore = document.querySelector("#camara-more");
  if (camaraMore) camaraMore.addEventListener("click", () => { camaraLimit += 4; renderCamara(rows, note); });
}

function renderStats(stats) {
  if (!stats) return;
  const alerts = stats.alerts || {};
  renderBarChart("#chart-severity", alerts.by_severity, "Nenhum alerta registrado ainda.");
  renderBarChart("#chart-source", alerts.by_source, "Nenhum alerta com evidência de fonte ainda.");
  renderBarChart("#chart-city", alerts.by_city, "Nenhum alerta com cidade coletada ainda. Colete cargos/entidades com município para este gráfico existir.");
  renderBarChart("#chart-party", alerts.by_party, "Nenhum alerta com partido coletado ainda. Colete cargos com partido (Câmara/TSE) para este gráfico existir.");
  renderBarChart("#chart-cases-city", stats.cases?.by_city, "Nenhum caso com cidade coletada ainda.");
  renderBarChart("#chart-cases-party", stats.cases?.by_party, "Nenhum caso com partido coletado ainda.");
  const coverage = alerts.coverage || {};
  document.querySelector("#stats-coverage").textContent =
    `Cobertura: ${number(coverage.alerts_scanned)} alertas analisados · ${number(coverage.alerts_with_city)} com cidade · ${number(coverage.alerts_with_party)} com partido. ${coverage.note || ""}`;
  renderSpending("#spending-election", stats.spending?.election_spending_by_party_year,
    "Sem gastos de eleição importados ainda. Importe a prestação de contas do TSE (importar_financas_tse) para ver por partido/ano.");
  renderSpending("#spending-public", stats.spending?.public_spending_by_party_year,
    "Sem cota parlamentar coletada ainda. Rode o coletor da Câmara para ver gastos públicos por partido/ano.",
    stats.spending?.public_spending_coverage);
  renderCamara(stats.camara_propositions, stats.camara_note);
}

async function loadDashboard() {
  const [dashboard, sources, evidence, entities, relationships, alerts, cases] = await Promise.all([
    api("/dashboard/"),
    api("/sources/?page_size=6"),
    api("/evidence/?page_size=5"),
    api("/entities/?page_size=1"),
    api("/relationships/?page_size=6"),
    api("/alerts/?page_size=25"),
    api("/cases/?page_size=20"),
  ]);
  const counts = dashboard.counts || {};
  document.querySelector("#metric-alerts").textContent = number(counts.alerts_pending_review);
  document.querySelector("#nav-alert-count").textContent = number(counts.alerts_pending_review);
  window.nexoEntityCount = Number(entities.count || 0);
  renderSources(sources, counts);
  renderEvidence(evidence);
  renderRelationships(relationships);
  renderAlerts(alerts.results || []);
  renderCases(cases.results || []);
  try {
    renderStats(await api("/stats/overview/"));
  } catch (error) {
    document.querySelector("#stats-coverage").textContent = `Gráficos indisponíveis: ${error.message}`;
  }
  try {
    await loadExplorer();
  } catch (error) {
    document.querySelector("#explorer-table").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  }
  dataMode.innerHTML = "<i></i> DADOS DO NEXO";
  dataMode.title = "Indicadores e registros carregados do banco NEXO";
}

async function showAuthenticatedUser() {
  const user = await api("/auth/me/");
  currentUser = user;
  document.querySelector("#new-case").hidden = !user.is_staff;
  userButton.textContent = user.username.slice(0, 2).toUpperCase();
  userButton.title = `${user.username}${user.is_staff ? " · Administrador" : ""} · Clique para sair`;
  userButton.dataset.authenticated = "true";
  document.querySelector(".notice")?.remove();
  document.querySelector("#alert-review-form").hidden = !user.is_staff;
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
  document.querySelector("#alert-detail-dialog").dataset.alertId = alert.id;
  document.querySelector("#alert-review-form").hidden = !currentUser?.is_staff;
  document.querySelector("#alert-review-note").value = "";
  document.querySelector("#alert-review-error").hidden = true;
  document.querySelector("#alert-detail-title").textContent = alert.title;
  document.querySelector("#alert-detail-content").innerHTML = `
    <p><strong>Status:</strong> ${escapeHtml(statusLabel[alert.status] || alert.status)}</p>
    <p><strong>Severidade:</strong> ${escapeHtml(severityLabel[alert.severity] || alert.severity)}</p>
    <p><strong>Resumo:</strong> ${escapeHtml(alert.summary)}</p>
    <p><strong>Fundamentação:</strong> ${escapeHtml(alert.rationale)}</p>
    <p><strong>Limitações:</strong> ${escapeHtml(alert.limitations)}</p>
    <p><strong>Regra:</strong> ${escapeHtml(alert.rule_key || "Não informada")}</p>
    <p><strong>Evidências vinculadas:</strong> ${number((alert.evidence || []).length)}</p>
    <p class="panel-footnote">Alerta é uma hipótese analítica para revisão humana; não constitui conclusão de irregularidade.</p>
    <div id="alert-rastro" class="alert-rastro"><p class="panel-footnote">Carregando a origem dos dados…</p></div>`;
  alertDialog.showModal();
  api(`/alerts/${encodeURIComponent(alert.id)}/rastro/`).then((dados) => {
    const alvo = document.querySelector("#alert-rastro");
    if (alvo && alertDialog.dataset.alertId === alert.id) alvo.innerHTML = rastroHtml(dados);
  }).catch(() => {
    const alvo = document.querySelector("#alert-rastro");
    if (alvo) alvo.innerHTML = '<p class="panel-footnote">Não foi possível carregar a origem dos dados agora.</p>';
  });
});

document.querySelector("#evidence-info").addEventListener("click", () => {
  window.alert("O NEXO armazena a origem, a data de coleta e um hash SHA-256 da representação canônica dos campos públicos selecionados. Esse hash não comprova, isoladamente, autoria ou veracidade.");
});

document.querySelector("#explorer-table").addEventListener("click", (event) => {
  const button = event.target.closest("[data-resolution-id]");
  if (!button || !currentUser?.is_staff) return;
  const candidate = currentResolutionCandidates.find((item) => item.id === button.dataset.resolutionId);
  if (!candidate) return;
  currentResolutionCandidate = candidate;
  document.querySelector("#resolution-review-title").textContent =
    `${candidate.entity_a_name} ↔ ${candidate.entity_b_name}`;
  document.querySelector("#resolution-review-context").innerHTML = `
    <p><strong>Identificador:</strong> ${escapeHtml(candidate.identifier_type)} — ${escapeHtml(candidate.identifier_value)}</p>
    <p><strong>Origem:</strong> ${escapeHtml(candidate.issuer)}</p>
    <p><strong>Confiança:</strong> ${number(candidate.confidence)}%</p>
    <p>${escapeHtml(candidate.rationale)}</p>
    <p><strong>Evidências:</strong> ${escapeHtml(candidate.evidence_a_hash)} · ${escapeHtml(candidate.evidence_b_hash)}</p>
    <p class="panel-footnote">A decisão registra a revisão, mas não mescla nem exclui entidades automaticamente.</p>`;
  document.querySelector("#resolution-review-error").hidden = true;
  document.querySelector("#resolution-review-note").value = "";
  document.querySelector("#resolution-review-dialog").showModal();
});
document.querySelector("#close-resolution").addEventListener("click", () => {
  document.querySelector("#resolution-review-dialog").close();
});
document.querySelector("#resolution-review-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentResolutionCandidate) return;
  const form = new FormData(event.currentTarget);
  const errorBox = document.querySelector("#resolution-review-error");
  errorBox.hidden = true;
  try {
    await api(`/entity-resolution-candidates/${currentResolutionCandidate.id}/review/`, {
      method: "POST",
      body: { status: form.get("status"), note: String(form.get("note") || "").trim() },
    });
    document.querySelector("#resolution-review-dialog").close();
    currentResolutionCandidate = null;
    await loadExplorer();
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  }
});

document.querySelector("#dataset-select").addEventListener("change", () => {
  explorerPage = 1;
  loadExplorer().catch((error) => {
    document.querySelector("#explorer-table").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  });
});
document.querySelector("#explorer-search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  explorerPage = 1;
  loadExplorer().catch((error) => {
    document.querySelector("#explorer-table").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  });
});
document.querySelector("#explorer-prev").addEventListener("click", () => {
  if (!explorerHasPrevious) return;
  explorerPage = Math.max(1, explorerPage - 1);
  loadExplorer();
});
document.querySelector("#explorer-next").addEventListener("click", () => {
  if (!explorerHasNext) return;
  explorerPage += 1;
  loadExplorer();
});
document.querySelectorAll("[data-module]").forEach((button) => button.addEventListener("click", () => {
  document.querySelector("#dataset-select").value = button.dataset.dataset || "entities";
  document.querySelector("#explorer-search").value = button.dataset.search || "";
  explorerPage = 1;
  if (button.dataset.severity) {
    const filter = document.querySelector(`[data-filter="${button.dataset.severity}"]`);
    if (filter) filter.click();
  }
  document.querySelector("#base-dados").scrollIntoView({ behavior: "smooth", block: "start" });
  loadExplorer().catch((error) => {
    document.querySelector("#explorer-table").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  });
}));

document.querySelectorAll(".nav-link[data-view]").forEach((link) => link.addEventListener("click", () => {
  document.querySelector("#dataset-select").value = link.dataset.view;
  explorerPage = 1;
  loadExplorer().catch((error) => {
    document.querySelector("#explorer-table").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  });
}));

document.querySelector("#new-case").addEventListener("click", () => {
  document.querySelector("#case-error").hidden = true;
  document.querySelector("#case-form").reset();
  document.querySelector("#case-dialog").showModal();
});
document.querySelector("#close-case").addEventListener("click", () => document.querySelector("#case-dialog").close());
document.querySelector("#close-case-detail").addEventListener("click", () => document.querySelector("#case-detail-dialog").close());
document.querySelector("#case-search").addEventListener("input", () => renderCases(currentCases));

document.querySelector("#case-detail-content").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-case-report]");
  if (!button || !token) return;
  button.disabled = true;
  const caseId = button.dataset.caseReport;
  try {
    const response = await fetch(`${API_BASE}/cases/${encodeURIComponent(caseId)}/report/`, {
      headers: { Authorization: `Token ${token}`, Accept: "application/pdf" },
    });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `Falha HTTP ${response.status}`);
    }
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = `dossie-${currentCase?.reference || "nexo"}.pdf`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);
  } catch (error) {
    window.alert("Não foi possível gerar o dossiê: " + error.message);
  } finally {
    button.disabled = false;
  }
});



document.querySelector("#case-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-case-id]");
  if (!button) return;
  const item = currentCases.find((entry) => entry.id === button.dataset.caseId);
  if (item) showCaseDetail(item);
});

document.querySelector("#case-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = document.querySelector("#case-submit");
  const data = new FormData(form);
  const payload = Object.fromEntries(data.entries());
  submit.disabled = true;
  submit.textContent = "Criando…";
  const errorBox = document.querySelector("#case-error");
  errorBox.hidden = true;
  try {
    await api("/cases/", { method: "POST", body: payload });
    document.querySelector("#case-dialog").close();
    await loadDashboard();
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    submit.disabled = false;
    submit.textContent = "Criar caso";
  }
});

document.querySelector("#case-update-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentCase) return;
  const form = new FormData(event.currentTarget);
  try {
    await api(`/cases/${currentCase.id}/`, {
      method: "PATCH",
      body: { status: form.get("status"), priority: form.get("priority") },
    });
    await loadDashboard();
    const refreshed = currentCases.find((item) => item.id === currentCase.id);
    if (refreshed) showCaseDetail(refreshed);
  } catch (error) {
    window.alert("Não foi possível atualizar o caso: " + error.message);
  }
});

document.querySelector("#case-note-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentCase) return;
  const body = document.querySelector("#case-note-body").value.trim();
  if (!body) return;
  try {
    await api("/case-notes/", { method: "POST", body: { case: currentCase.id, body } });
    await loadDashboard();
    const refreshed = currentCases.find((item) => item.id === currentCase.id);
    if (refreshed) showCaseDetail(refreshed);
  } catch (error) {
    window.alert("Não foi possível registrar a nota: " + error.message);
  }
});

document.querySelector("#alert-review-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const alert = currentAlerts.find((item) => item.id === document.querySelector("#alert-detail-dialog").dataset.alertId);
  if (!alert) return;
  const form = new FormData(event.currentTarget);
  const note = String(form.get("note") || "").trim();
  const errorBox = document.querySelector("#alert-review-error");
  errorBox.hidden = true;
  try {
    await api(`/alerts/${alert.id}/review/`, {
      method: "POST",
      body: { status: form.get("status"), note },
    });
    document.querySelector("#alert-detail-dialog").close();
    event.currentTarget.reset();
    await loadDashboard();
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  }
});

// Assistente investigativo (Ollama local)
const assistantForm = document.querySelector("#assistant-form");
if (assistantForm) {
  assistantForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = document.querySelector("#assistant-question").value.trim();
    const entityId = document.querySelector("#assistant-entity-id").value.trim();
    const caseId = document.querySelector("#assistant-case-id").value.trim();
    const answerBox = document.querySelector("#assistant-answer");
    const submit = document.querySelector("#assistant-submit");
    if (!question) return;
    if (!token) {
      answerBox.hidden = false;
      answerBox.textContent = "Entre com sua conta NEXO para usar o assistente.";
      return;
    }
    const body = { question };
    if (entityId) body.entity_id = entityId;
    if (caseId) body.case_id = caseId;
    submit.disabled = true;
    submit.textContent = "Pensando...";
    answerBox.hidden = false;
    answerBox.textContent = "Consultando o Ollama local, pode levar alguns segundos...";
    try {
      const result = await api("/ai/assistant/", { method: "POST", body });
      answerBox.textContent = result.answer || "O assistente não retornou texto.";
    } catch (error) {
      answerBox.textContent = error.status === 503
        ? "Assistente indisponível aqui: ele só funciona no ambiente local com o Ollama ligado (iniciar-nexo.ps1). No site hospedado, o servidor não alcança o seu notebook."
        : `Não foi possível responder: ${error.message}`;
    } finally {
      submit.disabled = false;
      submit.textContent = "Perguntar";
    }
  });
}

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

// ---------- Shell do redesign: menu mobile, busca do topo, CTA e estado de sessão ----------
(function initShell() {
  const menuButton = document.querySelector("#menu-button");
  const scrim = document.querySelector("#sidebar-scrim");
  const closeNav = () => {
    document.body.classList.remove("nav-open");
    if (scrim) scrim.hidden = true;
    if (menuButton) menuButton.setAttribute("aria-expanded", "false");
  };
  if (menuButton) {
    menuButton.addEventListener("click", () => {
      const open = document.body.classList.toggle("nav-open");
      if (scrim) scrim.hidden = !open;
      menuButton.setAttribute("aria-expanded", String(open));
    });
  }
  if (scrim) scrim.addEventListener("click", closeNav);
  document.querySelectorAll(".nav-link").forEach((link) => link.addEventListener("click", () => {
    document.querySelectorAll(".nav-link.active").forEach((item) => item.classList.remove("active"));
    link.classList.add("active");
    closeNav();
  }));

  const heroLogin = document.querySelector("#hero-login");
  if (heroLogin) heroLogin.addEventListener("click", () => userButton.click());

  const topSearchForm = document.querySelector("#top-search-form");
  if (topSearchForm) {
    topSearchForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const term = document.querySelector("#top-search").value.trim();
      document.querySelector("#dataset-select").value = "entities";
      document.querySelector("#explorer-search").value = term;
      explorerPage = 1;
      document.querySelector("#base-dados").scrollIntoView({ behavior: "smooth", block: "start" });
      loadExplorer().catch((error) => {
        document.querySelector("#explorer-table").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
      });
    });
  }

  const syncSessionClass = () => {
    document.body.classList.toggle("signed-out", userButton.textContent.trim() === "Entrar");
  };
  new MutationObserver(syncSessionClass).observe(userButton, { childList: true, characterData: true, subtree: true });
  syncSessionClass();
})();
