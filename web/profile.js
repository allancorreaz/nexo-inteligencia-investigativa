(() => {
  const API_BASE = document.querySelector('meta[name="nexo-api-base"]')?.content || "http://127.0.0.1:8001/api";
  const TOKEN_KEY = "nexo_api_token";
  const status = document.querySelector("#profile-api-status");
  const form = document.querySelector("#profile-search-form");
  const input = document.querySelector("#profile-search-input");
  const results = document.querySelector("#profile-search-results");
  const content = document.querySelector("#profile-content");
  let token = null;
  let selectedId = null;
  const kinds = { person: "Pessoa", company: "Empresa", public_body: "Órgão público", contract: "Contrato", other: "Outro" };
  const relationLabels = { socio_de: "Sócio de", estabelecimento_de: "Estabelecimento de", fornecedor_em: "Fornecedor no contrato", orgao_contratante_de: "Órgão contratante", contratado_por: "Contratado por", doou_para: "Doou para campanha", forneceu_para_campanha: "Fornecedor de campanha", mandato_documentado_em: "Mandato documentado em", despesa_parlamentar_com: "Despesa parlamentar com", apresentou_proposicao: "Apresentou proposição" };
  const labels = { pep_classification: "Classificação PEP", candidacy: "Candidatura", elected_result: "Resultado eleitoral: eleito", substitute_result: "Resultado eleitoral: suplente", career_position: "Cargo efetivo/de carreira", commissioned_position: "Cargo comissionado", political_appointment: "Cargo político", public_function: "Função pública", military_link: "Vínculo militar", temporary_position: "Vínculo temporário", outsourced_service: "Vínculo terceirizado publicado", elected_mandate: "Mandato eletivo" };
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  function safeUrl(value) {
    try { const url = new URL(value); return ["http:", "https:"].includes(url.protocol) ? url.href : "#"; }
    catch { return "#"; }
  }
  async function api(path, options = {}) {
    const response = await fetch(API_BASE + path, { ...options, headers: { Accept: "application/json", ...(token ? { Authorization: "Token " + token } : {}), ...(options.headers || {}) } });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Falha HTTP " + response.status);
    return data;
  }
  function error(target, message) { target.innerHTML = '<p class="profile-error">' + esc(message) + '</p>'; }
  async function checkApi() {
    try { const data = await api("/health/"); status.textContent = data.status === "ok" ? "API conectada" : "API degradada"; }
    catch { status.textContent = "API indisponível"; }
  }
  function renderResults(items) {
    results.innerHTML = items.length ? items.map(item => `
      <button type="button" class="profile-result" data-entity-id="${esc(item.id)}" aria-pressed="${selectedId === item.id}">
        <span class="profile-kind">${esc(kinds[item.entity_type] || item.entity_type)}</span><strong>${esc(item.name)}</strong>
        <small>${esc(item.state_abbreviation || item.municipality_name || "Localidade não informada")}</small>
      </button>`).join("") : '<p class="profile-empty">Nenhuma entidade encontrada.</p>';
  }
  async function search(term) {
    results.innerHTML = '<p class="profile-empty">Pesquisando…</p>';
    try { const data = await api("/entities/?search=" + encodeURIComponent(term) + "&page_size=20"); renderResults(data.results || []); }
    catch (err) { error(results, err.message); }
  }
  function evidenceHtml(items) {
    if (!items.length) return "";
    return '<div class="profile-evidence">' + items.map(item => `
      <div><a href="${esc(safeUrl(item.source_url))}" target="_blank" rel="noreferrer">${esc(item.source)} · ${esc(item.external_id || item.sha256.slice(0,12))}</a>
      <small>SHA-256: ${esc(item.sha256)} · ${esc(new Date(item.collected_at).toLocaleString("pt-BR"))}</small>
      ${item.storage_available ? '<button type="button" data-download-id="' + esc(item.id) + '">Baixar arquivo verificado</button>' : ""}</div>`).join("") + '</div>';
  }
  function renderProfile(data) {
    const e = data.entity;
    const roles = data.public_roles.map(item => `
      <article class="profile-item"><div class="profile-row"><strong>${esc(item.role_name)}</strong><span class="profile-tag">${esc(labels[item.category] || item.category)}</span></div>
      <p>${esc(item.organization || "Organização não identificada")} · ${esc(item.valid_from || "Início não informado")} até ${esc(item.valid_to || "vigência em aberto")}</p>
      <small>Status: ${esc(item.status)}</small>${evidenceHtml(item.evidence)}</article>`).join("");
    const relations = data.relationships.map(item => `
      <article class="profile-item"><div class="profile-row"><strong>${esc(item.source.name)} → ${esc(item.target.name)}</strong><span class="profile-tag">${esc(relationLabels[item.type] || item.type)}</span></div>
      ${item.description ? '<p>' + esc(item.description) + '</p>' : ""}<small>${esc(item.status)} · ${esc(item.valid_from || "data não informada")}</small>${evidenceHtml(item.evidence)}</article>`).join("");
    const alerts = data.alerts.map(item => `
      <article class="profile-item"><div class="profile-row"><strong>${esc(item.title)}</strong><span class="profile-tag">${esc(item.severity)}</span></div>
      <p>${esc(item.summary)}</p><small>${esc(item.rule)} · ${esc(item.status)}</small>${evidenceHtml(item.evidence)}</article>`).join("");
    const identifiers = data.identifiers.map(item => `
      <article class="profile-item"><strong>${esc(item.type)}: ${esc(item.value)}</strong><small>${esc(item.issuer)} · Evidência: ${esc(item.evidence_id)}</small></article>`).join("");
    const evidence = data.evidence.map(item => `
      <article class="profile-item"><div class="profile-row"><strong>${esc(item.source)}</strong><span class="profile-tag">${esc(item.external_id || "Registro")}</span></div>
      <small>SHA-256: ${esc(item.sha256)} · ${esc(new Date(item.collected_at).toLocaleString("pt-BR"))}</small>
      <div class="profile-evidence"><a href="${esc(safeUrl(item.source_url))}" target="_blank" rel="noreferrer">Consultar fonte original</a>${item.storage_available ? '<button type="button" data-download-id="' + esc(item.id) + '">Baixar arquivo verificado</button>' : ""}</div></article>`).join("");
    content.innerHTML = `
      <section class="panel profile-section"><div class="profile-header"><div><span class="eyebrow">${esc(kinds[e.type] || e.type)}</span><h2>${esc(e.name)}</h2><p>${esc(e.description || "Sem descrição adicional.")}<br>${esc([e.municipality,e.state].filter(Boolean).join(" / ") || "Localidade não informada")}</p></div>
      <div class="profile-actions"><a href="./graph.html?id=${encodeURIComponent(e.id)}">Abrir grafo investigativo</a></div></div></section>
      <section class="profile-metrics"><div class="profile-metric"><strong>${data.identifiers.length}</strong><small>Identificadores</small></div><div class="profile-metric"><strong>${data.public_roles.length}</strong><small>Cargos e vínculos</small></div><div class="profile-metric"><strong>${data.relationships.length}</strong><small>Relacionamentos</small></div><div class="profile-metric"><strong>${data.alerts.length}</strong><small>Alertas ativos</small></div></section>
      ${data.limits.truncated ? '<p class="profile-truncation">Este perfil atingiu o limite de itens exibidos em pelo menos uma coleção. Use a pesquisa e os filtros das coleções para aprofundar.</p>' : ""}
      <div class="profile-columns"><section class="profile-section"><h3>Identificadores públicos</h3><div class="profile-list">${identifiers || '<p class="profile-empty">Nenhum identificador registrado.</p>'}</div></section>
      <section class="profile-section"><h3>Cargos e vínculos públicos</h3><div class="profile-list">${roles || '<p class="profile-empty">Nenhum vínculo registrado.</p>'}</div></section></div>
      <section class="profile-section"><h3>Relacionamentos documentados</h3><div class="profile-list">${relations || '<p class="profile-empty">Nenhum relacionamento documentado.</p>'}</div></section>
      <section class="profile-section"><h3>Alertas associados</h3><div class="profile-list">${alerts || '<p class="profile-empty">Nenhum alerta ativo associado.</p>'}</div></section>
      <section class="profile-section"><h3>Repositório de evidências</h3><div class="profile-list">${evidence || '<p class="profile-empty">Nenhuma evidência registrada.</p>'}</div></section>
      <p class="graph-methodology">${esc(data.methodology)}</p>`;
  }
  async function loadProfile(id) {
    selectedId = id;
    content.innerHTML = '<div class="panel profile-placeholder"><strong>Carregando perfil documental…</strong></div>';
    try { const data = await api("/entities/" + encodeURIComponent(id) + "/profile/"); renderProfile(data); renderResults(Array.from(results.querySelectorAll("[data-entity-id]")).map(btn => ({ id: btn.dataset.entityId, name: btn.querySelector("strong")?.textContent || "", entity_type: btn.querySelector(".profile-kind")?.textContent || "" }))); }
    catch (err) { error(content, err.message); }
  }
  async function downloadEvidence(id, button) {
    button.disabled = true;
    try {
      const response = await fetch(API_BASE + "/evidence/" + encodeURIComponent(id) + "/download/", { headers: { Authorization: "Token " + token } });
      if (!response.ok) { const payload = await response.json().catch(() => ({})); throw new Error(payload.detail || "Falha no download."); }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "nexo-evidence-" + id + ".json";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) { window.alert(err.message); }
    finally { button.disabled = false; }
  }
  form.addEventListener("submit", event => { event.preventDefault(); const term = input.value.trim(); if (term.length >= 2) search(term); });
  results.addEventListener("click", event => { const button = event.target.closest("[data-entity-id]"); if (button) loadProfile(button.dataset.entityId); });
  content.addEventListener("click", event => { const button = event.target.closest("[data-download-id]"); if (button) downloadEvidence(button.dataset.downloadId, button); });
  async function initialize() {
    try { token = sessionStorage.getItem(TOKEN_KEY); } catch { token = null; }
    await checkApi();
    if (!token) { error(content, "Entre no NEXO pela página principal para consultar perfis. A sessão é compartilhada entre páginas da mesma origem."); return; }
    const id = new URLSearchParams(window.location.search).get("id");
    if (id) {
      try { const entity = await api("/entities/" + encodeURIComponent(id) + "/"); input.value = entity.name || ""; await loadProfile(id); }
      catch (err) { error(content, err.message); }
    }
  }
  initialize();
})();
