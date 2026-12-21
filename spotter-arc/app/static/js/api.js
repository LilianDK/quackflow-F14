// Alle Aufrufe an das Backend an einer Stelle
import { state } from "./state.js";

async function request(path, method = "GET", data) {
  const options = { method, headers: { "X-Test-User": state.userId } };
  if (data) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  const r = await fetch(path, options);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(detailText(body.detail) || `Fehler ${r.status}`);
  return body;
}

// FastAPI liefert Fehler als Text oder als Liste von Prüffehlern
const detailText = (d) => Array.isArray(d) ? d.map((e) => e.msg.replace("Value error, ", "")).join("; ") : d;

export const api = {
  health: () => request("api/health"),
  list: () => request("api/tenders"),
  create: (t) => request("api/tenders", "POST", t),
  update: (id, t) => request(`api/tenders/${encodeURIComponent(id)}`, "PUT", t),
  remove: (id) => request(`api/tenders/${encodeURIComponent(id)}`, "DELETE"),
  listFields: () => request("api/fields"),
  createField: (f) => request("api/fields", "POST", f),
  updateField: (id, f) => request(`api/fields/${encodeURIComponent(id)}`, "PUT", f),
  removeField: (id) => request(`api/fields/${encodeURIComponent(id)}`, "DELETE"),
  listUsers: () => request("api/users"),
  createUser: (u) => request("api/users", "POST", u),
  updateUser: (id, u) => request(`api/users/${encodeURIComponent(id)}`, "PUT", u),
  removeUser: (id) => request(`api/users/${encodeURIComponent(id)}`, "DELETE"),
  removeExamples: () => request("api/examples", "DELETE"),
};
