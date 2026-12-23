// System-Prompt bearbeiten
import { $, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { onOpen, setOpen } from "./accordion.js";
import { reprocessAll } from "./upload.js";
import { renderProfile } from "./profiles.js";

export function renderPromptState() {
  const { prompt, default: standard } = state.systemPrompt;
  $("prompt-state").textContent = prompt === standard ? "Standard" : "Angepasst";
}

/** Steht im aufgeklappten Abschnitt Text, der noch nicht gespeichert ist? */
export const hasUnsavedPrompt = () => !$("prompt-box").hidden && $("prompt-text").value.trim() !== state.systemPrompt.prompt.trim();

/** Leerer Text setzt auf den Standard zurück. */
async function savePrompt(text) {
  try {
    state.systemPrompt = await api.saveSystemPrompt(text);
  } catch (err) {
    $("prompt-msg").innerHTML = errorHtml(err.message);
    return;
  }
  $("prompt-text").value = state.systemPrompt.prompt;
  renderPromptState();
  renderProfile();
  $("prompt-msg").innerHTML = '<span class="status-ok">Gespeichert.</span>';
  reprocessAll();
}

export function initPrompt() {
  $("prompt-save").addEventListener("click", () => savePrompt($("prompt-text").value));
  $("prompt-reset").addEventListener("click", () => savePrompt(""));
  $("prompt-cancel").addEventListener("click", () => setOpen("prompt", false));
  onOpen("prompt", () => {
    $("prompt-text").value = state.systemPrompt.prompt;
      $("prompt-msg").textContent = "";
  });
}
