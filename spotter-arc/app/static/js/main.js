// Einstieg: Bereiche verdrahten und Daten laden
import { $, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { initTheme } from "./theme.js";
import { initTable, renderTable } from "./table.js";
import { initAdmin, renderAdmin } from "./admin.js";
import { closeDetail, initDetail, openTender } from "./detail.js";

function showError(err) {
  $("list-msg").hidden = false;
  $("list-msg").innerHTML = errorHtml(err.message);
}

initTheme();
initTable(openTender);
initDetail();
initAdmin();

function showView() {
  const admin = location.hash === "#admin";
  $("view-admin").hidden = !admin;
  $("view-tenders").hidden = admin;
  document.querySelectorAll(".nav a").forEach((a) => {
    if ((a.hash === "#admin") === admin) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
}
addEventListener("hashchange", () => { closeDetail(); showView(); scrollTo(0, 0); });
showView();

$("remove-examples").addEventListener("click", async () => {
  try {
    await api.removeExamples();
    state.tenders = state.tenders.filter((t) => !t.example);
    if (state.tenders.some((t) => t.id === state.selectedId)) renderTable(); else closeDetail();
  } catch (err) { showError(err); }
});

try {
  const [health, tenders, fields, users] = await Promise.all([api.health(), api.list(), api.listFields(), api.listUsers()]);
  $("version").textContent = `v${health.version}${health.build ? ` · ${health.build}` : ""}`;
  Object.assign(state, { tenders, fields, users });
  renderAdmin();
  renderTable();
} catch (err) { showError(err); }
