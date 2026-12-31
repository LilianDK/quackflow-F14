// Alle Aufrufe an das Backend an einer Stelle
import { settings } from "./dom.js";

// Kennung dieses Browsers: Variablen, System-Prompt und geladenes Profil gelten nur hier.
// Ohne Browser-Speicher (z. B. privates Fenster) gilt sie bis zum Neuladen.
// Nicht crypto.randomUUID(): Das gibt es nur über https oder localhost.
function workspaceId() {
  let id = settings.get("workspace");
  if (!/^[0-9a-f]{32}$/.test(id)) {
    id = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
    settings.set("workspace", id);
  }
  return id;
}
const WORKSPACE = workspaceId();

async function request(path, options = {}) {
  const r = await fetch(path, { ...options, headers: { ...options.headers, "X-Workspace": WORKSPACE } });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(detailText(body.detail) || `Fehler ${r.status}`);
  return body;
}

// FastAPI liefert Fehler als Text oder als Liste von Prüffehlern
function detailText(detail) {
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
  return detail;
}

const inLanguage = (lang, options = {}) => ({ ...options, headers: { ...options.headers, "X-Language": lang } });
const json = (method, data) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

function form(fields) {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v));
  return { method: "POST", body: fd };
}

export const api = {
  health: () => request("api/health"),
  releaseNotes: (lang) => request(`api/release-notes?lang=${lang}`),
  // Texte kommen und gehen in der angegebenen Sprache
  getVariables: (lang) => request("api/variables", inLanguage(lang)),
  saveVariables: (variables, lang) => request("api/variables", inLanguage(lang, json("PUT", variables))),
  getVariablesTranslations: () => request("api/variables/translations"),
  getSystemPrompt: () => request("api/system-prompt"),
  saveSystemPrompt: (prompt) => request("api/system-prompt", json("PUT", { prompt })),
  getProfiles: (lang) => request("api/profiles", inLanguage(lang)),
  getProfileTranslations: (id) => request(`api/profiles/${encodeURIComponent(id)}/translations`),
  createProfile: (data, lang) => request("api/profiles", inLanguage(lang, json("POST", data))),
  startNewProfile: () => request("api/profiles/new", { method: "POST" }),
  addProfileVersion: (id, data, lang) => request(`api/profiles/${encodeURIComponent(id)}/versions`, inLanguage(lang, json("POST", data))),
  archiveProfile: (id, archived) => request(`api/profiles/${encodeURIComponent(id)}/archived`, json("PUT", { archived })),
  loadProfile: (id, version, lang) => request(`api/profiles/${encodeURIComponent(id)}/versions/${version}/load`, inLanguage(lang, { method: "POST" })),
  unzip: (file) => request("api/unzip", form({ file })),
  process: (file, method) => request("api/process", form({ file, method })),

  async exportExcel(variables, results) {
    const r = await fetch("api/export", json("POST", { variables, results }));
    if (!r.ok) throw new Error(`Export fehlgeschlagen (${r.status})`);
    const name = (r.headers.get("Content-Disposition") || "").match(/filename="(.+)"/)?.[1] || "extraktion.xlsx";
    return { blob: await r.blob(), name };
  },
};
