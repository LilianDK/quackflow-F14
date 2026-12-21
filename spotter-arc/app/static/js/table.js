// Tabelle mit Filter, Suche und Sortierung
import { $, esc } from "./dom.js";
import { PHASES, state, STATUS } from "./state.js";

const FILTERS = {
  aktuell: ["Aktuell", ["entdeckt", "evaluierung"]],
  entdeckt: ["Entdeckt", ["entdeckt"]],
  evaluierung: ["In Evaluierung", ["evaluierung"]],
  entschieden: ["Entschieden", ["bid", "no_bid"]],
  alle: ["Alle", Object.keys(STATUS)],
};
const COLUMNS = [["title", "Ausschreibung"], ["status", "Status"], ["phase", "Phase"], ["deadline", "Abgabefrist"],
  ["volume_eur", "Volumen"], ["owner", "Verantwortlich"], ["discovered", "Entdeckt"]];
const SOON_DAYS = 7;
const EMPTY = '<span class="null">–</span>';

const day = (iso) => { const [y, m, d] = iso.split("-").map(Number); return Date.UTC(y, m - 1, d) / 864e5; };
export function todayIso() {
  const n = new Date();
  return [n.getFullYear(), String(n.getMonth() + 1).padStart(2, "0"), String(n.getDate()).padStart(2, "0")].join("-");
}
const showDate = (iso) => iso.split("-").reverse().join(".");
const euro = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });

function remaining(days) {
  if (days < 0) return "abgelaufen";
  return days === 0 ? "heute" : days === 1 ? "morgen" : `in ${days} Tagen`;
}

function deadlineCell(t) {
  if (!t.deadline) return `<td>${EMPTY}</td>`;
  const days = day(t.deadline) - day(todayIso());
  const open = t.status !== "no_bid";
  const soon = open && days >= 0 && days <= SOON_DAYS;
  return `<td class="nowrap${soon ? " soon" : ""}">${showDate(t.deadline)}${open ? `<span class="sub">${remaining(days)}</span>` : ""}</td>`;
}

function sorted(list) {
  const { key, dir } = state.sort;
  const rank = { status: Object.keys(STATUS), phase: Object.keys(PHASES) }[key];
  const value = (t) => rank ? rank.indexOf(t[key]) : key in t ? t[key] : t.custom[key];
  const missing = (v) => v === undefined || v === null || v === "";
  return [...list].sort((a, b) => {
    const x = value(a), y = value(b);
    if (missing(x) || missing(y)) return missing(x) - missing(y);   // leere Werte immer unten
    return dir * (typeof x === "string" ? x.localeCompare(y, "de") : x - y);
  });
}

function matches(t) {
  const q = state.search.trim().toLowerCase();
  return !q || [t.title, t.client, t.source, t.owner, t.notes, PHASES[t.phase], ...Object.values(t.custom)].some((s) => String(s).toLowerCase().includes(q));
}

const tableFields = () => state.fields.filter((f) => f.in_table);

function customCell(f, value) {
  if (value === undefined || value === null) return `<td>${EMPTY}</td>`;
  if (f.type === "boolean") return `<td>${value ? "Ja" : "Nein"}</td>`;
  if (f.type === "number") return `<td class="nowrap num">${value.toLocaleString("de-DE")}</td>`;
  if (f.type === "date") return `<td class="nowrap">${showDate(value)}</td>`;
  return `<td>${esc(value)}</td>`;
}

// Vier Striche, gefüllt bis zur aktuellen Phase
function phaseCell(phase) {
  const reached = Object.keys(PHASES).indexOf(phase);
  const bars = Object.keys(PHASES).map((_, i) => `<i${i <= reached ? ' class="on"' : ""}></i>`).join("");
  return `<td class="nowrap">${PHASES[phase]}<span class="phase" aria-hidden="true">${bars}</span></td>`;
}

function row(t) {
  return `<tr data-id="${esc(t.id)}" class="${t.id === state.selectedId ? "selected" : ""}">
    <td class="title"><button type="button">${esc(t.title)}</button>${t.example ? ' <span class="tag">Beispiel</span>' : ""}
      <span class="sub">${esc(t.client)}</span></td>
    <td><span class="state ${t.status}">${STATUS[t.status]}</span></td>
    ${phaseCell(t.phase)}
    ${deadlineCell(t)}
    <td class="nowrap num">${t.volume_eur === null ? EMPTY : euro.format(t.volume_eur)}</td>
    <td>${esc(t.owner) || EMPTY}</td>
    <td class="nowrap">${showDate(t.discovered)}</td>${tableFields().map((f) => customCell(f, t.custom[f.id])).join("")}</tr>`;
}

export function renderTable() {
  const found = state.tenders.filter(matches);
  const count = (statuses) => found.filter((t) => statuses.includes(t.status)).length;
  $("filters").innerHTML = Object.entries(FILTERS).map(([key, [label, statuses]]) =>
    `<button type="button" data-filter="${key}" aria-pressed="${key === state.filter}">${label} ${count(statuses)}</button>`).join("");
  const columns = [...COLUMNS, ...tableFields().map((f) => [f.id, f.name])];
  if (!columns.some(([key]) => key === state.sort.key)) state.sort = { key: "deadline", dir: 1 };   // Feld wurde entfernt
  $("head").innerHTML = columns.map(([key, label]) => {
    const active = state.sort.key === key;
    const up = state.sort.dir === 1;
    return `<th scope="col"${active ? ` aria-sort="${up ? "ascending" : "descending"}"` : ""}>`
      + `<button type="button" data-sort="${key}">${esc(label)}${active ? (up ? " ↑" : " ↓") : ""}</button></th>`;
  }).join("");
  const visible = sorted(found.filter((t) => FILTERS[state.filter][1].includes(t.status)));
  $("rows").innerHTML = visible.map(row).join("");
  $("empty").hidden = visible.length > 0;
  $("empty").textContent = state.tenders.length ? "Keine Ausschreibung passt zu Filter und Suche." : "Noch keine Ausschreibungen eingetragen.";
  $("example-note").hidden = !state.tenders.some((t) => t.example);
}

export function initTable(onSelect) {
  $("filters").addEventListener("click", (e) => {
    const key = e.target.closest("[data-filter]")?.dataset.filter;
    if (!key) return;
    state.filter = key;
    renderTable();
    $("filters").querySelector(`[data-filter="${key}"]`).focus();
  });
  $("head").addEventListener("click", (e) => {
    const key = e.target.closest("[data-sort]")?.dataset.sort;
    if (!key) return;
    state.sort = { key, dir: state.sort.key === key ? -state.sort.dir : 1 };
    renderTable();
    $("head").querySelector(`[data-sort="${key}"]`).focus();
  });
  $("search").addEventListener("input", (e) => { state.search = e.target.value; renderTable(); });
  $("rows").addEventListener("click", (e) => {
    const id = e.target.closest("tr")?.dataset.id;
    if (id) onSelect(id);
  });
}
