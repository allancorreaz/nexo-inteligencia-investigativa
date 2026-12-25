/* NEXO — ajuda "?" em linguagem simples.
 * Coloca um botão "?" ao lado de cada título/indicador conhecido.
 * Para adicionar ajuda a qualquer elemento novo: data-ajuda="chave" (ou use o texto do título).
 * Os textos explicam o que o dado é, como ler e o que NÃO concluir. */
(function () {
  "use strict";

  var AVISO = "Alerta é um sinal para uma pessoa revisar. Não é prova de irregularidade, e vale a presunção de inocência.";

  var AJUDA = {
    /* ---------- indicadores do topo ---------- */
    "fontes cadastradas": {
      o: "Quantos sites oficiais (como Portal da Transparência, PNCP, TSE e Câmara) o NEXO sabe consultar.",
      c: "“Ativas” são as que já trouxeram dados. As outras estão cadastradas, mas ainda não coletaram nada.",
      n: "Fonte ativa não significa que o site oficial está no ar agora."
    },
    "registros preservados": {
      o: "Quantas “páginas de prova” o NEXO guardou: cada registro é uma cópia do dado oficial, com a data em que foi coletado.",
      c: "Cada registro tem um código (SHA-256) que muda se o conteúdo for alterado. Assim dá para conferir que nada foi mexido.",
      n: "É a quantidade de registros guardados, não de pessoas nem de casos."
    },
    "entidades relacionadas": {
      o: "Pessoas, empresas e órgãos públicos que aparecem nos registros coletados.",
      c: "Uma entidade pode aparecer em vários registros. Clique em “Entidades” no menu para ver a lista.",
      n: "Estar na lista não indica nada de errado: a maioria é só um fornecedor ou um órgão que aparece num documento público."
    },
    "alertas para revisao": {
      o: "Quantos sinais automáticos o NEXO encontrou que merecem uma conferência humana.",
      c: "Comece pelos de prioridade mais alta. Cada alerta mostra de onde veio e qual evidência o gerou.",
      n: AVISO
    },

    /* ---------- seções ---------- */
    "como investigar no nexo": {
      o: "Um roteiro curto de 4 passos para usar o painel.",
      c: "Siga a ordem: alertas, evidência, entidade e grafo, e por fim abrir um caso.",
      n: "Sem evidência, não há conclusão."
    },
    "modulos por poder e esfera": {
      o: "Atalhos que separam os dados por quem exerce o poder: Executivo, Legislativo, Judiciário, Estados, Municípios e Partidos.",
      c: "Cada botão abre a lista de cargos ou entidades daquele grupo, já filtrada.",
      n: "Lista vazia quer dizer que aquela fonte ainda não foi coletada, não que não existem pessoas. Aparecer num módulo não indica irregularidade."
    },
    "alertas recentes": {
      o: "Sinais automáticos criados por regras simples sobre os dados coletados (por exemplo, um contrato que merece conferência).",
      c: "Os botões Todos / Alta / Média / Baixa filtram por prioridade. Toque num alerta para ver a evidência e a fonte.",
      n: AVISO
    },
    "saude das fontes": {
      o: "Mostra quais fontes oficiais já trouxeram dados para o NEXO.",
      c: "Verde: coletando. Cinza: cadastrada, mas ainda sem coleta.",
      n: "É o cadastro do NEXO, não a disponibilidade do site oficial em tempo real."
    },
    "graficos onde estao os casos interessantes": {
      o: "Gráficos de barras que resumem os alertas e os casos por prioridade, fonte, cidade e partido.",
      c: "Barra maior significa mais alertas ali. Cidade e partido só aparecem quando esse dado foi coletado.",
      n: "Mais alertas não quer dizer “mais corrupção”: pode ser só uma fonte com mais dados coletados."
    },
    "gastos por partido quanto subiu": {
      o: "Soma dos gastos por partido em dois tipos: gastos de campanha (TSE) e gastos da cota parlamentar dos deputados (Câmara).",
      c: "Compare só o que veio da mesma fonte e do mesmo ano.",
      n: "A cota é coletada só de uma amostra de deputados e o ano pode estar incompleto. Por isso este ranking NÃO mostra quem gastou mais ou menos de verdade. Nada aqui é estimado."
    },
    "o que esta sendo aprovado na camara": {
      o: "Projetos da Câmara dos Deputados explicados em linguagem simples: o que é, o que muda e qual é o próximo passo.",
      c: "A explicação usa só o tipo, a ementa e a situação oficiais do projeto, sem opinião.",
      n: "É um resumo para entender. O texto oficial do projeto é o que vale."
    },
    "relacoes documentadas": {
      o: "Ligações entre entidades que aparecem num documento oficial (por exemplo, uma empresa e o órgão que a contratou).",
      c: "Cada ligação tem uma fonte. Abra a evidência para conferir no documento original.",
      n: "Estar ligado a alguém num documento não é prova de que algo errado aconteceu."
    },
    "ultimas evidencias": {
      o: "Os registros guardados mais recentes, cada um com fonte oficial, data da coleta e código SHA-256.",
      c: "O SHA-256 identifica o conteúdo exato guardado. Se alguém mudar o conteúdo, o código muda.",
      n: "O código garante que o registro não foi alterado, mas não prova, sozinho, que o conteúdo é verdadeiro."
    },
    "explorar base de dados": {
      o: "Uma busca livre em toda a base: entidades, cargos, relacionamentos, fontes, evidências, coletas e alertas.",
      c: "Escolha a coleção, digite um nome, empresa, órgão ou contrato e toque em Pesquisar.",
      n: "A busca por nome pode trazer pessoas diferentes com o mesmo nome (homônimos). Confira sempre a fonte."
    },
    "investigacoes": {
      o: "Seus casos de trabalho: onde você anota a hipótese, o que confirmou e o que descartou.",
      c: "Abra um caso a partir de um alerta e registre cada revisão com justificativa.",
      n: "Um caso aberto não é acusação. É um caderno de anotações para você."
    },
    "assistente investigativo ollama local": {
      o: "Um assistente de IA que roda no seu computador e resume o que já está documentado.",
      c: "Ele só funciona com o Ollama ligado no seu notebook.",
      n: "No site hospedado ele fica indisponível. As respostas são um resumo para você revisar e não são prova."
    },

    /* ---------- gráficos ---------- */
    "alertas por prioridade": {
      o: "Quantos alertas existem em cada nível: alta, média, baixa ou informativa.",
      c: "Prioridade alta pede conferência primeiro. “Informativa” é só um registro para ficar de olho.",
      n: AVISO
    },
    "alertas por fonte": {
      o: "De qual site oficial vieram os alertas.",
      c: "Barra maior: aquela fonte gerou mais alertas.",
      n: "Uma fonte com muitos alertas pode só ter mais dados coletados."
    },
    "alertas por cidade": {
      o: "Em quais cidades estão as entidades dos alertas.",
      c: "Só conta quando o município da entidade foi coletado.",
      n: "Se estiver vazio, é porque a cidade não foi coletada, não porque não há alertas."
    },
    "alertas por partido": {
      o: "A qual partido pertence o cargo ligado ao alerta.",
      c: "Só conta quando o partido do cargo foi coletado.",
      n: "Poucos alertas por partido podem refletir pouco dado coletado, não comportamento do partido."
    },
    "casos por cidade": {
      o: "Quantos dos seus casos de investigação envolvem cada cidade.",
      c: "Só aparece depois de você abrir casos com entidades que têm município.",
      n: "Caso aberto não é acusação."
    },
    "casos por partido": {
      o: "Quantos dos seus casos envolvem cada partido.",
      c: "Só aparece depois de abrir casos com cargos que têm partido.",
      n: "Caso aberto não é acusação."
    },
    "gastos de eleicao por partido ano": {
      o: "Quanto cada partido declarou gastar em campanha, segundo a prestação de contas entregue ao TSE.",
      c: "Os valores são os declarados pelos próprios partidos à Justiça Eleitoral, por ano de eleição.",
      n: "Se estiver vazio, a prestação de contas do TSE ainda não foi importada. Nada é estimado."
    },
    "gastos publicos cota por partido ano": {
      o: "Quanto os deputados de cada partido gastaram da cota parlamentar (verba para despesas do mandato, como passagens e escritório).",
      c: "Cada valor soma as despesas coletadas dos deputados daquele partido naquele ano.",
      n: "É uma amostra de deputados e o ano pode estar incompleto. Não use para dizer qual partido gastou mais ou menos."
    },

    /* ---------- módulos por poder ---------- */
    "executivo federal": { o: "Presidente, vice, ministros, gabinetes e equipes do governo federal.", c: "Use os botões para filtrar a lista.", n: "Estar na lista não indica irregularidade." },
    "legislativo federal": { o: "Deputados federais, senadores e presidentes das duas Casas.", c: "Use os botões para ver só deputados ou só senadores.", n: "Estar na lista não indica irregularidade." },
    "judiciario e stf": { o: "Ministros do STF e presidentes de tribunais.", c: "Use os botões para filtrar.", n: "Estar na lista não indica irregularidade." },
    "estados": { o: "Governadores, vices, secretários e deputados estaduais.", c: "Use os botões para filtrar.", n: "Estar na lista não indica irregularidade." },
    "municipios": { o: "Prefeitos, vices e vereadores.", c: "Use os botões para filtrar. A cobertura depende do que já foi coletado.", n: "Estar na lista não indica irregularidade." },
    "partidos": { o: "Os partidos políticos e seus dirigentes.", c: "Use os botões para ver os partidos ou os dirigentes.", n: "Estar na lista não indica irregularidade." },
    "casos e investigacoes": {
      o: "Alertas de prioridade alta, empresas sancionadas e os seus próprios casos.",
      c: "Cada caso mostra status, órgão, fonte e data.",
      n: "Sanção administrativa não é condenação criminal. Investigação não é condenação."
    },
    "empresas e contratos": { o: "Fornecedores, sócios e contratos públicos.", c: "Use os botões para ver empresas ou contratos.", n: "Ter contrato público é normal. Só um conjunto de fatos conferidos numa fonte oficial pode levantar dúvida." }
  };

  var GENERICA = {
    o: "Esta área mostra dados coletados de fontes oficiais.",
    c: "Toque nos itens para abrir a evidência e conferir a fonte.",
    n: AVISO
  };

  function norm(s) {
    return (s || "")
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  }

  var pop, scrim, lastFocus;

  function ensurePop() {
    if (pop) return;
    scrim = document.createElement("div");
    scrim.className = "ajuda-scrim";
    scrim.hidden = true;
    pop = document.createElement("div");
    pop.className = "ajuda-pop";
    pop.setAttribute("role", "dialog");
    pop.setAttribute("aria-modal", "true");
    pop.setAttribute("aria-labelledby", "ajuda-titulo");
    pop.hidden = true;
    pop.innerHTML =
      '<div class="ajuda-head"><span class="ajuda-kicker">EXPLICAÇÃO SIMPLES</span>' +
      '<button type="button" class="ajuda-fechar" aria-label="Fechar explicação">×</button></div>' +
      '<h2 id="ajuda-titulo"></h2>' +
      '<dl class="ajuda-corpo"></dl>';
    document.body.appendChild(scrim);
    document.body.appendChild(pop);
    scrim.addEventListener("click", fechar);
    pop.querySelector(".ajuda-fechar").addEventListener("click", fechar);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !pop.hidden) { e.stopPropagation(); fechar(); }
    }, true);
  }

  function linha(dl, rotulo, texto, cls) {
    var dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = rotulo; dd.textContent = texto;
    if (cls) { dt.className = cls; dd.className = cls; }
    dl.appendChild(dt); dl.appendChild(dd);
  }

  function abrir(titulo, item, origem) {
    ensurePop();
    lastFocus = origem;
    pop.querySelector("#ajuda-titulo").textContent = titulo;
    var dl = pop.querySelector(".ajuda-corpo");
    dl.textContent = "";
    linha(dl, "O que é", item.o);
    linha(dl, "Como ler", item.c);
    linha(dl, "Cuidado", item.n, "ajuda-cuidado");
    scrim.hidden = false;
    pop.hidden = false;
    document.body.classList.add("ajuda-aberta");
    pop.querySelector(".ajuda-fechar").focus();
  }

  function fechar() {
    if (!pop) return;
    pop.hidden = true;
    scrim.hidden = true;
    document.body.classList.remove("ajuda-aberta");
    if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
  }

  function botao(titulo, item) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "ajuda-btn";
    b.textContent = "?";
    b.setAttribute("aria-label", "Explicar em linguagem simples: " + titulo);
    b.title = "O que é isto?";
    b.addEventListener("click", function (e) {
      e.preventDefault(); e.stopPropagation();
      abrir(titulo, item, b);
    });
    return b;
  }

  function anexar(alvo) {
    if (!alvo || alvo.getAttribute("data-ajuda-ok")) return;
    var chave = alvo.getAttribute("data-ajuda") || alvo.textContent;
    var titulo = (alvo.textContent || "").replace(/\s+/g, " ").trim();
    if (!titulo) return;
    var item = AJUDA[norm(chave)];
    if (!item) {
      if (alvo.matches(".metric-top > span:first-child") || alvo.tagName === "H3" || alvo.tagName === "H2") item = GENERICA;
      else return;
    }
    alvo.setAttribute("data-ajuda-ok", "1");
    alvo.appendChild(botao(titulo, item));
  }

  var SELETOR =
    "main h2:not(.ajuda-ignorar), main h3:not(.ajuda-ignorar), main .metric-top > span:first-child, main [data-ajuda]";

  function varrer(raiz) {
    (raiz || document).querySelectorAll(SELETOR).forEach(function (el) {
      if (el.closest("dialog, .ajuda-pop")) return;
      anexar(el);
    });
  }

  function iniciar() {
    varrer(document);
    var pendente = false;
    new MutationObserver(function () {
      if (pendente) return;
      pendente = true;
      requestAnimationFrame(function () { pendente = false; varrer(document); });
    }).observe(document.body, { childList: true, subtree: true });
  }

  window.NexoAjuda = { abrir: abrir, fechar: fechar, textos: AJUDA };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar);
  else iniciar();
})();
