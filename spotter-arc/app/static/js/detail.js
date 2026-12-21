// Detailansicht rechts: ansehen, bearbeiten, anlegen, löschen
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { PHASES, state, STATUS } from "./state.js";
import { renderTable, todayIso } from "./table.js";

const FIELDS = ["title", "client", "status", "phase", "owner", "deadline", "discovered", "volume_eur", "source", "url", "notes"];
const form = $("detail");
let deleteArmed = false;

function disarmDelete() {
  deleteArmed = false;
  $("delete").textContent = "Löschen";
}

// Eingabefelder für die vom Admin definierten Felder
function customInput(f, value) {
  const attrs = `data-field="${esc(f.id)}" class="input"`;
  const option = (v, label) => `<option value="${esc(v)}"${String(value ?? "") === v ? " selected" : ""}>${esc(label)}</option>`;
  let input;
  if (f.type === "boolean") input = `<select ${attrs}>${option("", "–")}${option("true", "Ja")}${option("false", "Nein")}</select>`;
  else if (f.type === "select") {
    const options = value && !f.options.includes(value) ? [value, ...f.options] : f.options;   // entfernte Option bleibt sichtbar
    input = `<select ${attrs}>${option("", "–")}${options.map((o) => option(o, o)).join("")}</select>`;
  } else input = `<input ${attrs} type="${f.type}"${f.type === "number" ? ' step="any"' : ""} maxlength="2000" value="${esc(value)}">`;
  return `<label>${esc(f.name)} ${input}</label>`;
}

function readCustom() {
  const custom = {};
  state.fields.forEach((f) => {
    const input = form.querySelector(`[data-field="${CSS.escape(f.id)}"]`);
    if (input.validity.badInput) throw new Error(`„${f.name}“ ist nicht richtig ausgefüllt.`);
    const raw = input.value.trim();
    if (raw) custom[f.id] = f.type === "number" ? Number(raw) : f.type === "boolean" ? raw === "true" : raw;
  });
  return custom;
}

function fill(t, heading) {
  $("custom-inputs").innerHTML = state.fields.map((f) => customInput(f, t.custom?.[f.id])).join("");
  $("custom-inputs").hidden = !state.fields.length;
  FIELDS.forEach((f) => { form.elements[f].value = t[f] ?? ""; });
  $("detail-heading").textContent = heading;
  $("open-link").hidden = !t.url;
  if (t.url) $("open-link").href = t.url;
  $("delete").hidden = !t.id;
  $("detail-msg").textContent = "";
  disarmDelete();
  form.hidden = false;
  $("detail-empty").hidden = true;
}

export function openTender(id) {
  state.selectedId = id;
  fill(state.tenders.find((t) => t.id === id), "Details");
  renderTable();
  if (matchMedia("(max-width: 1100px)").matches) $("viewer").scrollIntoView();
}

function openNew() {
  state.selectedId = null;
  fill({ status: "entdeckt", phase: "forming", discovered: todayIso() }, "Neue Ausschreibung");
  renderTable();
  form.elements.title.focus();
}

export function closeDetail() {
  state.selectedId = null;
  form.hidden = true;
  $("detail-empty").hidden = false;
  $("detail-heading").textContent = "Details";
  renderTable();
}

function read() {
  const t = Object.fromEntries(FIELDS.map((f) => [f, form.elements[f].value.trim()]));
  if (!t.title) throw new Error("Bitte einen Titel eintragen.");
  if (form.elements.volume_eur.validity.badInput) throw new Error("Das Volumen muss eine Zahl sein.");
  t.volume_eur = t.volume_eur === "" ? null : Number(t.volume_eur);
  t.deadline ||= null;
  t.discovered ||= todayIso();
  t.custom = readCustom();
  return t;
}

async function save(e) {
  e.preventDefault();
  const button = form.querySelector("[type=submit]");
  button.disabled = true;
  try {
    const id = state.selectedId;
    const saved = id ? await api.update(id, read()) : await api.create(read());
    state.tenders = id ? state.tenders.map((t) => (t.id === id ? saved : t)) : [...state.tenders, saved];
    openTender(saved.id);
    $("detail-msg").textContent = "Gespeichert.";
  } catch (err) {
    $("detail-msg").innerHTML = errorHtml(err.message);
  } finally {
    button.disabled = false;
  }
}

async function remove() {
  if (!deleteArmed) {   // erst der zweite Klick löscht
    deleteArmed = true;
    $("delete").textContent = "Wirklich löschen?";
    return;
  }
  try {
    const id = state.selectedId;
    await api.remove(id);
    state.tenders = state.tenders.filter((t) => t.id !== id);
    closeDetail();
  } catch (err) {
    disarmDelete();
    $("detail-msg").innerHTML = errorHtml(err.message);
  }
}

export function initDetail() {
  const options = (names) => Object.entries(names).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
  form.elements.status.innerHTML = options(STATUS);
  form.elements.phase.innerHTML = options(PHASES);
  form.addEventListener("submit", save);
  $("add").addEventListener("click", openNew);
  $("cancel").addEventListener("click", closeDetail);
  $("delete").addEventListener("click", remove);
  $("delete").addEventListener("blur", disarmDelete);
}
