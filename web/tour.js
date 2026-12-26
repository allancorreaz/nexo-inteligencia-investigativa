/* NEXO — tour guiado simples: destaca uma parte da tela por vez, com explicação em linguagem comum. */
(function () {
  "use strict";
  var PASSOS = [
    { grupo: "gerencial", alvo: ".hero", t: "Bem-vindo ao NEXO", d: "O NEXO junta dados públicos oficiais para mostrar sinais que merecem uma conferência humana. Sinal não é prova de nada." },
    { grupo: "gerencial", alvo: "#menu-button, .sidebar", t: "Menu de módulos", d: "Cada item do menu abre um módulo separado: alertas, gráficos, pessoas e poder, dinheiro público, notícias. No celular, toque no ícone de menu." },
    { grupo: "gerencial", alvo: ".metrics", t: "Os quatro números", d: "Fontes que alimentam o sistema, registros guardados, entidades (pessoas, empresas, órgãos) e alertas. Toque no “?” de cada um para entender." },
    { grupo: "gerencial", alvo: "#resumo-gerencial", t: "Resumo gerencial", d: "Aqui está a visão geral e um semáforo de confiança por fonte, com link para o site oficial e um registro de exemplo. O botão “Copiar pacote de verificação” gera um texto para outra IA conferir as fontes." },
    { grupo: "alertas", alvo: "#alertas", t: "Alertas", d: "Cada alerta descreve um padrão nos dados, por exemplo um fornecedor com muitos contratos no mesmo órgão. Abra um para ver as limitações e, em “De onde vem este alerta”, os registros de origem com link direto para a fonte oficial." },
    { grupo: "graficos", alvo: "#graficos", t: "Gráficos", d: "Mostram como os alertas se distribuem por gravidade, fonte, cidade e partido. Valem só para o que foi coletado." },
    { grupo: "dinheiro", alvo: "#gastos", t: "Dinheiro público", d: "Gastos da cota parlamentar. Se a cobertura for pequena, o painel avisa e esconde o ranking de partidos para não enganar." },
    { grupo: "poder", alvo: "#base-dados", t: "Base de dados", d: "Pesquise pessoas, empresas, contratos e evidências. Cada registro tem fonte oficial, data de coleta e SHA-256." },
    { grupo: "casos", alvo: "#investigacoes", t: "Casos", d: "Reúna alertas e evidências em um caso para a revisão humana. Nada aqui declara culpa." },
    { grupo: "noticias", alvo: "#noticias", t: "Notícias de investigação", d: "Operações divulgadas por órgãos oficiais, com atalho para procurar os mesmos termos aqui. Pode ou não haver relação." },
    { grupo: "sobre", alvo: "#autor", t: "Sobre e autor", d: "Aqui estão a explicação do projeto, seus limites e quem o desenvolveu." },
    { grupo: "gerencial", alvo: ".ajuda-btn", t: "Botão “?”", d: "Em qualquer título, card ou gráfico existe um “?” que explica o que é, como ler e o que cuidar." }
  ];
  var i = 0, ativo = false, sombra, caixa, ultimoFoco;

  function el(t, c) { var e = document.createElement(t); if (c) e.className = c; return e; }
  function montar() {
    sombra = el("div", "tour-sombra"); caixa = el("div", "tour-caixa");
    caixa.setAttribute("role", "dialog"); caixa.setAttribute("aria-modal", "true"); caixa.setAttribute("aria-labelledby", "tour-t");
    caixa.innerHTML = '<p class="tour-n" id="tour-n"></p><h3 id="tour-t"></h3><p id="tour-d"></p>' +
      '<div class="tour-bt"><button type="button" data-a="sair">Sair</button><span></span><button type="button" data-a="ant">Voltar</button><button type="button" data-a="prox" class="tour-prox">Próximo</button></div>';
    caixa.addEventListener("click", function (e) {
      var a = e.target.getAttribute && e.target.getAttribute("data-a");
      if (a === "sair") fim(); else if (a === "ant") ir(i - 1); else if (a === "prox") ir(i + 1);
    });
    document.body.appendChild(sombra); document.body.appendChild(caixa);
  }
  function achar(sel) {
    var lista = document.querySelectorAll(sel);
    for (var k = 0; k < lista.length; k++) { var r = lista[k].getBoundingClientRect(); if (r.width > 0 && r.height > 0 && !lista[k].closest("[hidden]")) return lista[k]; }
    return null;
  }
  function ir(n) {
    if (n < 0) n = 0;
    if (n >= PASSOS.length) { fim(); return; }
    i = n; var p = PASSOS[n];
    if (window.NexoModulos && window.NexoModulos.atual() !== p.grupo) window.NexoModulos.mostrar(p.grupo, "");
    document.getElementById("tour-n").textContent = "Passo " + (n + 1) + " de " + PASSOS.length;
    document.getElementById("tour-t").textContent = p.t;
    document.getElementById("tour-d").textContent = p.d;
    caixa.querySelector('[data-a="prox"]').textContent = n === PASSOS.length - 1 ? "Concluir" : "Próximo";
    caixa.querySelector('[data-a="ant"]').disabled = n === 0;
    var alvo = achar(p.alvo);
    document.querySelectorAll(".tour-alvo").forEach(function (x) { x.classList.remove("tour-alvo"); });
    if (alvo) { alvo.classList.add("tour-alvo"); alvo.scrollIntoView({ block: "start", behavior: "instant" }); }
    caixa.querySelector('[data-a="prox"]').focus({ preventScroll: true });
  }
  function fim() {
    ativo = false;
    document.querySelectorAll(".tour-alvo").forEach(function (x) { x.classList.remove("tour-alvo"); });
    if (sombra) sombra.remove(); if (caixa) caixa.remove(); sombra = caixa = null;
    document.removeEventListener("keydown", tecla, true);
    if (ultimoFoco && ultimoFoco.focus) ultimoFoco.focus();
  }
  function tecla(e) {
    if (e.key === "Escape") { e.preventDefault(); fim(); }
    else if (e.key === "ArrowRight") { e.preventDefault(); ir(i + 1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); ir(i - 1); }
  }
  function iniciar() {
    if (ativo) return; ativo = true; ultimoFoco = document.activeElement;
    document.body.classList.remove("nav-open");
    montar(); document.addEventListener("keydown", tecla, true); ir(0);
  }
  window.NexoTour = { iniciar: iniciar, fechar: fim };
})();
