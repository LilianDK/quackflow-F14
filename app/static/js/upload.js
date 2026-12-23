// Upload von PDFs und ZIP-Archiven, Verarbeitung nacheinander, Neuauswertung
import { $, esc, base64ToBytes, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { setOpen } from "./accordion.js";
import { renderResults } from "./results.js";
import { showPdf } from "./viewer.js";

let seq = 0;
let queue = Promise.resolve();

const isPdf = (f) => f.name.toLowerCase().endsWith(".pdf");
const isZip = (f) => f.name.toLowerCase().endsWith(".zip");

function setUploadMsg(html) { const el = $("upload-msg"); el.innerHTML = html; el.hidden = !html; }

/** ZIP auf dem Server öffnen und die enthaltenen PDFs als Dateien zurückgeben. */
async function unzip(zip) {
  const data = await api.unzip(zip);
  const files = data.files.map((f) => new File([base64ToBytes(f.pdf_base64)], `${zip.name}/${f.filename}`, { type: "application/pdf" }));
  return { files, skipped: data.skipped || [] };
}

async function collectPdfs(all) {
  const files = all.filter(isPdf);
  const notes = [];
  for (const zip of all.filter(isZip)) {
    setUploadMsg(`${esc(zip.name)} wird entpackt …`);
    try {
      const { files: inner, skipped } = await unzip(zip);
      files.push(...inner);
      notes.push(`${esc(zip.name)}: ${inner.length} PDF${inner.length === 1 ? "" : "s"} gefunden`
        + (skipped.length ? `, übersprungen: ${skipped.map(esc).join(", ")}` : ""));
    } catch (err) {
      notes.push(errorHtml(`${zip.name}: ${err.message}`));
    }
  }
  setUploadMsg(notes.join("<br>"));
  return files;
}

async function handleFiles(fileList) {
  const all = [...fileList];
  if (!all.some((f) => isPdf(f) || isZip(f))) {
    if (all.length) setUploadMsg(errorHtml("Bitte PDF-Dateien oder ein ZIP-Archiv mit PDFs auswählen."));
    return;
  }
  if (!state.variables.length) {
    setOpen("vars", true);
    $("var-msg").innerHTML = errorHtml("Bitte zuerst mindestens eine Variable definieren.");
    return;
  }
  const files = await collectPdfs(all);
  if (!files.length) return;
  const entries = files.map((file) => ({
    id: `qf-${String(++seq).padStart(4, "0")}`, filename: file.name, file,
    url: URL.createObjectURL(file), values: null, error: null, running: true,
  }));
  state.results.push(...entries);
  showPdf(entries[0]);
  renderResults();
  await processEntries(entries);
}

async function processOne(entry) {
  const method = $("method").value;
  entry.running = true;
  state.kiRunning = method !== "regex";
  renderResults();
  Object.assign(entry, { values: null, rows: null, error: null, note: null, found: [], method: null });
  let pdf = null;
  try {
    const { pdf_base64, ...body } = await api.process(entry.file, method);
    Object.assign(entry, body);
    if (pdf_base64) pdf = new Blob([base64ToBytes(pdf_base64)], { type: "application/pdf" });
  } catch (err) {
    entry.error = err.message;
  }
  // PDF mit orangen Markierungen anzeigen, sonst das Original
  const previous = entry.url;
  entry.url = URL.createObjectURL(pdf || entry.file);
  if (state.selectedId === entry.id) showPdf(entry);
  setTimeout(() => URL.revokeObjectURL(previous), 1000);
  entry.running = false;
  state.kiRunning = false;
  renderResults();
}

/** Dokumente nacheinander verarbeiten, damit die KI nicht überlastet wird. */
function processEntries(entries) {
  queue = queue.then(async () => {
    for (const entry of entries) {
      if (state.results.includes(entry)) await processOne(entry);  // inzwischen geleerte überspringen
    }
  });
  return queue;
}

/** Nach Änderung von Variablen oder System-Prompt alle vorhandenen Dokumente neu auswerten. */
export function reprocessAll() {
  const todo = state.results.filter((r) => !r.running && r.file);
  if (!todo.length || !state.variables.length) return;
  todo.forEach((r) => { r.running = true; });
  renderResults();
  processEntries(todo);
}

export function initUpload() {
  const drop = $("drop");
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => handleFiles(e.dataTransfer.files));
  $("file-input").addEventListener("change", (e) => { handleFiles(e.target.files); e.target.value = ""; });
}
