// Gemeinsamer Zustand der Oberfläche

export const TYPES = { text: "Text", alnum: "Alphanumerisch", number: "Zahl", date: "Datum", boolean: "Ja/Nein" };

// Wie oft ein Wert im Dokument vorkommt
export const SCOPES = { once: "einmal", multi: "mehrfach", row: "je Position" };

export const state = {
  language: "de",                             // Sprache der geladenen Texte: Umschalten ändert ungespeicherte Eingaben nicht
  variables: [],                              // gespeicherte Variablen
  systemPrompt: { prompt: "", default: "" },  // aktueller und Standard-System-Prompt
  profiles: [],                               // gespeicherte Profile, ein Eintrag je Version
  activeProfileId: null,                      // geladene Profilversion
  results: [],                                // ein Eintrag je Dokument
  kiRunning: false,                           // die KI liest gerade ein Dokument (Enten laufen)
  selectedId: null,                           // Dokument in der PDF-Ansicht
};
