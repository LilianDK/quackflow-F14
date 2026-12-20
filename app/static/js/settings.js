// Methode (Automatisch / KI / Keine KI) und Hell/Dunkel, beides im Browser gemerkt
import { $, settings } from "./dom.js";

export function initMethod() {
  const select = $("method");
  const saved = settings.get("method");
  if (saved && [...select.options].some((o) => o.value === saved)) select.value = saved;
  select.addEventListener("change", () => settings.set("method", select.value));
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme-toggle").textContent = theme === "dark" ? "☀ Hell" : "☾ Dunkel";
}

export function initTheme() {
  applyTheme(document.documentElement.dataset.theme || "light");
  $("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    settings.set("theme", next);
    applyTheme(next);
  });
}
