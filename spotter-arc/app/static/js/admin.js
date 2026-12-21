// Admin-Ansicht: eigene Felder und Testnutzer
import { $, errorHtml, esc, settings } from "./dom.js";
import { api } from "./api.js";
import { FIELD_TYPES, RIGHTS, state } from "./state.js";

const fieldForm = $("field-form");
const userForm = $("user-form");
let editingId = null;   // Feld, das gerade geändert wird

const right = () => state.users.find((u) => u.id === state.userId)?.right;
const options = (names, selected) => Object.entries(names).map(([k, v]) =>
  `<option value="${k}"${k === selected ? " selected" : ""}>${v}</option>`).join("");

function fieldRow(f) {
  const actions = right() === "admin"
    ? '<button class="ghost" type="button" data-action="edit">Ändern</button><button class="ghost" type="button" data-action="remove">Löschen</button>' : "";
  return `<tr data-id="${esc(f.id)}"><td><strong>${esc(f.name)}</strong></td><td>${FIELD_TYPES[f.type]}</td>
    <td>${f.type === "select" ? esc(f.options.join(", ")) : '<span class="null">–</span>'}</td>
    <td>${f.in_table ? "Ja" : "Nein"}</td><td class="actions">${actions}</td></tr>`;
}

function userRow(u) {
  if (u.right === "admin") return `<tr><td><strong>${esc(u.name)}</strong></td><td>Alles</td><td></td></tr>`;
  return `<tr data-id="${esc(u.id)}"><td><strong>${esc(u.name)}</strong></td>
    <td><select class="select" aria-label="Recht von ${esc(u.name)}">${options(RIGHTS, u.right)}</select></td>
    <td class="actions"><button class="ghost" type="button" data-action="remove">Löschen</button></td></tr>`;
}

export function renderAdmin() {
  if (!right()) state.userId = "admin";   // gemerkter Testnutzer wurde gelöscht
  $("user").innerHTML = state.users.map((u) =>
    `<option value="${esc(u.id)}"${u.id === state.userId ? " selected" : ""}>${esc(u.name)}</option>`).join("");
  $("field-rows").innerHTML = state.fields.map(fieldRow).join("");
  $("fields-empty").hidden = state.fields.length > 0;
  fieldForm.hidden = right() === "sehen";
  $("fields-readonly").hidden = right() !== "sehen";
  $("users-panel").hidden = right() !== "admin";
  $("user-rows").innerHTML = state.users.map(userRow).join("");
}

function showFieldForm(f) {
  editingId = f?.id ?? null;
  const el = fieldForm.elements;
  el.name.value = f?.name ?? "";
  el.type.value = f?.type ?? "text";
  el.type.disabled = Boolean(f);   // vorhandene Werte sollen zum Typ passen
  el.options.value = f?.options.join(", ") ?? "";
  el.in_table.checked = f?.in_table ?? true;
  $("options-label").hidden = el.type.value !== "select";
  $("field-cancel").hidden = !f;
  fieldForm.querySelector("[type=submit]").textContent = f ? "Feld speichern" : "Feld anlegen";
}

/** Aktion ausführen, danach neu zeichnen; Fehler im Meldungsfeld zeigen. */
async function run(msg, action, done = "") {
  try {
    await action();
    renderAdmin();
    $(msg).textContent = done;
  } catch (err) {
    renderAdmin();
    $(msg).innerHTML = errorHtml(err.message);
  }
}

/** Erst der zweite Klick löscht. */
function confirmed(button, question) {
  if (button.dataset.armed) return true;
  button.dataset.armed = "1";
  button.textContent = question;
  button.addEventListener("blur", () => { delete button.dataset.armed; button.textContent = "Löschen"; }, { once: true });
  return false;
}

export function initAdmin() {
  state.userId = settings.get("test-user", "admin");
  fieldForm.elements.type.innerHTML = options(FIELD_TYPES);
  userForm.elements.right.innerHTML = options(RIGHTS);

  $("user").addEventListener("change", (e) => {
    state.userId = e.target.value;
    settings.set("test-user", state.userId);
    showFieldForm(null);
    $("field-msg").textContent = $("user-msg").textContent = "";
    renderAdmin();
  });

  fieldForm.elements.type.addEventListener("change", (e) => { $("options-label").hidden = e.target.value !== "select"; });
  $("field-cancel").addEventListener("click", () => showFieldForm(null));
  fieldForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const el = fieldForm.elements;
    const id = editingId;
    const body = { name: el.name.value.trim(), type: el.type.value, options: el.options.value.split(","), in_table: el.in_table.checked };
    run("field-msg", async () => {
      if (!body.name) throw new Error("Bitte einen Namen eintragen.");
      const saved = id ? await api.updateField(id, body) : await api.createField(body);
      state.fields = id ? state.fields.map((f) => (f.id === id ? saved : f)) : [...state.fields, saved];
      showFieldForm(null);
    }, "Gespeichert.");
  });
  $("field-rows").addEventListener("click", (e) => {
    const button = e.target.closest("[data-action]");
    if (!button) return;
    const id = button.closest("tr").dataset.id;
    if (button.dataset.action === "edit") {
      showFieldForm(state.fields.find((f) => f.id === id));
      fieldForm.elements.name.focus();
    } else if (confirmed(button, "Feld und alle Werte löschen?")) {
      run("field-msg", async () => {
        await api.removeField(id);
        state.fields = state.fields.filter((f) => f.id !== id);
        state.tenders.forEach((t) => { delete t.custom[id]; });
        if (editingId === id) showFieldForm(null);
      }, "Feld gelöscht.");
    }
  });

  userForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const name = userForm.elements.name.value.trim();
    run("user-msg", async () => {
      if (!name) throw new Error("Bitte einen Namen eintragen.");
      state.users = [...state.users, await api.createUser({ name, right: userForm.elements.right.value })];
      userForm.reset();
    }, "Testnutzer angelegt.");
  });
  $("user-rows").addEventListener("change", (e) => {
    const user = state.users.find((u) => u.id === e.target.closest("tr").dataset.id);
    run("user-msg", async () => {
      const saved = await api.updateUser(user.id, { name: user.name, right: e.target.value });
      state.users = state.users.map((u) => (u.id === saved.id ? saved : u));
    }, "Recht geändert.");
  });
  $("user-rows").addEventListener("click", (e) => {
    const button = e.target.closest("[data-action]");
    if (!button || !confirmed(button, "Wirklich löschen?")) return;
    const id = button.closest("tr").dataset.id;
    run("user-msg", async () => {
      await api.removeUser(id);
      state.users = state.users.filter((u) => u.id !== id);
    }, "Testnutzer gelöscht.");
  });
}
