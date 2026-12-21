// Gemeinsamer Zustand der Oberfläche

export const TYPES = { text: "Text", alnum: "Alphanumerisch", number: "Zahl", date: "Datum", boolean: "Ja/Nein" };

export const state = {
  variables: [],                              // gespeicherte Variablen
  systemPrompt: { prompt: "", default: "", free_format: false },  // System-Prompt, Standard, eigenes Antwortformat
  results: [],                                // ein Eintrag je Dokument
  selectedId: null,                           // Dokument in der PDF-Ansicht
};
