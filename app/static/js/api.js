// Alle Aufrufe an das Backend an einer Stelle

async function request(path, options = {}) {
  const r = await fetch(path, options);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(detailText(body.detail) || `Fehler ${r.status}`);
  return body;
}

// FastAPI liefert Fehler als Text oder als Liste von Prüffehlern
function detailText(detail) {
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
  return detail;
}

const json = (method, data) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

function form(fields) {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v));
  return { method: "POST", body: fd };
}

export const api = {
  health: () => request("api/health"),
  getVariables: () => request("api/variables"),
  saveVariables: (variables) => request("api/variables", json("PUT", variables)),
  getSystemPrompt: () => request("api/system-prompt"),
  saveSystemPrompt: (prompt, free_format) => request("api/system-prompt", json("PUT", { prompt, free_format })),
  getLLM: () => request("api/llm-settings"),
  saveLLM: (settings) => request("api/llm-settings", json("PUT", settings)),
  resetLLM: () => request("api/llm-settings", { method: "DELETE" }),
  testLLM: (settings) => request("api/llm-settings/test", json("POST", settings)),
  unzip: (file) => request("api/unzip", form({ file })),
  process: (file, method) => request("api/process", form({ file, method })),

  async exportExcel(variables, results) {
    const r = await fetch("api/export", json("POST", { variables, results }));
    if (!r.ok) throw new Error(`Export fehlgeschlagen (${r.status})`);
    const name = (r.headers.get("Content-Disposition") || "").match(/filename="(.+)"/)?.[1] || "extraktion.xlsx";
    return { blob: await r.blob(), name };
  },
};
