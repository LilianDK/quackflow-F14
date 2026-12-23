// Einstieg: alle Bereiche verdrahten und Daten laden
import { api } from "./api.js";
import { state } from "./state.js";
import { initAccordion } from "./accordion.js";
import { initVariables, renderVars } from "./variables.js";
import { initPrompt, renderPromptState } from "./prompt.js";
import { initUpload } from "./upload.js";
import { initParade } from "./parade.js";
import { initResults, renderResults } from "./results.js";
import { initMethod, initTheme } from "./settings.js";
import { checkHealth } from "./health.js";
import { initNotes } from "./notes.js";

initTheme();
initMethod();
initVariables();
initPrompt();
initUpload();
initResults();
initNotes();
initParade();

[state.variables, state.systemPrompt] = await Promise.all([api.getVariables(), api.getSystemPrompt()]);
renderPromptState();
initAccordion();   // erst nach dem Laden, damit aufgeklappte Abschnitte gefüllt werden
renderVars();
renderResults();
checkHealth();
