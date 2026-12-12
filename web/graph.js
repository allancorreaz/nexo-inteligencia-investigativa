(() => {
  const API_BASE = document.querySelector('meta[name="nexo-api-base"]')?.content || "http://127.0.0.1:8001/api";
  const TOKEN_KEY = "nexo_api_token";
  const relationshipLabels = { socio_de: "Sócio de", estabelecimento_de: "Estabelecimento de", fornecedor_em: "Fornecedor no contrato", orgao_contratante_de: "Órgão contratante", contratado_por: "Contratado por", doou_para: "Doou para campanha", forneceu_para_campanha: "Fornecedor de campanha", mandato_documentado_em: "Mandato documentado em", despesa_parlamentar_com: "Despesa parlamentar com", apresentou_proposicao: "Apresentou proposição", eleito_para: "Resultado eleitoral", suplente_para: "Resultado eleitoral: suplente", candidatou_se: "Candidatou-se" };
  const status = document.querySelector("#graph-api-status");
  const searchForm = document.querySelector("#entity-search-form");
  const searchInput = document.querySelector("#entity-search");
  const results = document.querySelector("#entity-search-results");
  const depthSelect = document.querySelector("#graph-depth");
  const limitSelect = document.querySelector("#graph-limit");
  const reloadButton = document.querySelector("#reload-graph");
  const summary = document.querySelector("#graph-summary");
  const workspace = document.querySelector("#graph-workspace");
  const methodology = document.querySelector("#graph-methodology");
  let token = null;
  let selectedEntity = null;
  let currentGraph = null;

  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
  const kind = { person: "Pessoa", company: "Empresa", public_body: "Órgão público", contract: "Contrato", other: "Outro" };
  function safeSourceUrl(value) {
    try {
      const url = new URL(value);
      return ["https:", "http:"].includes(url.protocol) ? url.href : "#";
    } catch { return "#"; }
  }
  async function api(path) {
    const response = await fetch(API_BASE + path, {
      headers: { Accept: "application/json", ...(token ? { Authorization: "Token " + token } : {}) },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Falha HTTP " + response.status);
    return data;
  }
  function showError(target, message) {
    target.innerHTML = '<p class="graph-error">' + esc(message) + '</p>';
  }
  async function checkApi() {
    try {
      const health = await api("/health/");
      status.textContent = health.status === "ok" ? "API conectada" : "API degradada";
    } catch {
      status.textContent = "API indisponível";
    }
  }
  function renderSearch(items) {
    if (!items.length) {
      results.innerHTML = '<p class="graph-empty">Nenhuma entidade encontrada.</p>';
      return;
    }
    results.innerHTML = items.map((item) => `
      <button type="button" class="entity-result" data-entity-id="${esc(item.id)}" aria-pressed="${selectedEntity?.id === item.id}">
        <span class="entity-kind">${esc(kind[item.entity_type] || item.entity_type)}</span>
        <strong>${esc(item.name)}</strong>
        <small>${esc(item.state_abbreviation || item.municipality_name || "Localidade não informada")}</small>
      </button>`).join("");
  }
  async function searchEntities(term) {
    results.innerHTML = '<p class="graph-empty">Pesquisando na base local…</p>';
    try {
      const data = await api("/entities/?search=" + encodeURIComponent(term) + "&page_size=20");
      renderSearch(data.results || []);
    } catch (error) {
      showError(results, error.message);
    }
  }
  function renderGraph(graph) {
    currentGraph = graph;
    const byId = new Map(graph.nodes.map((node) => [node.id, node]));
    summary.hidden = false;
    summary.innerHTML = `
      <div class="summary-chip"><strong>${graph.node_count}</strong>Entidades</div>
      <div class="summary-chip"><strong>${graph.edge_count}</strong>Relações documentadas</div>
      <div class="summary-chip"><strong>${graph.depth}</strong>Níveis percorridos</div>
      ${graph.truncated ? '<div class="summary-chip">Limite atingido — refine a busca ou aumente o limite.</div>' : ""}
      <a class="summary-chip graph-profile-link" href="./profile.html?id=${encodeURIComponent(graph.root)}">Abrir perfil completo</a>
    `;
    const nodes = graph.nodes.map((node) => `
      <button type="button" class="graph-node ${node.id === graph.root ? "selected" : ""}" data-focus-id="${esc(node.id)}">
        <span class="node-meta"><span>${esc(kind[node.type] || node.type)}</span>${node.state ? '<span>' + esc(node.state) + '</span>' : ""}</span>
        <strong>${esc(node.name)}</strong>
        <small>${esc(node.municipality || node.description || "Sem descrição adicional")}</small>
      </button>`).join("");
    const edges = graph.edges.map((edge) => {
      const source = byId.get(edge.source);
      const target = byId.get(edge.target);
      const evidence = edge.evidence.map((item) => `
        <div><a href="${esc(safeSourceUrl(item.source_url))}" target="_blank" rel="noreferrer">${esc(item.source)} · ${esc(item.external_id || item.sha256.slice(0, 12))}</a><small>SHA-256: ${esc(item.sha256)} · Coletado em ${esc(new Date(item.collected_at).toLocaleString("pt-BR"))}</small></div>`).join("");
      return `
        <article class="graph-edge">
          <div class="edge-title"><strong>${esc(source?.name || "Entidade")}</strong><span>${esc(relationshipLabels[edge.type] || edge.type)}</span><strong>${esc(target?.name || "Entidade")}</strong></div>
          ${edge.description ? '<p>' + esc(edge.description) + '</p>' : ""}
          <div class="edge-evidence">${evidence || '<small>Sem evidência disponível</small>'}</div>
        </article>`;
    }).join("");
    workspace.innerHTML = `
      <section class="graph-panel"><h2>Entidades no entorno</h2><div class="graph-node-list">${nodes}</div></section>
      <section class="graph-panel"><h2>Relacionamentos e evidências</h2><div class="graph-edge-list">${edges || '<p class="graph-empty">Nenhum relacionamento documentado neste recorte.</p>'}</div></section>`;
    methodology.textContent = graph.methodology || "";
    reloadButton.disabled = false;
  }
  async function loadGraph(entity = selectedEntity) {
    if (!entity) return;
    selectedEntity = entity;
    workspace.innerHTML = '<div class="panel graph-placeholder"><strong>Carregando relações documentadas…</strong></div>';
    try {
      const graph = await api("/entities/" + encodeURIComponent(entity.id) + "/graph/?depth=" + depthSelect.value + "&max_nodes=" + limitSelect.value);
      renderGraph(graph);
      renderSearch(Array.from(results.querySelectorAll("[data-entity-id]")).map((button) => ({
        id: button.dataset.entityId,
        name: button.querySelector("strong")?.textContent || "",
        entity_type: button.querySelector(".entity-kind")?.textContent || "",
      })));
    } catch (error) {
      showError(workspace, error.message);
    }
  }
  searchForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const term = searchInput.value.trim();
    if (term.length >= 2) searchEntities(term);
  });
  results.addEventListener("click", (event) => {
    const button = event.target.closest("[data-entity-id]");
    if (!button) return;
    const item = { id: button.dataset.entityId, name: button.querySelector("strong")?.textContent || "", entity_type: button.querySelector(".entity-kind")?.textContent || "" };
    selectedEntity = item;
    loadGraph(item);
  });
  workspace.addEventListener("click", (event) => {
    const button = event.target.closest("[data-focus-id]");
    if (!button || !currentGraph) return;
    const node = currentGraph.nodes.find((item) => item.id === button.dataset.focusId);
    if (node) loadGraph({ id: node.id, name: node.name, entity_type: node.type });
  });
  reloadButton.addEventListener("click", () => loadGraph());
  async function initialize() {
    try { token = sessionStorage.getItem(TOKEN_KEY); } catch { token = null; }
    if (!token) {
      showError(workspace, "Entre no NEXO pela página principal para abrir o grafo. A sessão de autenticação é compartilhada entre as páginas desta origem.");
      await checkApi();
      return;
    }
    await checkApi();
    const entityId = new URLSearchParams(window.location.search).get("id");
    if (entityId) {
      try {
        const entity = await api("/entities/" + encodeURIComponent(entityId) + "/");
        selectedEntity = entity;
        searchInput.value = entity.name || "";
        renderSearch([entity]);
        await loadGraph(entity);
      } catch (error) {
        showError(workspace, error.message);
      }
    }
  }
  initialize();
})();
