const filters = [...document.querySelectorAll(".filter")];
const alerts = [...document.querySelectorAll(".alert-row")];
const emptyState = document.querySelector("#empty-state");

filters.forEach((filter) => {
  filter.addEventListener("click", () => {
    filters.forEach((item) => item.classList.remove("active"));
    filter.classList.add("active");
    const selected = filter.dataset.filter;
    let visible = 0;
    alerts.forEach((alert) => {
      const show = selected === "todos" || alert.dataset.priority === selected;
      alert.hidden = !show;
      if (show) visible += 1;
    });
    emptyState.hidden = visible !== 0;
  });
});

document.querySelector("#dismiss-notice").addEventListener("click", () => {
  document.querySelector(".notice").remove();
});

document.querySelector("#refresh-sources").addEventListener("click", (event) => {
  const button = event.currentTarget;
  button.textContent = "✓";
  button.title = "Os conectores reais ainda não foram configurados";
  window.setTimeout(() => { button.textContent = "↻"; }, 1400);
});

document.querySelector("#show-all").addEventListener("click", () => {
  filters[0].click();
  document.querySelector("#alert-list").scrollIntoView({ behavior: "smooth", block: "center" });
});

document.querySelector("#evidence-info").addEventListener("click", () => {
  window.alert("No NEXO, cada evidência deverá manter origem, data de coleta, hash SHA-256, versão do conector e histórico de transformações. Os itens exibidos nesta demonstração são fictícios.");
});

document.querySelectorAll(".open-alert").forEach((button) => {
  button.addEventListener("click", () => {
    const title = button.closest(".alert-row").querySelector(".alert-main strong").textContent;
    window.alert(title + "\n\nEste é um alerta demonstrativo. Na versão funcional, esta ação abrirá as evidências, a regra analítica, as limitações e as opções de revisão humana.");
  });
});

document.querySelectorAll(".nav-link").forEach((link) => {
  link.addEventListener("click", () => {
    document.querySelectorAll(".nav-link").forEach((item) => item.classList.remove("active"));
    link.classList.add("active");
  });
});
