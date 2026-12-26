/* NEXO — módulos separados, resumo gerencial e notícias de investigação.
 * Não altera a lógica do app.js: só mostra uma parte da página por vez (via #âncora)
 * e acrescenta o resumo gerencial a partir de /stats/overview/ (renderStats). */
(function () {
  "use strict";

  var MAIN = document.querySelector("main.main");
  if (!MAIN) return;

  /* ---------- 1. módulos ---------- */
  var GRUPOS = {
    gerencial: { nome: "Visão gerencial", itens: [".hero", ".notice", ".metrics", "#resumo-gerencial"] },
    guia: { nome: "Como investigar", itens: ["#como-investigar"] },
    alertas: { nome: "Alertas e fontes", itens: [".content-grid:not(.lower-grid)"] },
    graficos: { nome: "Gráficos", itens: ["#graficos"] },
    poder: { nome: "Pessoas e poder", itens: ["#modulos", "#base-dados"] },
    dinheiro: { nome: "Dinheiro público", itens: ["#gastos", "#camara-explicada"] },
    evidencias: { nome: "Evidências e relações", itens: [".lower-grid"] },
    casos: { nome: "Casos e assistente", itens: ["#investigacoes", "#assistente"] },
    noticias: { nome: "Notícias de investigação", itens: ["#noticias"] },
    sobre: { nome: "Sobre o projeto e autor", itens: ["#sobre"] }
  };

  var ANCORA = {
    "": "gerencial", "visao-geral": "gerencial", "entidades": "gerencial", "resumo-gerencial": "gerencial",
    "como-investigar": "guia",
    "alertas": "alertas", "fontes": "alertas",
    "graficos": "graficos",
    "modulos": "poder", "base-dados": "poder",
    "gastos": "dinheiro", "camara-explicada": "dinheiro",
    "relacionamentos": "evidencias", "evidencias": "evidencias",
    "investigacoes": "casos", "assistente": "casos",
    "noticias": "noticias",
    "sobre": "sobre", "autor": "sobre"
  };

  var atual = "";
  var barra = null;

  function marcar() {
    Object.keys(GRUPOS).forEach(function (g) {
      GRUPOS[g].itens.forEach(function (sel) {
        MAIN.querySelectorAll(":scope > " + sel).forEach(function (el) { el.setAttribute("data-grupo", g); });
      });
    });
  }

  function criarBarra() {
    barra = document.createElement("div");
    barra.className = "modulo-bar";
    barra.id = "modulo-bar";
    barra.innerHTML =
      '<a class="modulo-voltar" href="#visao-geral">← Visão gerencial</a>' +
      '<span class="modulo-nome" id="modulo-nome"></span>' +
      '<button type="button" class="modulo-tour" data-tour-iniciar>Tour guiado</button>';
    var top = MAIN.querySelector(".topbar");
    top.insertAdjacentElement("afterend", barra);
  }

  function mostrar(grupo, ancora) {
    if (!GRUPOS[grupo]) grupo = "gerencial";
    atual = grupo;
    MAIN.querySelectorAll(":scope > [data-grupo]").forEach(function (el) {
      el.hidden = el.getAttribute("data-grupo") !== grupo;
    });
    MAIN.setAttribute("data-modulo", grupo);
    barra.hidden = grupo === "gerencial";
    document.getElementById("modulo-nome").textContent = GRUPOS[grupo].nome;
    marcarMenu(ancora);
    var alvo = ancora ? document.getElementById(ancora) : null;
    if (alvo && !alvo.closest("[hidden]")) alvo.scrollIntoView({ block: "start" });
    else window.scrollTo(0, 0);
    document.title = (grupo === "gerencial" ? "" : GRUPOS[grupo].nome + " · ") + "NEXO | Inteligência Investigativa";
  }

  function marcarMenu(ancora) {
    var links = document.querySelectorAll(".sidebar .nav-link");
    var achou = false;
    var ativo = document.querySelector(".sidebar .nav-link.active");
    if (ativo) {
      var hh = (ativo.getAttribute("href") || "").replace(/^#/, "");
      if (ANCORA.hasOwnProperty(hh) && ANCORA[hh] === atual && (hh === ancora || !ancora)) return;
    }
    links.forEach(function (a) { a.classList.remove("active"); });
    links.forEach(function (a) {
      var h = (a.getAttribute("href") || "");
      if (!achou && h.charAt(0) === "#" && (h.slice(1) === ancora || (!ancora && ANCORA[h.slice(1)] === atual))) {
        a.classList.add("active"); achou = true;
      }
    });
    if (!achou) {
      links.forEach(function (a) {
        var h = (a.getAttribute("href") || "");
        if (!achou && h.charAt(0) === "#" && ANCORA[h.slice(1)] === atual) { a.classList.add("active"); achou = true; }
      });
    }
  }

  function rota() {
    var id = decodeURIComponent((location.hash || "").replace(/^#/, ""));
    var grupo = ANCORA.hasOwnProperty(id) ? ANCORA[id] : (document.getElementById(id) && document.getElementById(id).closest("[data-grupo]") ? document.getElementById(id).closest("[data-grupo]").getAttribute("data-grupo") : "gerencial");
    mostrar(grupo, id && ANCORA.hasOwnProperty(id) && id !== "visao-geral" ? id : "");
  }

  /* buscas feitas de outro módulo precisam abrir "Pessoas e poder" antes */
  function garantirPoder() { if (atual !== "poder") mostrar("poder", "base-dados"); }
  document.addEventListener("submit", function (e) {
    if (e.target && e.target.id === "top-search-form") garantirPoder();
  }, true);

  /* ---------- 2. resumo gerencial ---------- */
  var LIMITES = [
    { re: /Cota Parlamentar/i, nota: "Coletada por amostra de deputados." },
    { re: /Portal Nacional de Contratações Públicas/i, nota: "É uma amostra de contratos, não o total do país." },
    { re: /TCE-RJ/i, nota: "Ainda sem dados: o site do tribunal não responde às coletas." },
    { re: /Prestação de Contas/i, nota: "Prestação de contas do TSE ainda não importada." }
  ];

  function nivel(fonte, cobertura) {
    if (!fonte.evidences) return { cls: "cinza", txt: "Sem dados", nota: "Cadastrada, mas ainda não trouxe registros." };
    if (/Cota Parlamentar/i.test(fonte.name) && cobertura && cobertura.percent < 50) {
      return { cls: "vermelho", txt: "Parcial", nota: "Só " + cobertura.deputies_with_data + " de " + cobertura.deputies_total + " deputados (" + cobertura.percent + "%). Ranking de partidos desativado." };
    }
    if (/Portal Nacional de Contratações Públicas/i.test(fonte.name)) {
      return { cls: "amarelo", txt: "Amostra", nota: "Não representa todos os contratos do país." };
    }
    return { cls: "verde", txt: "Coletada", nota: "Dados oficiais com data e SHA-256." };
  }

  function el(tag, cls, texto) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }
  function n(v) { return new Intl.NumberFormat("pt-BR").format(Number(v || 0)); }

  function pacoteVerificacao(stats) {
    var fontes = (stats.sources_overview || []).filter(function (f) { return f.evidences > 0; });
    var linhas = [
      "TAREFA: você é um verificador independente. Abaixo estão fontes oficiais usadas pelo sistema NEXO (dados públicos brasileiros), com um registro de exemplo cada.",
      "Para cada fonte: (1) abra o link e confirme que existe e é do órgão citado; (2) confirme que o registro de exemplo existe; (3) diga se a contagem faz sentido; (4) aponte qualquer problema.",
      "REGRAS: não afirme culpa de ninguém. Alerta é sinal para revisão, não prova. Se não conseguir abrir um link, diga que não conseguiu verificar, sem supor o resultado.",
      "Gerado em: " + (stats.generated_at || ""), ""
    ];
    fontes.forEach(function (f, i) {
      linhas.push((i + 1) + ". " + f.name + " — " + (f.publisher || "órgão não informado"));
      linhas.push("   Registros no NEXO: " + f.evidences);
      if (fonteUrl(f.base_url)) linhas.push("   Site oficial: " + f.base_url);
      if (f.example && fonteUrl(f.example.url)) {
        linhas.push("   Exemplo: " + f.example.url);
        linhas.push("   Coletado em: " + f.example.collected_at + " | SHA-256 do registro: " + f.example.sha256);
      }
    });
    return linhas.join("\n");
  }

  function renderGerencial(stats) {
    var raiz = document.getElementById("ger-resumo");
    var conf = document.getElementById("ger-confianca");
    if (!raiz || !conf || !stats) return;

    var sev = {};
    ((stats.alerts && stats.alerts.by_severity) || []).forEach(function (r) { sev[r.label] = r.value; });
    var totalAlertas = Object.keys(sev).reduce(function (s, k) { return s + sev[k]; }, 0);
    var altos = (sev["Alta"] || 0) + (sev["Média"] || 0);
    var fontes = stats.sources_overview || [];
    var ativas = fontes.filter(function (f) { return f.evidences > 0; });
    var registros = fontes.reduce(function (s, f) { return s + f.evidences; }, 0);
    var cob = stats.spending && stats.spending.public_spending_coverage;

    raiz.textContent = "";
    var lista = el("ul", "ger-lista");
    [
      "O NEXO guarda " + n(registros) + " registros de " + n(ativas.length) + " fontes oficiais que já trouxeram dados (de " + n(fontes.length) + " cadastradas).",
      totalAlertas
        ? "Há " + n(totalAlertas) + " alertas. " + (altos ? n(altos) + " são de prioridade média ou alta e merecem conferência primeiro." : "Todos são informativos: descrevem um padrão nos dados (por exemplo, vários contratos do mesmo fornecedor com o mesmo órgão) e não indicam irregularidade.")
        : "Não há alertas no momento.",
      cob && cob.percent < 50
        ? "Atenção: os gastos da cota parlamentar cobrem só " + cob.percent + "% dos deputados. Por isso o ranking de partidos está desativado."
        : "Os gastos por partido estão liberados para consulta."
    ].forEach(function (t) { lista.appendChild(el("li", "", t)); });
    raiz.appendChild(lista);
    raiz.appendChild(el("p", "ger-aviso", "Alerta é sinal para revisão humana, não prova. Vale a presunção de inocência."));

    conf.textContent = "";
    fontes.forEach(function (f) {
      var nv = nivel(f, cob);
      var card = el("article", "ger-fonte");
      card.appendChild(el("span", "ger-pill " + nv.cls, nv.txt));
      card.appendChild(el("strong", "", f.name.replace(/^[^—]+— /, "")));
      card.appendChild(el("small", "", n(f.evidences) + " registros"));
      card.appendChild(el("p", "", nv.nota));
      var rastro = el("p", "ger-rastro");
      [["Site oficial", f.base_url], ["Exemplo de registro", f.example && f.example.url]].forEach(function (par) {
        var href = fonteUrl(par[1]);
        if (!href) return;
        var a = el("a", "", par[0] + " ↗"); a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
        rastro.appendChild(a);
      });
      if (f.example && f.example.sha256) rastro.appendChild(el("code", "ger-hash", "SHA-256 " + f.example.sha256.slice(0, 12) + "…"));
      card.appendChild(rastro);
      conf.appendChild(card);
    });
    var barra = document.getElementById("ger-verificar");
    if (barra) {
      barra.textContent = "";
      var b = el("button", "secondary-button", "Copiar pacote de verificação para outra IA");
      b.type = "button";
      var msg = el("span", "ger-verificar-msg", "");
      b.addEventListener("click", function () {
        var texto = pacoteVerificacao(stats);
        var fim = function (ok) { msg.textContent = ok ? "Copiado. Cole em outra IA." : "Não consegui copiar; selecione o texto abaixo."; if (!ok) { var t = el("textarea", "ger-pacote"); t.value = texto; t.readOnly = true; t.rows = 10; barra.appendChild(t); t.select(); } };
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(texto).then(function () { fim(true); }, function () { fim(false); }); else fim(false);
      });
      barra.appendChild(b); barra.appendChild(msg);
    }
    var dt = document.getElementById("ger-data");
    if (dt) dt.textContent = stats.generated_at ? "Atualizado " + new Date(stats.generated_at).toLocaleString("pt-BR") : "Atualizado agora";
  }

  /* ---------- 3. notícias de investigação ---------- */
  function fonteUrl(u) {
    try { var x = new URL(u); return x.protocol === "https:" && /\.(gov|leg|jus|mp)\.br$/i.test(x.hostname) || (x.protocol === "http:" && /(^|\.)camara\.leg\.br$/i.test(x.hostname)) ? x.href : ""; } catch (e) { return ""; }
  }
  function seguroUrl(u) { return typeof u === "string" && /^https:\/\/(www\.)?(gov\.br|[a-z0-9.-]+\.gov\.br|[a-z0-9.-]+\.mp\.br)\//i.test(u); }

  function abrirBusca(dataset, termo) {
    var botaoUsuario = document.getElementById("user-button");
    if (botaoUsuario && botaoUsuario.dataset.authenticated !== "true") { botaoUsuario.click(); return; }
    garantirPoder();
    var sel = document.getElementById("dataset-select"), campo = document.getElementById("explorer-search"), form = document.getElementById("explorer-search-form");
    if (!sel || !campo || !form) return;
    sel.value = dataset; campo.value = termo;
    if (form.requestSubmit) form.requestSubmit(); else form.dispatchEvent(new Event("submit", { cancelable: true }));
    document.getElementById("base-dados").scrollIntoView({ block: "start" });
  }

  function renderNoticias(dados) {
    var lista = document.getElementById("noticias-lista");
    var crit = document.getElementById("noticias-criterio");
    if (!lista) return;
    if (crit) crit.textContent = dados.criterio || "";
    lista.textContent = "";
    (dados.itens || []).slice().sort(function (a, b) { return a.data < b.data ? 1 : -1; }).forEach(function (it) {
      var card = el("article", "noticia");
      var topo = el("div", "noticia-topo");
      topo.appendChild(el("span", "noticia-tipo", it.tipo));
      topo.appendChild(el("span", "noticia-data", new Date(it.data + "T12:00:00").toLocaleDateString("pt-BR")));
      card.appendChild(topo);
      card.appendChild(el("h3", "ajuda-ignorar", it.titulo));
      card.appendChild(el("p", "noticia-meta", it.fonte + " · " + it.local));
      card.appendChild(el("p", "noticia-resumo", it.resumo));
      var v = ((dados.__validacao || {}).itens || {})[it.id];
      var quando = (dados.__validacao || {}).validado_em;
      var selo = v ? (v.ok ? el("p", "noticia-selo ok", "Fonte conferida pelo sistema em " + new Date(quando).toLocaleDateString("pt-BR"))
                           : el("p", "noticia-selo falha", "Não foi possível conferir esta fonte agora: " + v.motivo + ". Leia a fonte oficial antes de confiar."))
                   : el("p", "noticia-selo espera", "Aguardando a conferência automática da fonte.");
      card.appendChild(selo);
      var acoes = el("div", "noticia-acoes");
      if (seguroUrl(it.url)) {
        var a = el("a", "noticia-fonte", "Ler na fonte oficial ↗");
        a.href = it.url; a.target = "_blank"; a.rel = "noopener noreferrer";
        acoes.appendChild(a);
      }
      (it.busca || []).forEach(function (b) {
        var bt = el("button", "secondary-button noticia-busca", "Procurar no NEXO: " + b.rotulo);
        bt.type = "button";
        bt.addEventListener("click", function () { abrirBusca(b.dataset, b.termo); });
        acoes.appendChild(bt);
      });
      card.appendChild(acoes);
      lista.appendChild(card);
    });
  }

  function carregarNoticias() {
    var validacao = { itens: {} };
    fetch("./noticias-validacao.json?v=" + Date.now()).then(function (r) { return r.ok ? r.json() : validacao; }).catch(function () { return validacao; })
      .then(function (v) { validacao = v || validacao; return fetch("./noticias.json", { headers: { Accept: "application/json" } }); })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { d.__validacao = validacao; renderNoticias(d); })
      .catch(function () {
        var l = document.getElementById("noticias-lista");
        if (l) l.textContent = "Não foi possível carregar as notícias agora.";
      });
  }

  /* ---------- início ---------- */
  function iniciar() {
    marcar();
    criarBarra();
    window.addEventListener("hashchange", rota);
    rota();
    carregarNoticias();
    if (typeof window.renderStats === "function") {
      var original = window.renderStats;
      window.renderStats = function (stats) {
        original(stats);
        try { renderGerencial(stats); } catch (e) { /* o resumo é extra: nunca derruba o painel */ }
      };
    }
    document.addEventListener("click", function (e) {
      var t = e.target.closest && e.target.closest("[data-tour-iniciar]");
      if (t && window.NexoTour) { e.preventDefault(); window.NexoTour.iniciar(); }
    });
  }

  window.NexoModulos = { mostrar: mostrar, grupos: GRUPOS, renderGerencial: renderGerencial, atual: function () { return atual; } };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar);
  else iniciar();
})();
