// Statusmeldung oben: Extractor, KI-Server und Modell
import { $, esc } from "./dom.js";
import { api } from "./api.js";
import { setCurrentModel } from "./profiles.js";

const code = (s) => `<code>${esc(s)}</code>`;

function message(h) {
  if (h.llm === "model_missing") {
    const available = (h.llm_models || []).map(code).join(", ") || "keine";
    return { warn: true, html: `Das Modell ${code(h.llm_model)} fehlt im LLM-Server. Bitte einmal ${code(`ollama pull ${h.llm_model}`)} ausführen`
      + ` oder in der .env (LLM_MODEL) ein vorhandenes Modell eintragen. Verfügbar: ${available}.` };
  }
  if (h.extractor === "ok" && h.llm === "ok") {
    return { warn: false, html: `Bereit: Extractor ok · LLM ${code(h.llm_model)} erreichbar${h.tracing ? " · Tracing: Langfuse" : ""}.` };
  }
  return { warn: true, html: `Eingeschränkt: Extractor ${esc(h.extractor)} · LLM ${code(h.llm_model)} ${esc(h.llm)}.`
    + " Bitte die KI-Einstellungen (LLM_…) in der .env bzw. im Chart prüfen." };
}

export async function checkHealth() {
  const box = $("health");
  try {
    const h = await api.health();
    if (h.version) $("version").textContent = "v" + h.version;
    setCurrentModel(h.llm_model);
    const { warn, html } = message(h);
    box.className = "notice" + (warn ? " warn" : "");
    box.innerHTML = html;
  } catch {
    box.className = "notice warn";
    box.textContent = "Backend nicht erreichbar.";
  }
}
