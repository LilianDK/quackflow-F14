// Profile: Variablen und System-Prompt je Kunde unter einem Namen speichern, mit Versionen.
// state.profiles enthält einen Eintrag je Version; profile_id verbindet die Versionen eines Profils.
import { $, esc, errorHtml, settings } from "./dom.js";
import { api } from "./api.js";
import { showTranslations } from "./translations.js";
import { SCOPES, state, TYPES } from "./state.js";
import { onOpen, reopen, setOpen } from "./accordion.js";
import { addVar, hasUnsavedVars, renderVars } from "./variables.js";
import { hasUnsavedPrompt, renderPromptState } from "./prompt.js";
import { renderResults } from "./results.js";
import { reprocessAll } from "./upload.js";

const NO_CUSTOMER = "Ohne Kunde";
let currentModel = "";      // Modell, das gerade läuft (aus api/health)
let pickedId = null;        // gewählte Version im Abschnitt "Extraction Profile"
let warned = false;         // steht die Warnung vor verlorenen Einstellungen gerade da?
let savingVersion = false;  // Speichern-Dialog: neue Version (true) oder neues Profil (false)

const byId = (id) => state.profiles.find((p) => p.id === id) || null;
const active = () => byId(state.activeProfileId);
const versionsOf = (profileId) => state.profiles.filter((p) => p.profile_id === profileId).sort((a, b) => b.version - a.version);
const newestOf = (profileId) => versionsOf(profileId)[0] || null;
const isNewest = (p) => newestOf(p.profile_id).id === p.id;
const allNewest = () => state.profiles.filter((p) => isNewest(p) && !p.archived);
const archivedNewest = () => state.profiles.filter((p) => isNewest(p) && p.archived);
const isActiveProfile = (p) => active()?.profile_id === p.profile_id;

const customerOf = (p) => p.customer || NO_CUSTOMER;
const asIs = (text) => `<span translate="no">${esc(text)}</span>`;   // Eingaben werden nicht mit der Oberfläche übersetzt
const customerHtml = (p) => (p.customer ? asIs(p.customer) : NO_CUSTOMER);
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const formatDate = (iso) => iso.split("-").reverse().join(Lang.current === "en" ? "/" : ".");
const tag = (text, warn = false) => `<span class="acc-meta label${warn ? " profile-changed" : ""}">${esc(text)}</span>`;

const FIELDS = ["name", "description", "type", "regex", "scope"];
const varPrint = (v) => JSON.stringify(FIELDS.map((k) => v[k] || ""));
const fingerprint = (variables, prompt) => JSON.stringify([variables.map(varPrint), prompt.trim()]);
const matchesCurrent = (p) =>
  fingerprint(p.variables, p.system_prompt) === fingerprint(state.variables, state.systemPrompt.prompt);

const otherModel = (p) => Boolean(currentModel) && p.llm !== currentModel;
const modelWarning = (p) =>
  `Erprobt mit <code>${esc(p.llm)}</code>, aktuell läuft <code>${esc(currentModel)}</code>. Bitte die Ergebnisse besonders prüfen.`;

/** Gehen beim Laden Einstellungen verloren, die in keinem Profil stehen? */
const settingsAtRisk = () => hasUnsavedVars() || hasUnsavedPrompt() || !(isBlank() || state.profiles.some(matchesCurrent));
const isBlank = () => !state.variables.length && state.systemPrompt.prompt === state.systemPrompt.default;

/** Von der Statusprüfung gemeldetes Modell übernehmen. */
export function setCurrentModel(model) {
  currentModel = model || "";
  renderProfile();
}

// ---------- Kopfzeile des Abschnitts ----------
/** Zeigt auch zugeklappt, welches Profil geladen ist und ob etwas davon abweicht. */
export function renderProfile() {
  const p = active();
  const changed = Boolean(p) && !matchesCurrent(p);
  const newest = p && newestOf(p.profile_id);
  if (changed) say("");   // alte Erfolgsmeldung passt nicht mehr
  $("profile-count").textContent = allNewest().length;
  $("profile-loaded").innerHTML = p
    ? `<span class="profile-loaded-name">${customerHtml(p)} · ${asIs(p.name)}</span> <span class="profile-v">v${p.version}</span>`
      + (changed ? tag("Geändert", true) : "") + (p !== newest ? tag("Ältere Version", true) : "") + (p.archived ? tag("Archiviert") : "") + (otherModel(p) ? tag("Anderes LLM", true) : "")
    : '<span class="profile-loaded-name">Noch nicht als Profil gespeichert</span>';
  // Ohne geladenes Profil ist "Als neues Profil speichern" der nächste Schritt
  $("start-help").hidden = Boolean(p);
  $("profile-new").className = p ? "secondary" : "primary";
  $("load-confirm").className = p ? "primary" : "secondary";
  const canSaveVersion = Boolean(p) && !p.archived && (changed || p !== newest);   // ältere Version lässt sich so wieder zur neuesten machen
  $("profile-update").hidden = !canSaveVersion;
  if (canSaveVersion) $("profile-update").textContent = `Als v${newest.version + 1} speichern`;
  if (!$("profiles-box").hidden) renderManage();
}

function say(html) { $("profile-msg").innerHTML = html; }

// ---------- Sortieren und Suchen ----------
const compare = (a, b) => a.localeCompare(b, "de");
const byName = (a, b) => compare(a.name, b.name) || compare(a.customer, b.customer);
const byCustomer = (a, b) => (!a.customer - !b.customer) || compare(a.customer, b.customer) || compare(a.name, b.name);  // ohne Kunde zuletzt
const SORT = {
  customer: byCustomer,
  name: byName,
  date: (a, b) => compare(b.date, a.date) || byName(a, b),
  creator: (a, b) => compare(a.creator, b.creator) || byName(a, b),
  llm: (a, b) => compare(a.llm, b.llm) || byName(a, b),
};

/** Neueste Version je Profil, wenn jedes Suchwort irgendwo vorkommt ("musterwerk rechnung"). */
function search(text) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const pool = $("show-archived").checked ? [...allNewest(), ...archivedNewest()] : allNewest();
  return pool.filter((p) => {
    const haystack = [p.name, customerOf(p), p.description, p.creator, p.llm, ...p.variables.map((v) => v.name)].join("\n").toLowerCase();
    return words.every((w) => haystack.includes(w));
  });
}

/** Liste nach Kunde gruppieren (Liste muss danach sortiert sein). */
function groupByCustomer(list, itemHtml) {
  let last = null;
  return list.map((p) => {
    const head = customerOf(p) === last ? "" : `<span class="label profile-group">${customerHtml(p)}</span>`;
    last = customerOf(p);
    return head + itemHtml(p);
  }).join("");
}

// ---------- Liste und Details ----------
function openManage() {
  pickedId = state.activeProfileId || pickedId;
  $("load-search").value = "";
  say("");
  $("load-list").scrollTop = 0;
  renderManage();
  const item = $("load-list").querySelector('[aria-pressed="true"]');
  if (item) $("load-list").scrollTop = item.offsetTop - 40;   // nur die Liste rollen, nicht die Seite
}

function renderManage() {
  const sort = $("load-sort").value;
  const { scrollTop } = $("load-list");
  const list = search($("load-search").value).sort(SORT[sort]);
  if (!list.some((p) => p.profile_id === byId(pickedId)?.profile_id)) pickedId = list[0]?.id ?? null;
  const picked = byId(pickedId);
  const item = (p) => `
    <button type="button" class="profile-item" data-id="${esc(p.id)}" aria-pressed="${p.profile_id === picked?.profile_id}">
      <span class="profile-item-name"><span translate="no">${esc(p.name)}</span> <span class="profile-v">v${p.version}</span>${isActiveProfile(p) ? tag("Geladen") : ""}${p.archived ? tag("Archiviert") : ""}${otherModel(p) ? tag("Anderes LLM", true) : ""}</span>
      <span class="profile-item-desc">${sort === "customer" ? "" : `${customerHtml(p)} · `}${asIs(p.description)}</span>
    </button>`;
  const empty = !state.profiles.length;   // ohne Profile gibt es nichts zu suchen oder zu laden
  $("profile-browser").hidden = empty;
  $("load-confirm").hidden = empty;
  const archivedCount = archivedNewest().length;
  $("archived-toggle").hidden = !archivedCount;
  $("archived-count").textContent = archivedCount;
  $("load-list").innerHTML = (sort === "customer" ? groupByCustomer(list, item) : list.map(item).join(""))
    || `<p class="hint">${$("load-search").value.trim() ? "Kein Profil passt zur Suche." : "Noch keine Profile gespeichert."}</p>`;
  $("load-list").scrollTop = scrollTop;
  renderDetail(picked);
}

function renderDetail(p) {
  $("start-warn").hidden = true;
  const loaded = p && p === active();
  $("load-confirm").disabled = !p || (loaded && !settingsAtRisk());
  $("load-confirm").textContent = !p ? "Laden" : `v${p.version} ${loaded ? ($("load-confirm").disabled ? "geladen" : "neu laden") : "laden"}`;
  $("profile-archive").hidden = !p;
  $("profile-archive").textContent = p?.archived ? "Wiederherstellen" : "Archivieren";
  $("load-notes").innerHTML = p ? loadNotes(p) : "";
  warned = Boolean(p) && settingsAtRisk();
  if (!p) { $("load-detail").innerHTML = ""; return; }
  const versions = versionsOf(p.profile_id);
  const previous = versions.find((x) => x.version < p.version);
  $("load-detail").innerHTML = `
    <span class="profile-customer">${customerHtml(p)}</span>
    <h3 translate="no">${esc(p.name)}</h3>
    <p translate="no">${esc(p.description)}</p>
    <h4 class="label">Versionen (${versions.length})</h4>
    <div class="profile-versions">${versions.map((x) => `
      <button type="button" class="profile-version-row" data-version-id="${esc(x.id)}" aria-pressed="${x.id === p.id}">
        <span class="profile-v">v${x.version}</span>
        <span class="profile-version-text"><span>${x.note ? asIs(x.note) : x.version === 1 ? "Erste Version" : "Ohne Notiz"}</span>
          <span class="profile-version-by">${formatDate(x.date)}, ${esc(x.creator)}</span></span>
        ${x.id === state.activeProfileId ? tag("Geladen") : ""}
      </button>`).join("")}</div>
    <dl><dt>v${p.version} erprobt mit</dt><dd><code>${esc(p.llm)}</code></dd></dl>
    ${previous ? `<h4 class="label">Geändert gegenüber v${previous.version}</h4><ul class="profile-diff">${
      differences(previous, p).map((d) => `<li>${d}</li>`).join("")}</ul>` : ""}
    <h4 class="label">Variablen (${p.variables.length})</h4>
    <ul class="profile-vars">${p.variables.map((v) =>
      `<li><span translate="no">${esc(v.name)}</span><span class="profile-var-type">${TYPES[v.type]}, ${SCOPES[v.scope]}</span></li>`).join("")}</ul>
    <h4 class="label">System-Prompt</h4>
    <pre class="profile-prompt" translate="no" tabindex="0">${esc(p.system_prompt)}</pre>
    <div id="profile-translations" hidden></div>`;
  showTranslations($("profile-translations"), () => api.getProfileTranslations(p.profile_id));
}

function differences(from, to) {
  const names = (list) => list.map((v) => esc(v.name)).join(", ");
  const find = (list, v) => list.find((x) => x.name === v.name);
  const added = to.variables.filter((v) => !find(from.variables, v));
  const removed = from.variables.filter((v) => !find(to.variables, v));
  const edited = to.variables.filter((v) => { const old = find(from.variables, v); return old && varPrint(old) !== varPrint(v); });
  const list = [
    added.length && `Neue Variablen: <span translate="no">${names(added)}</span>`,
    removed.length && `Entfernte Variablen: <span translate="no">${names(removed)}</span>`,
    edited.length && `Geänderte Variablen: <span translate="no">${names(edited)}</span>`,
    from.system_prompt.trim() !== to.system_prompt.trim() && "System-Prompt geändert",
    from.llm !== to.llm && `LLM: <code>${esc(from.llm)}</code>, jetzt <code>${esc(to.llm)}</code>`,
  ].filter(Boolean);
  return list.length ? list : ["Nur die Reihenfolge der Variablen oder nichts"];
}

function loadNotes(p) {
  const notes = [];
  if (otherModel(p)) notes.push(modelWarning(p));
  if (settingsAtRisk()) notes.push("Ihre aktuellen Einstellungen sind in keinem Profil gespeichert und gehen beim Laden verloren.");
  return notes.map((n) => `<p class="notice warn">${n}</p>`).join("");
}

async function confirmLoad() {
  // Seit der letzten Anzeige kam etwas dazu, das verloren ginge: erst warnen, der nächste Klick lädt
  if (settingsAtRisk() && !warned) { renderDetail(byId(pickedId)); return; }
  try {
    await load(pickedId);
  } catch (err) {
    say(errorHtml(err.message));
  }
}

async function load(id) {
  const p = byId(id);
  applySettings(await api.loadProfile(p.profile_id, p.version, state.language), id);
  say(`<span class="status-ok">Version ${p.version} geladen.</span>`);
  reprocessAll();
}

/** Neues Profil: mit leeren Variablen und dem Standard-Prompt beginnen. */
async function startNew() {
  try {
    applySettings(await api.startNewProfile(), null);
  } catch (err) {
    say(errorHtml(err.message));
    return;
  }
  say("");
  setOpen("vars", true);
  addVar();   // erste leere Zeile, Cursor im Namen
}

function applySettings(data, activeId) {
  state.variables = data.variables;
  state.systemPrompt = data.system_prompt;
  state.activeProfileId = activeId;
  pickedId = activeId || pickedId;
  reopen("vars");      // aufgeklappte Abschnitte zeigen sofort den neuen Stand
  reopen("prompt");
  renderVars();
  renderPromptState();
  renderResults();
  renderProfile();
}

/** Archivierte Profile bleiben mit allen Versionen erhalten, stehen aber nicht mehr in der Liste. */
async function toggleArchived() {
  const p = byId(pickedId);
  const archived = !p.archived;
  try {
    await api.archiveProfile(p.profile_id, archived);
  } catch (err) {
    say(errorHtml(err.message));
    return;
  }
  versionsOf(p.profile_id).forEach((v) => { v.archived = archived; });
  renderProfile();
  say(`<span class="status-ok">„${esc(p.name)}“ ${archived ? "archiviert" : "wiederhergestellt"}.</span>`);
}

// ---------- Speichern: neues Profil oder neue Version ----------
function openSave(asVersion) {
  savingVersion = asVersion;
  const p = active();
  $("save-form").reset();
  $("save-title").textContent = asVersion ? `Version ${newestOf(p.profile_id).version + 1} speichern` : "Neues Profil speichern";
  $("save-target").hidden = !asVersion;
  if (asVersion) $("save-target").textContent = `${customerOf(p)} · ${p.name}. Die bisherigen Versionen bleiben erhalten.`;
  document.querySelectorAll("[data-only]").forEach((el) => { el.hidden = (el.dataset.only === "version") !== asVersion; });
  $("save-customers").innerHTML = [...new Set(state.profiles.map((x) => x.customer).filter(Boolean))].sort(compare)
    .map((c) => `<option value="${esc(c)}"></option>`).join("");
  if (!asVersion && p) $("save-customer").value = p.customer;
  $("save-creator").value = settings.get("creator", "");
  $("save-llm").value = currentModel;
  $("save-msg").textContent = "";
  const custom = state.systemPrompt.prompt !== state.systemPrompt.default;
  $("save-summary").innerHTML = `<strong>${plural(state.variables.length, "Variable", "Variablen")}:</strong> `
    + `${state.variables.length ? asIs(state.variables.map((v) => v.name).join(", ")) : "keine"}<br><strong>System-Prompt:</strong> ${custom ? "Angepasst" : "Standard"}`;
  $("save-unsaved").hidden = !(hasUnsavedVars() || hasUnsavedPrompt());
  $("profile-save-dialog").showModal();
}

async function submitSave(e) {
  e.preventDefault();
  const read = (keys) => Object.fromEntries(keys.map((k) => [k, $(`save-${k}`).value.trim()]));
  const data = read(savingVersion ? ["note", "creator", "llm"] : ["customer", "name", "description", "creator", "llm"]);
  if ((!savingVersion && !data.name) || !data.creator || !data.llm) {
    $("save-msg").innerHTML = errorHtml(savingVersion ? "Bitte Ersteller und LLM ausfüllen." : "Bitte Name, Ersteller und LLM ausfüllen.");
    return;
  }
  let saved;
  try {
    saved = savingVersion ? await api.addProfileVersion(active().profile_id, data, Lang.current) : await api.createProfile(data, Lang.current);
  } catch (err) {
    $("save-msg").innerHTML = errorHtml(err.message);
    return;
  }
  state.profiles.push(saved);
  state.activeProfileId = saved.id;
  pickedId = saved.id;
  settings.set("creator", data.creator);
  $("profile-save-dialog").close();
  renderProfile();
  say(`<span class="status-ok">${savingVersion ? `Version ${saved.version}` : "Profil"} gespeichert.</span>`);
}

/** Hinweise, Beschreibungen und Notizen in der gewählten Sprache holen. Offene Eingaben bleiben, wie sie sind. */
async function reloadTexts() {
  if (hasUnsavedVars()) return;
  const lang = Lang.current;
  const [variables, saved] = await Promise.all([api.getVariables(lang), api.getProfiles(lang)]);
  if (hasUnsavedVars() || lang !== Lang.current) return;
  Object.assign(state, { language: lang, variables, profiles: saved.profiles });
  reopen("vars");
  renderProfile();
}

export function initProfiles() {
  document.addEventListener("lang:change", renderProfile);
  document.addEventListener("lang:change", () => reloadTexts().catch((err) => say(errorHtml(err.message))));
  onOpen("profiles", openManage);
  $("profile-start").addEventListener("click", () => {
    if (settingsAtRisk()) $("start-warn").hidden = false;
    else startNew();
  });
  $("start-confirm").addEventListener("click", startNew);
  $("start-cancel").addEventListener("click", () => { $("start-warn").hidden = true; });
  $("profile-new").addEventListener("click", () => openSave(false));
  $("profile-update").addEventListener("click", () => openSave(true));
  $("save-form").addEventListener("submit", submitSave);

  $("load-search").addEventListener("input", renderManage);
  $("load-sort").addEventListener("change", renderManage);
  $("load-list").addEventListener("click", (e) => pick(e.target.closest("[data-id]")?.dataset.id, "load-list"));
  $("load-detail").addEventListener("click", (e) => pick(e.target.closest("[data-version-id]")?.dataset.versionId, "load-detail"));
  $("load-confirm").addEventListener("click", confirmLoad);
  $("profile-archive").addEventListener("click", toggleArchived);
  $("show-archived").addEventListener("change", renderManage);

  document.querySelectorAll(".profile-dialog").forEach((dialog) => {
    dialog.addEventListener("click", (e) => { if (e.target === dialog || e.target.closest("[data-close]")) dialog.close(); });
  });
}

/** Profil (Liste) oder Version (Details) wählen; der Fokus bleibt auf dem gewählten Eintrag. */
function pick(id, area) {
  if (!id) return;
  pickedId = id;
  say("");
  renderManage();
  $(area).querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
}
