// System-Prompt bearbeiten
import { $, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { onOpen, setOpen } from "./accordion.js";
import { reprocessAll } from "./upload.js";
import { renderResults } from "./results.js";

export function renderPromptState() {
  const { prompt, default: standard, free_format: free } = state.systemPrompt;
  $("prompt-state").textContent = free ? "Eigenes Format" : prompt === standard ? "Standard" : "Angepasst";
}

/** Leerer Text setzt auf den Standard zurück (und schaltet das eigene Antwortformat ab). */
async function savePrompt(text, free) {
  try {
    state.systemPrompt = await api.saveSystemPrompt(text, free);
  } catch (err) {
    $("prompt-msg").innerHTML = errorHtml(err.message);
    return;
  }
  $("prompt-text").value = state.systemPrompt.prompt;
  $("prompt-free").checked = state.systemPrompt.free_format;
  renderPromptState();
  renderResults();
  $("prompt-msg").innerHTML = '<span class="status-ok">Gespeichert.</span>';
  reprocessAll();
}

export function initPrompt() {
  $("prompt-save").addEventListener("click", () => savePrompt($("prompt-text").value, $("prompt-free").checked));
  $("prompt-reset").addEventListener("click", () => savePrompt("", false));
  $("prompt-cancel").addEventListener("click", () => setOpen("prompt", false));
  onOpen("prompt", () => {
    $("prompt-text").value = state.systemPrompt.prompt;
    $("prompt-free").checked = state.systemPrompt.free_format;
    $("prompt-msg").textContent = "";
  });
}
