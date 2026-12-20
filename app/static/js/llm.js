// KI-Verbindung: Adresse, Modell und Schlüssel des Sprachmodells einstellen und testen
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { onOpen, setOpen } from "./accordion.js";
import { checkHealth } from "./health.js";

let saved = null;  // gespeicherte Einstellungen vom Server

function renderState() {
  $("llm-state").textContent = saved ? saved.model : "–";
}

function fillForm(s) {
  $("llm-url").value = s.base_url;
  $("llm-model").value = s.model;
  $("llm-key").value = "";
  $("llm-key").placeholder = s.has_api_key ? "gespeichert (leer lassen = behalten)" : "leer lassen, wenn nicht nötig";
  $("llm-json").checked = s.json_mode;
  $("llm-ssl").checked = s.verify_ssl;
  const preset = [...$("llm-preset").options].find((o) => o.value === s.base_url);
  $("llm-preset").value = preset ? preset.value : "";
  $("llm-msg").textContent = "";
}

function formValues() {
  const key = $("llm-key").value;
  return {
    base_url: $("llm-url").value.trim(),
    model: $("llm-model").value.trim(),
    api_key: key ? key : null,  // null = gespeicherten Schlüssel behalten
    json_mode: $("llm-json").checked,
    verify_ssl: $("llm-ssl").checked,
  };
}

function showModels(models) {
  $("llm-models").innerHTML = models.map((m) => `<option value="${esc(m)}">`).join("");
}

async function testConnection() {
  $("llm-msg").textContent = "Verbindung wird geprüft …";
  try {
    const r = await api.testLLM(formValues());
    const models = r.llm_models || [];
    showModels(models);
    const list = models.length ? ` Verfügbare Modelle: ${models.map((m) => `<code>${esc(m)}</code>`).join(", ")}.` : "";
    if (r.llm === "ok") $("llm-msg").innerHTML = `<span class="status-ok">Verbindung ok.</span>${list}`;
    else if (r.llm === "model_missing") $("llm-msg").innerHTML = errorHtml(`Server erreichbar, aber das Modell „${r.llm_model}“ fehlt.`) + list;
    else $("llm-msg").innerHTML = errorHtml(`Keine Verbindung: ${r.llm}`);
  } catch (err) {
    $("llm-msg").innerHTML = errorHtml(err.message);
  }
}

async function apply(request) {
  try {
    saved = await request;
  } catch (err) {
    $("llm-msg").innerHTML = errorHtml(err.message);
    return;
  }
  fillForm(saved);
  renderState();
  $("llm-msg").innerHTML = '<span class="status-ok">Gespeichert.</span>';
  checkHealth();
}

export async function loadLLM() {
  saved = await api.getLLM();
  renderState();
}

export function initLLM() {
  $("llm-preset").addEventListener("change", (e) => { if (e.target.value) $("llm-url").value = e.target.value; });
  $("llm-url").addEventListener("input", () => { $("llm-preset").value = ""; });
  $("llm-test").addEventListener("click", testConnection);
  $("llm-save").addEventListener("click", () => apply(api.saveLLM(formValues())));
  $("llm-reset").addEventListener("click", () => apply(api.resetLLM()));
  $("llm-cancel").addEventListener("click", () => setOpen("llm", false));
  onOpen("llm", () => { if (saved) fillForm(saved); });
}
