// Ergebnistabelle, Leeren und Excel-Export
import { $, esc } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { setParade } from "./parade.js";
import { showPdf } from "./viewer.js";

function formatValue(value, type) {
  if (value === null || value === undefined) return '<span class="null">–</span>';
  if (type === "boolean") return value ? "Ja" : "Nein";
  if (type === "date" && /^\d{4}-\d{2}-\d{2}$/.test(value)) { const [y, m, d] = value.split("-"); return (Lang.current === "en" ? [d, m, y].join("/") : `${d}.${m}.${y}`); }
  return esc(value);
}

function statusCell(r) {
  if (r.running) return '<span class="status-run">läuft …</span>';
  if (r.error) return `<span class="status-err">${esc(r.error)}</span>`;
  return `<span class="status-ok">OK</span><span class="method-tag">${r.method === "regex" ? "Regex" : "KI"}</span>`
    + (r.note ? `<span class="status-note">${esc(r.note)}</span>` : "");
}

function cell(r, v, value) {
  const hit = value !== null && value !== undefined && (r.found || []).includes(v.name);
  return `<td${hit ? ' class="hit" title="Im PDF orange markiert"' : ""}>${r.values ? formatValue(value, v.type) : ""}</td>`;
}

// Mit Variablen "mehrfach" oder "je Position": eine Tabellenzeile je Kombination, Dokumentwerte in jeder Zeile
function row(r) {
  const positions = r.rows && r.rows.length ? r.rows : [{}];
  const pages = r.page_count ? `${r.page_count} ${r.page_count === 1 ? "Seite" : "Seiten"}` : "";
  const unit = state.variables.some((v) => v.scope === "multi") ? "Zeilen" : "Positionen";
  const sub = [pages, positions.length > 1 ? `${positions.length} ${unit}` : ""].filter(Boolean).join(" · ");
  return positions.map((position, i) => {
    const values = { ...(r.values || {}), ...position };
    const cells = state.variables.map((v) => cell(r, v, values[v.name])).join("");
    const head = i === 0
      ? `<td class="id">${r.id}</td><td class="file"><strong translate="no">${esc(r.filename)}</strong><span class="sub">${sub}</span></td>`
      : '<td class="id"></td><td class="file"></td>';
    return `<tr class="${r.id === state.selectedId ? "selected" : ""}" data-id="${r.id}">${head}${cells}<td>${i === 0 ? statusCell(r) : ""}</td></tr>`;
  }).join("");
}

export function renderResults() {
  const { results, variables } = state;
  $("res-head").innerHTML = `<tr><th>ID</th><th>Datei</th>${variables.map((v) => `<th translate="no">${esc(v.name)}</th>`).join("")}<th>Status</th></tr>`;
  $("res-rows").innerHTML = results.map(row).join("");
  $("doc-count").textContent = results.length;
  $("empty").hidden = results.length > 0;
  $("table-wrap").hidden = results.length === 0;
  $("export").disabled = !results.some((r) => !r.running);
  setParade(state.kiRunning);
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
  document.addEventListener("lang:change", renderResults);
  $("res-rows").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (tr) showPdf(state.results.find((r) => r.id === tr.dataset.id));
  });
  $("clear").addEventListener("click", clearResults);
  $("export").addEventListener("click", exportExcel);
}
