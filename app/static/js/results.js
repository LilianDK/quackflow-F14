// Ergebnistabelle, Leeren und Excel-Export
import { $, esc } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { showPdf } from "./viewer.js";

function formatValue(value, type) {
  if (value === null || value === undefined) return '<span class="null">–</span>';
  if (type === "boolean") return value ? "Ja" : "Nein";
  if (type === "date" && /^\d{4}-\d{2}-\d{2}$/.test(value)) { const [y, m, d] = value.split("-"); return `${d}.${m}.${y}`; }
  return esc(value);
}

function statusCell(r) {
  if (r.running) return '<span class="status-run">läuft …</span>';
  if (r.error) return `<span class="status-err">${esc(r.error)}</span>`;
  return `<span class="status-ok">OK</span><span class="method-tag">${r.method === "regex" ? "Regex" : "KI"}</span>`
    + (r.note ? `<span class="status-note">${esc(r.note)}</span>` : "");
}

function row(r) {
  const pages = r.page_count ? `${r.page_count} ${r.page_count === 1 ? "Seite" : "Seiten"}` : "";
  const cells = state.variables.map((v) => {
    const hit = (r.found || []).includes(v.name);
    return `<td${hit ? ' class="hit" title="Im PDF orange markiert"' : ""}>${r.values ? formatValue(r.values[v.name], v.type) : ""}</td>`;
  }).join("");
  return `<tr class="${r.id === state.selectedId ? "selected" : ""}" data-id="${r.id}">`
    + `<td class="id">${r.id}</td><td class="file"><strong>${esc(r.filename)}</strong><span class="sub">${pages}</span></td>`
    + `${cells}<td>${statusCell(r)}</td></tr>`;
}

export function renderResults() {
  const { results, variables } = state;
  $("res-head").innerHTML = `<tr><th>ID</th><th>Datei</th>${variables.map((v) => `<th>${esc(v.name)}</th>`).join("")}<th>Status</th></tr>`;
  $("res-rows").innerHTML = results.map(row).join("");
  $("doc-count").textContent = results.length;
  $("empty").hidden = results.length > 0;
  $("table-wrap").hidden = results.length === 0;
  $("export").disabled = !results.some((r) => !r.running);
}

function clearResults() {
  const done = state.results.filter((r) => !r.running);
  done.forEach((r) => URL.revokeObjectURL(r.url));
  state.results = state.results.filter((r) => r.running);
  if (!state.results.some((r) => r.id === state.selectedId)) showPdf(null);
  renderResults();
}

async function exportExcel() {
  // Nur Daten schicken, die das Backend braucht (keine Dateien oder Vorschau-Links)
  const done = state.results.filter((r) => !r.running).map(({ url, found, file, running, ...rest }) => rest);
  const { blob, name } = await api.exportExcel(state.variables, done);
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  a.click();
  URL.revokeObjectURL(a.href);
}

export function initResults() {
  $("res-rows").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (tr) showPdf(state.results.find((r) => r.id === tr.dataset.id));
  });
  $("clear").addEventListener("click", clearResults);
  $("export").addEventListener("click", exportExcel);
}
