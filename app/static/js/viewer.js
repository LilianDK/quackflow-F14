// PDF-Ansicht rechts
import { $ } from "./dom.js";
import { state } from "./state.js";

export function showPdf(entry) {
  state.selectedId = entry ? entry.id : null;
  $("viewer-title").textContent = entry ? entry.filename : "–";
  $("viewer-id").textContent = entry ? entry.id : "";
  $("viewer-empty").hidden = !!entry;

  // iframe jedes Mal neu anlegen: der PDF-Viewer lädt einen geänderten src nicht immer zuverlässig neu
  const old = $("viewer-frame");
  const frame = old.cloneNode(false);
  frame.removeAttribute("src");
  frame.hidden = !entry;
  if (entry) frame.src = entry.url + "#view=FitH&navpanes=0";
  old.replaceWith(frame);

  document.querySelectorAll("#res-rows tr").forEach((tr) => tr.classList.toggle("selected", tr.dataset.id === state.selectedId));
}
