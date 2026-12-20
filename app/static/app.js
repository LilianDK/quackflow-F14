const TYPES = { text: "Text", number: "Zahl", date: "Datum", boolean: "Ja/Nein" };
let variables = [];   // gespeicherter Stand
let draft = [];       // Bearbeitungsstand im Panel
let results = [];
let seq = 0;
let selectedId = null;

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---------- Status ----------
async function checkHealth() {
  const box = $("health");
  try {
    const h = await (await fetch("api/health")).json();
    if (h.version) $("version").textContent = "v" + h.version;
    if (h.llm === "model_missing") {
      box.className = "notice warn";
      box.innerHTML = `Das Modell <code>${esc(h.llm_model)}</code> fehlt im LLM-Server. Bitte einmal <code>ollama pull ${esc(h.llm_model)}</code> ausführen`
        + ` oder in der <code>.env</code> bei <code>LLM_MODEL</code> ein vorhandenes Modell eintragen. Verfügbar: ${(h.llm_models || []).map((m) => `<code>${esc(m)}</code>`).join(", ") || "keine"}.`;
      return;
    }
    const ok = h.extractor === "ok" && h.llm === "ok";
    const tracing = h.tracing ? " · Tracing: Langfuse" : "";
    box.className = "notice" + (ok ? "" : " warn");
    box.innerHTML = ok
      ? `Bereit: Extractor ok · LLM <code>${esc(h.llm_model)}</code> erreichbar${tracing}.`
      : `Eingeschränkt: Extractor ${esc(h.extractor)} · LLM <code>${esc(h.llm_model)}</code> ${esc(h.llm)}. Bitte <code>LLM_BASE_URL</code> in der <code>.env</code> prüfen.`;
  } catch { box.className = "notice warn"; box.textContent = "Backend nicht erreichbar."; }
}

// ---------- Variablen-Panel ----------
function renderVars() {
  $("var-count").textContent = variables.length;
  $("var-list").innerHTML = draft.map((v, i) => `
    <div class="section-label"><span>▾ ${i + 1} · ${esc(v.name || "neue Variable")}</span>
      <button class="ghost" data-del="${i}">Entfernen</button></div>
    <div class="field-row">
      <div class="field"><label>Name <span class="req">*</span></label>
        <input data-i="${i}" data-k="name" value="${esc(v.name)}" placeholder="z. B. Rechnungsnummer"></div>
      <div class="field"><label>Typ <span class="req">*</span></label>
        <select data-i="${i}" data-k="type">${Object.entries(TYPES).map(([k, l]) =>
          `<option value="${k}" ${v.type === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    </div>
    <div class="field"><label>Beschreibung (Anweisung ans LLM)</label>
      <textarea data-i="${i}" data-k="description" placeholder="Was genau soll extrahiert werden?">${esc(v.description)}</textarea></div>
  `).join("");
}

$("var-list").addEventListener("input", (e) => {
  const { i, k } = e.target.dataset;
  if (i === undefined) return;
  draft[i][k] = e.target.value;
  if (k === "name") e.target.closest(".field-row").previousElementSibling.querySelector("span").textContent = `▾ ${+i + 1} · ${e.target.value || "neue Variable"}`;
});
$("var-list").addEventListener("click", (e) => {
  if (e.target.dataset.del !== undefined) { draft.splice(+e.target.dataset.del, 1); renderVars(); }
});
$("add-var").onclick = () => {
  draft.push({ name: "", description: "", type: "text" }); renderVars();
  const inputs = $("var-list").querySelectorAll('input[data-k="name"]'); inputs[inputs.length - 1].focus();
};

function openPanel() {
  draft = variables.map((v) => ({ ...v })); renderVars(); $("var-msg").textContent = "";
  $("vars-box").hidden = false; $("vars-btn").setAttribute("aria-expanded", "true");
}
function closePanel() {
  $("vars-box").hidden = true; $("vars-btn").setAttribute("aria-expanded", "false");
}
$("vars-btn").onclick = () => ($("vars-box").hidden ? openPanel() : closePanel());
$("vars-cancel").onclick = closePanel;

$("save-vars").onclick = async () => {
  const clean = draft.filter((v) => v.name.trim());
  const r = await fetch("api/variables", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(clean) });
  const body = await r.json();
  if (!r.ok) { $("var-msg").innerHTML = `<span class="status-err">${esc(body.detail?.[0]?.msg || body.detail)}</span>`; return; }
  variables = body; renderVars(); renderResults(); closePanel();
};

// ---------- Upload & Verarbeitung ----------
const drop = $("drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => handleFiles(e.dataTransfer.files));
$("upload-btn").onclick = () => $("file-input").click();
$("file-input").addEventListener("change", (e) => { handleFiles(e.target.files); e.target.value = ""; });

async function handleFiles(fileList) {
  const files = [...fileList].filter((f) => f.name.toLowerCase().endsWith(".pdf"));
  if (!files.length) return;
  if (!variables.length) { openPanel(); $("var-msg").innerHTML = '<span class="status-err">Bitte zuerst mindestens eine Variable definieren.</span>'; return; }
  const entries = files.map((f) => {
    const r = { id: `qf-${String(++seq).padStart(4, "0")}`, filename: f.name, values: null, error: null, running: true,
      url: URL.createObjectURL(f) };
    results.push(r); return [f, r];
  });
  showPdf(entries[0][1]);
  renderResults();
  for (const [file, entry] of entries) {  // nacheinander, um das LLM nicht zu überlasten
    const fd = new FormData(); fd.append("file", file);
    try {
      const r = await fetch("api/process", { method: "POST", body: fd });
      const body = await r.json();
      Object.assign(entry, r.ok ? body : { error: body.detail || `HTTP ${r.status}` });
    } catch (err) { entry.error = String(err); }
    entry.running = false;
    renderResults();
  }
}

// ---------- Ergebnisse ----------
function fmt(v, type) {
  if (v === null || v === undefined) return '<span class="null">–</span>';
  if (type === "boolean") return v ? "Ja" : "Nein";
  if (type === "date" && /^\d{4}-\d{2}-\d{2}$/.test(v)) { const [y, m, d] = v.split("-"); return `${d}.${m}.${y}`; }
  return esc(v);
}

function renderResults() {
  $("res-head").innerHTML = `<tr><th>ID</th><th>Datei</th>${variables.map((v) => `<th>${esc(v.name)}</th>`).join("")}<th>Status</th></tr>`;
  $("res-rows").innerHTML = results.map((r) => {
    const status = r.running ? '<span class="status-run">läuft …</span>'
      : r.error ? `<span class="status-err">${esc(r.error)}</span>` : '<span class="status-ok">OK</span>';
    const sub = r.page_count ? `${r.page_count} ${r.page_count === 1 ? "Seite" : "Seiten"}` : "";
    return `<tr class="clickable${r.id === selectedId ? " selected" : ""}" data-id="${r.id}"><td class="id">${r.id}</td><td class="file"><strong>${esc(r.filename)}</strong><span class="sub">${sub}</span></td>${
      variables.map((v) => `<td>${r.values ? fmt(r.values[v.name], v.type) : ""}</td>`).join("")}<td>${status}</td></tr>`;
  }).join("");
  $("doc-count").textContent = results.length;
  $("empty").style.display = results.length ? "none" : "";
  document.querySelector(".table-wrap").style.display = results.length ? "" : "none";
  $("export").disabled = !results.some((r) => !r.running);
}

$("clear").onclick = () => {
  results.filter((r) => !r.running).forEach((r) => URL.revokeObjectURL(r.url));
  results = results.filter((r) => r.running);
  if (!results.some((r) => r.id === selectedId)) showPdf(null);
  renderResults();
};

// ---------- PDF-Ansicht ----------
function showPdf(r) {
  selectedId = r ? r.id : null;
  $("viewer-title").textContent = r ? r.filename : "–";
  $("viewer-id").textContent = r ? r.id : "";
  $("viewer-empty").hidden = !!r;
  $("viewer-frame").hidden = !r;
  if (r) $("viewer-frame").src = r.url + "#view=FitH&navpanes=0";
  else $("viewer-frame").removeAttribute("src");
  document.querySelectorAll("#res-rows tr").forEach((tr) => tr.classList.toggle("selected", tr.dataset.id === selectedId));
}
$("res-rows").addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-id]");
  if (tr) showPdf(results.find((r) => r.id === tr.dataset.id));
});

$("export").onclick = async () => {
  const done = results.filter((r) => !r.running);
  const r = await fetch("api/export", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ variables, results: done }) });
  const blob = await r.blob();
  const name = (r.headers.get("Content-Disposition") || "").match(/filename="(.+)"/)?.[1] || "extraktion.xlsx";
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  a.click(); URL.revokeObjectURL(a.href);
};

// ---------- Dark/Light Mode ----------
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  $("theme-toggle").textContent = t === "dark" ? "☀ Hell" : "☾ Dunkel";
}
$("theme-toggle").onclick = () => {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("theme", t); } catch {}
  applyTheme(t);
};
applyTheme(document.documentElement.dataset.theme || "light");

// ---------- Start ----------
(async () => {
  variables = await (await fetch("api/variables")).json();
  renderVars(); renderResults(); checkHealth();
})();
