// Einstieg: alle Bereiche verdrahten und Daten laden
import { api } from "./api.js";
import { state } from "./state.js";
import { initAccordion } from "./accordion.js";
import { initVariables, renderVars } from "./variables.js";
import { initPrompt, renderPromptState } from "./prompt.js";
import { initProfiles, renderProfile } from "./profiles.js";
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
initProfiles();
initUpload();
initResults();
initNotes();
initParade();

let profiles;
state.language = Lang.current;
[state.variables, state.systemPrompt, profiles] = await Promise.all([api.getVariables(state.language), api.getSystemPrompt(), api.getProfiles(state.language)]);
state.profiles = profiles.profiles;
state.activeProfileId = profiles.active_id;
renderPromptState();
renderProfile();
initAccordion();   // erst nach dem Laden, damit aufgeklappte Abschnitte gefüllt werden
renderVars();
renderResults();
checkHealth();
