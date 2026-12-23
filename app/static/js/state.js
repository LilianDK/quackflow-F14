// Gemeinsamer Zustand der Oberfläche

export const TYPES = { text: "Text", alnum: "Alphanumerisch", number: "Zahl", date: "Datum", boolean: "Ja/Nein" };

// Wie oft ein Wert im Dokument vorkommt
export const SCOPES = { once: "einmal", multi: "mehrfach", row: "je Position" };

export const state = {
  variables: [],                              // gespeicherte Variablen
  systemPrompt: { prompt: "", default: "" },  // aktueller und Standard-System-Prompt
  results: [],                                // ein Eintrag je Dokument
  kiEntry: null,                              // Dokument, das die KI gerade liest (zeigt den Ententeich)
  selectedId: null,                           // Dokument in der PDF-Ansicht
};
