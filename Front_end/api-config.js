(function configurarApi() {
  const hostLocal = ["localhost", "127.0.0.1"].includes(window.location.hostname);
  const apiConfigurada = window.AGROGENIUS_API_URL;
  const origemApi = apiConfigurada || (hostLocal || window.location.protocol === "file:" ? "http://localhost:5000" : window.location.origin);
  window.AGROGENIUS_API_BASE = origemApi.replace(/\/$/, "");
})();
