// Variablen verwalten: Liste bearbeiten und speichern
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { showTranslations } from "./translations.js";
import { SCOPES, state, TYPES } from "./state.js";
import { onOpen, setOpen } from "./accordion.js";
import { renderResults } from "./results.js";
import { reprocessAll } from "./upload.js";
import { renderProfile } from "./profiles.js";

let draft = [];  // Bearbeitungsstand, wird erst beim Speichern übernommen

function regexPlaceholder(v) {
  if (v.type === "date") return "Standard: erstes Datum";
  if (/iban/i.test(v.name)) return "Standard: erste IBAN";
  return "z. B. Rechnungsnr\\.?:\\s*(\\S+)";
}

const optionsHtml = (labels, selected) => Object.entries(labels)
  .map(([k, label]) => `<option value="${k}" ${selected === k ? "selected" : ""}>${label}</option>`).join("");

function varRow(v, i) {
  const n = i + 1;
  return `
    <div class="var-row">
      <span class="var-num mono">${n}</span>
      <input class="input" data-i="${i}" data-k="name" value="${esc(v.name)}" placeholder="z. B. Rechnungsnummer" aria-label="Name der Variable ${n}">
      <select class="input" data-i="${i}" data-k="type" aria-label="Typ der Variable ${n}">${optionsHtml(TYPES, v.type)}</select>
      <select class="input var-scope" data-i="${i}" data-k="scope" aria-label="Vorkommen der Variable ${n}"
        title="einmal: ein Wert je Dokument · mehrfach: mehrere Werte, jeder gilt für alle Positionen · je Position: eigener Wert je Tabellenzeile">${optionsHtml(SCOPES, v.scope)}</select>
      <input class="input mono" data-i="${i}" data-k="regex" value="${esc(v.regex || "")}" placeholder="${esc(regexPlaceholder(v))}" aria-label="Regex der Variable ${n}">
      <button class="icon" data-del="${i}" title="Entfernen" aria-label="Variable ${n} entfernen">✕</button>
      <input class="input var-desc" data-i="${i}" data-k="description" value="${esc(v.description || "")}"
        placeholder="Hinweis für die KI (optional), z. B. Nettopreis aus der Tabelle, nicht brutto" aria-label="Hinweis zur Variable ${n}">
    </div>`;
}

export function renderVars() {
  $("var-count").textContent = state.variables.length;
  $("var-list").innerHTML = draft.length
    ? `<div class="var-row var-head label"><span>#</span><span>Name</span><span>Typ</span><span>Vorkommen</span><span>Regex (optional)</span><span></span></div>`
      + draft.map(varRow).join("")
    : '<p class="hint">Noch keine Variablen. Lege mit „+ Variable hinzufügen“ die erste an.</p>';
}

/** Gibt es im aufgeklappten Abschnitt Änderungen, die noch nicht gespeichert sind? */
export const hasUnsavedVars = () => !$("vars-box").hidden
  && JSON.stringify(draft.filter((v) => v.name.trim())) !== JSON.stringify(state.variables);

export function addVar() {
  draft.push({ name: "", description: "", type: "text", regex: "", scope: "once" });
  renderVars();
  const inputs = $("var-list").querySelectorAll('input[data-k="name"]');
  inputs[inputs.length - 1].focus();
}

async function saveVars() {
  try {
    state.variables = await api.saveVariables(draft.filter((v) => v.name.trim()), state.language);
  } catch (err) {
    $("var-msg").innerHTML = errorHtml(err.message);
    return;
  }
  renderVars();
  renderResults();
  renderProfile();
  setOpen("vars", false);
  reprocessAll();
  if (state.language !== Lang.current) document.dispatchEvent(new Event("lang:change"));   // während der Eingabe umgeschaltet
}

export function initVariables() {
  const list = $("var-list");
  list.addEventListener("input", (e) => {
    const { i, k } = e.target.dataset;
    if (i !== undefined) draft[i][k] = e.target.value;
  });
  list.addEventListener("change", (e) => { if (e.target.dataset.k === "type") renderVars(); });  // Platzhalter aktualisieren
  list.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.dataset.k === "name") { e.preventDefault(); addVar(); }
  });
  list.addEventListener("click", (e) => {
    if (e.target.dataset.del !== undefined) { draft.splice(+e.target.dataset.del, 1); renderVars(); }
  });
  $("add-var").addEventListener("click", addVar);
  $("save-vars").addEventListener("click", saveVars);
  $("vars-cancel").addEventListener("click", () => setOpen("vars", false));
  onOpen("vars", () => { draft = state.variables.map((v) => ({ ...v })); $("var-msg").textContent = ""; renderVars();
    $("var-language").textContent = state.language === "en"
      ? "Die Hinweise in diesem Formular sind englisch. Was Sie ändern, wird ins Deutsche übersetzt und ersetzt dort die bisherige Fassung."
      : "Die Hinweise in diesem Formular sind deutsch. Was Sie ändern, wird ins Englische übersetzt und ersetzt dort die bisherige Fassung.";
    showTranslations($("var-translations"), api.getVariablesTranslations);
  });
}
