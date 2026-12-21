// Gemeinsamer Zustand der Oberfläche
export const STATUS = { entdeckt: "Entdeckt", evaluierung: "In Evaluierung", bid: "Bid", no_bid: "No-Bid" };

export const PHASES = { forming: "Forming", storming: "Storming", norming: "Norming", performing: "Performing" };
export const FIELD_TYPES = { text: "Text", number: "Zahl", date: "Datum", boolean: "Ja/Nein", select: "Auswahl" };
export const RIGHTS = { sehen: "Felder sehen", anlegen: "Felder sehen und anlegen" };

export const state = {
  fields: [],                          // vom Admin definierte Felder
  users: [],
  userId: "admin",                     // gewählter Testnutzer, noch keine Anmeldung
  tenders: [],
  selectedId: null,                    // null = nichts gewählt oder neuer Eintrag
  filter: "aktuell",
  search: "",
  sort: { key: "deadline", dir: 1 },
};
