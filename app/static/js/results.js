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

function cell(r, v, value) {
  const hit = value !== null && value !== undefined && (r.found || []).includes(v.name);
  return `<td${hit ? ' class="hit" title="Im PDF orange markiert"' : ""}>${r.values ? formatValue(value, v.type) : ""}</td>`;
}

// Mit Variablen "je Position": eine Tabellenzeile je Position, Dokumentwerte in jeder Zeile
function row(r) {
  const positions = r.rows && r.rows.length ? r.rows : [{}];
  const pages = r.page_count ? `${r.page_count} ${r.page_count === 1 ? "Seite" : "Seiten"}` : "";
  const sub = [pages, positions.length > 1 ? `${positions.length} Positionen` : ""].filter(Boolean).join(" · ");
  return positions.map((position, i) => {
    const values = { ...(r.values || {}), ...position };
    const cells = state.variables.map((v) => cell(r, v, values[v.name])).join("");
    const head = i === 0
      ? `<td class="id">${r.id}</td><td class="file"><strong>${esc(r.filename)}</strong><span class="sub">${sub}</span></td>`
      : '<td class="id"></td><td class="file"></td>';
    return `<tr class="${r.id === state.selectedId ? "selected" : ""}" data-id="${r.id}">${head}${cells}<td>${i === 0 ? statusCell(r) : ""}</td></tr>`;
  }).join("");
}

// Eigenes Antwortformat: je Dokument so viele Zeilen, wie die KI geliefert hat (z. B. Positionen)
function freeColumns(results) {
  return [...new Set(results.flatMap((r) => r.columns || []))];
}

function freeRows(r, columns) {
  const rows = r.rows && r.rows.length ? r.rows : [null];
  return rows.map((data, i) => {
    const cells = columns.map((c) => {
      const value = data ? data[c] : undefined;
      const hit = value !== null && value !== undefined && (r.found || []).includes(c);
      return `<td${hit ? ' class="hit" title="Im PDF orange markiert"' : ""}>${data ? formatValue(Array.isArray(value) ? value.join(", ") : value) : ""}</td>`;
    }).join("");
    const head = i === 0
      ? `<td class="id">${r.id}</td><td class="file"><strong>${esc(r.filename)}</strong><span class="sub">${rows.length > 1 ? `${rows.length} Zeilen` : ""}</span></td>`
      : '<td class="id"></td><td class="file"></td>';
    return `<tr class="${r.id === state.selectedId ? "selected" : ""}" data-id="${r.id}">${head}${cells}<td>${i === 0 ? statusCell(r) : ""}</td></tr>`;
  }).join("");
}

export function renderResults() {
  const { results, variables } = state;
  if (state.systemPrompt.free_format) {
    const columns = freeColumns(results);
    $("res-head").innerHTML = `<tr><th>ID</th><th>Datei</th>${columns.map((c) => `<th>${esc(c)}</th>`).join("")}<th>Status</th></tr>`;
    $("res-rows").innerHTML = results.map((r) => freeRows(r, columns)).join("");
  } else {
    $("res-head").innerHTML = `<tr><th>ID</th><th>Datei</th>${variables.map((v) => `<th>${esc(v.name)}</th>`).join("")}<th>Status</th></tr>`;
    $("res-rows").innerHTML = results.map(row).join("");
  }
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
