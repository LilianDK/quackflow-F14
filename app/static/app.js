const TYPES = { text: "Text", alnum: "Alphanumerisch", number: "Zahl", date: "Datum", boolean: "Ja/Nein" };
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
  $("var-list").innerHTML = draft.length ? `
    <div class="var-row var-head"><span>#</span><span>Name</span><span>Typ</span><span>Regex (optional)</span><span></span></div>
    ${draft.map((v, i) => `
    <div class="var-row">
      <span class="mono var-num">${i + 1}</span>
      <input data-i="${i}" data-k="name" value="${esc(v.name)}" placeholder="z. B. Rechnungsnummer" aria-label="Name der Variable ${i + 1}">
      <select data-i="${i}" data-k="type" aria-label="Typ der Variable ${i + 1}">${Object.entries(TYPES).map(([k, l]) =>
        `<option value="${k}" ${v.type === k ? "selected" : ""}>${l}</option>`).join("")}</select>
      <input class="mono" data-i="${i}" data-k="regex" value="${esc(v.regex || "")}" placeholder="${v.type === "date" ? "Standard: erstes Datum" : /iban/i.test(v.name) ? "Standard: erste IBAN" : "z. B. Rechnungsnr\\.?:\\s*(\\S+)"}" aria-label="Regex der Variable ${i + 1}">
      <button class="icon" data-del="${i}" title="Entfernen" aria-label="Variable ${i + 1} entfernen">✕</button>
    </div>`).join("")}` : '<p class="hint">Noch keine Variablen. Lege mit „+ Variable hinzufügen“ die erste an.</p>';
}

$("var-list").addEventListener("change", (e) => { if (e.target.dataset.k === "type") renderVars(); });
$("var-list").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.dataset.k === "name") { e.preventDefault(); $("add-var").click(); }
});
$("var-list").addEventListener("input", (e) => {
  const { i, k } = e.target.dataset;
  if (i === undefined) return;
  draft[i][k] = e.target.value;
});
$("var-list").addEventListener("click", (e) => {
  if (e.target.dataset.del !== undefined) { draft.splice(+e.target.dataset.del, 1); renderVars(); }
});
$("add-var").onclick = () => {
  draft.push({ name: "", description: "", type: "text", regex: "" }); renderVars();
  const inputs = $("var-list").querySelectorAll('input[data-k="name"]'); inputs[inputs.length - 1].focus();
};

// ---------- Aufklappbare Abschnitte ----------
function setOpen(item, open) {
  const head = item.querySelector(".acc-head"), body = item.querySelector(".acc-body");
  head.setAttribute("aria-expanded", String(open)); body.hidden = !open;
  if (open && item.dataset.acc === "vars") { draft = variables.map((v) => ({ ...v })); renderVars(); $("var-msg").textContent = ""; }
  if (open && item.dataset.acc === "prompt") { $("prompt-text").value = systemPrompt.prompt; $("prompt-msg").textContent = ""; }
  try { const st = JSON.parse(localStorage.getItem("acc") || "{}"); st[item.dataset.acc] = open; localStorage.setItem("acc", JSON.stringify(st)); } catch {}
}
const acc = (name) => document.querySelector(`.acc-item[data-acc="${name}"]`);
document.querySelectorAll(".acc-item").forEach((item) => {
  item.querySelector(".acc-head").onclick = () => setOpen(item, item.querySelector(".acc-body").hidden);
});
function openPanel() { setOpen(acc("vars"), true); }
function closePanel() { setOpen(acc("vars"), false); }
$("vars-cancel").onclick = closePanel;

// ---------- System-Prompt ----------
let systemPrompt = { prompt: "", default: "" };
function renderPromptState() {
  $("prompt-state").textContent = systemPrompt.prompt === systemPrompt.default ? "Standard" : "Angepasst";
}
async function savePrompt(text) {
  const r = await fetch("api/system-prompt", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt: text }) });
  const body = await r.json();
  if (!r.ok) { $("prompt-msg").innerHTML = `<span class="status-err">${esc(body.detail?.[0]?.msg || body.detail)}</span>`; return; }
  systemPrompt = body; $("prompt-text").value = body.prompt; renderPromptState(); reprocessAll();
  $("prompt-msg").innerHTML = '<span class="status-ok">Gespeichert.</span>';
}
$("prompt-save").onclick = () => savePrompt($("prompt-text").value);
$("prompt-reset").onclick = () => savePrompt("");
$("prompt-cancel").onclick = () => setOpen(acc("prompt"), false);

$("save-vars").onclick = async () => {
  const clean = draft.filter((v) => v.name.trim());
  const r = await fetch("api/variables", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(clean) });
  const body = await r.json();
  if (!r.ok) { $("var-msg").innerHTML = `<span class="status-err">${esc(body.detail?.[0]?.msg || body.detail)}</span>`; return; }
  variables = body; renderVars(); renderResults(); closePanel(); reprocessAll();
};

// ---------- Upload & Verarbeitung ----------
const drop = $("drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => handleFiles(e.dataTransfer.files));
$("file-input").addEventListener("change", (e) => { handleFiles(e.target.files); e.target.value = ""; });

async function unzipFile(zip) {
  // ZIP auf dem Server öffnen und die enthaltenen PDFs als Dateien zurückgeben
  const fd = new FormData(); fd.append("file", zip);
  const r = await fetch("api/unzip", { method: "POST", body: fd });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `Fehler ${r.status}`);
  const files = data.files.map((f) => new File([Uint8Array.from(atob(f.pdf_base64), (c) => c.charCodeAt(0))],
    `${zip.name}/${f.filename}`, { type: "application/pdf" }));
  return { files, skipped: data.skipped || [] };
}

function setUploadMsg(html) { const el = $("upload-msg"); el.innerHTML = html; el.hidden = !html; }

async function handleFiles(fileList) {
  const all = [...fileList];
  const isPdf = (f) => f.name.toLowerCase().endsWith(".pdf");
  const isZip = (f) => f.name.toLowerCase().endsWith(".zip");
  if (!all.some((f) => isPdf(f) || isZip(f))) {
    if (all.length) setUploadMsg('<span class="status-err">Bitte PDF-Dateien oder ein ZIP-Archiv mit PDFs auswählen.</span>');
    return;
  }
  if (!variables.length) { openPanel(); $("var-msg").innerHTML = '<span class="status-err">Bitte zuerst mindestens eine Variable definieren.</span>'; return; }
  const files = all.filter(isPdf);
  const notes = [];
  for (const zip of all.filter(isZip)) {
    setUploadMsg(`${esc(zip.name)} wird entpackt …`);
    try {
      const { files: inner, skipped } = await unzipFile(zip);
      files.push(...inner);
      notes.push(`${esc(zip.name)}: ${inner.length} PDF${inner.length === 1 ? "" : "s"} gefunden`
        + (skipped.length ? `, übersprungen: ${skipped.map(esc).join(", ")}` : ""));
    } catch (err) {
      notes.push(`<span class="status-err">${esc(zip.name)}: ${esc(err.message)}</span>`);
    }
  }
  setUploadMsg(notes.join("<br>"));
  if (!files.length) return;
  const entries = files.map((f) => {
    const r = { id: `qf-${String(++seq).padStart(4, "0")}`, filename: f.name, file: f, values: null, error: null, running: true,
      url: URL.createObjectURL(f) };
    results.push(r); return r;
  });
  showPdf(entries[0]);
  renderResults();
  await processEntries(entries);
}

let queue = Promise.resolve();
function processEntries(entries) {
  // Aufträge nacheinander abarbeiten, um die KI nicht zu überlasten
  queue = queue.then(async () => {
    for (const entry of entries) {
      if (!results.includes(entry)) continue;  // inzwischen geleert
      entry.running = true; renderResults();
      const fd = new FormData(); fd.append("file", entry.file); fd.append("method", $("method").value);
      try {
        const r = await fetch("api/process", { method: "POST", body: fd });
        const body = await r.json();
        Object.assign(entry, { values: null, error: null, note: null, found: [], method: null },
          r.ok ? body : { error: body.detail || `HTTP ${r.status}` });
        // PDF mit orangen Markierungen anzeigen, sonst das Original
        const bytes = entry.pdf_base64 ? Uint8Array.from(atob(entry.pdf_base64), (c) => c.charCodeAt(0)) : null;
        delete entry.pdf_base64;
        const previous = entry.url;
        entry.url = URL.createObjectURL(bytes ? new Blob([bytes], { type: "application/pdf" }) : entry.file);
        if (selectedId === entry.id) showPdf(entry);
        setTimeout(() => URL.revokeObjectURL(previous), 1000);
      } catch (err) { entry.error = String(err); }
      entry.running = false;
      renderResults();
    }
  });
  return queue;
}

// Nach Änderung von Variablen oder System-Prompt alle vorhandenen Dokumente neu auswerten
function reprocessAll() {
  const todo = results.filter((r) => !r.running && r.file);
  if (todo.length) { todo.forEach((r) => (r.running = true)); renderResults(); processEntries(todo); }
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
      : r.error ? `<span class="status-err">${esc(r.error)}</span>`
      : `<span class="status-ok">OK</span> <span class="method-tag mono">${r.method === "regex" ? "Regex" : "KI"}</span>`
        + (r.note ? `<span class="status-note">${esc(r.note)}</span>` : "");
    const sub = r.page_count ? `${r.page_count} ${r.page_count === 1 ? "Seite" : "Seiten"}` : "";
    return `<tr class="clickable${r.id === selectedId ? " selected" : ""}" data-id="${r.id}"><td class="id">${r.id}</td><td class="file"><strong>${esc(r.filename)}</strong><span class="sub">${sub}</span></td>${
      variables.map((v) => {
        const hit = (r.found || []).includes(v.name);
        return `<td${hit ? ' class="hit" title="Im PDF orange markiert"' : ""}>${r.values ? fmt(r.values[v.name], v.type) : ""}</td>`;
      }).join("")}<td>${status}</td></tr>`;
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
  // iframe jedes Mal neu anlegen: der PDF-Viewer lädt einen geänderten src nicht immer zuverlässig neu
  const old = $("viewer-frame");
  const frame = old.cloneNode(false);
  frame.removeAttribute("src");
  frame.hidden = !r;
  if (r) frame.src = r.url + "#view=FitH&navpanes=0";
  old.replaceWith(frame);
  document.querySelectorAll("#res-rows tr").forEach((tr) => tr.classList.toggle("selected", tr.dataset.id === selectedId));
}
$("res-rows").addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-id]");
  if (tr) showPdf(results.find((r) => r.id === tr.dataset.id));
});

$("export").onclick = async () => {
  const done = results.filter((r) => !r.running).map(({ url, found, file, ...rest }) => rest);
  const r = await fetch("api/export", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ variables, results: done }) });
  const blob = await r.blob();
  const name = (r.headers.get("Content-Disposition") || "").match(/filename="(.+)"/)?.[1] || "extraktion.xlsx";
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  a.click(); URL.revokeObjectURL(a.href);
};

// ---------- Methode (KI / Regex / Automatisch) ----------
try { const m = localStorage.getItem("method"); if (m) $("method").value = m; } catch {}
$("method").onchange = () => { try { localStorage.setItem("method", $("method").value); } catch {} };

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
  systemPrompt = await (await fetch("api/system-prompt")).json(); renderPromptState();
  try {
    const st = JSON.parse(localStorage.getItem("acc") || "{}");
    Object.entries(st).forEach(([k, open]) => acc(k) && setOpen(acc(k), open));
  } catch {}
  renderVars(); renderResults(); checkHealth();
})();
