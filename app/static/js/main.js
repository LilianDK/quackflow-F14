// Einstieg: alle Bereiche verdrahten und Daten laden
import { api } from "./api.js";
import { state } from "./state.js";
import { initAccordion } from "./accordion.js";
import { initVariables, renderVars } from "./variables.js";
import { initPrompt, renderPromptState } from "./prompt.js";
import { initUpload } from "./upload.js";
import { initResults, renderResults } from "./results.js";
import { initMethod, initTheme } from "./settings.js";
import { checkHealth } from "./health.js";
import { initLLM, loadLLM } from "./llm.js";

initTheme();
initMethod();
initVariables();
initPrompt();
initLLM();
initUpload();
initResults();

[state.variables, state.systemPrompt] = await Promise.all([api.getVariables(), api.getSystemPrompt(), loadLLM()]);
renderPromptState();
initAccordion();   // erst nach dem Laden, damit aufgeklappte Abschnitte gefüllt werden
renderVars();
renderResults();
checkHealth();
