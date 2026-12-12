const filters = [...document.querySelectorAll(".filter")];
const alerts = [...document.querySelectorAll(".alert-row")];
const emptyState = document.querySelector("#empty-state");

// O health check é público e técnico; não indica que fontes externas estejam conectadas.
const apiStatus = document.querySelector("#api-status");
async function checkApiHealth() {
  if (!apiStatus) return;
  try {
    const response = await fetch("http://127.0.0.1:8001/api/health/", { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("HTTP " + response.status);
    const health = await response.json();
    const connected = health.application === "NEXO" && health.status === "ok" && health.database === "ok";
    apiStatus.textContent = connected ? "API e banco conectados" : "API com degradação";
    apiStatus.dataset.state = connected ? "online" : "warning";
    apiStatus.title = "API: " + health.status + " · Banco: " + health.database;
  } catch (error) {
    apiStatus.textContent = "API indisponível";
    apiStatus.dataset.state = "offline";
    apiStatus.title = "Não foi possível consultar http://127.0.0.1:8001/api/health/";
  }
}
checkApiHealth();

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

document.querySelector("#refresh-sources").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.textContent = "…";
  await checkApiHealth();
  button.textContent = "↻";
  button.title = "Verificou apenas a saúde técnica da API; fontes externas ainda não foram consultadas";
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
