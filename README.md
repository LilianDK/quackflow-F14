# quackflow-F14

PDF-Extraktion mit On-Prem-LLM.

Weboberfläche zum Hochladen von PDFs. Der Text wird von einem FastAPI-Microservice extrahiert, an ein
On-Prem-LLM (OpenAI-kompatible API, z. B. vLLM, Ollama, LM Studio) geschickt, das die in der Oberfläche
definierten Variablen herausliest. Die Ergebnisse erscheinen als Tabelle und lassen sich als Excel exportieren.

```
Browser ──► app (FastAPI, :8765) ──► extractor (FastAPI, :8001)   PDF → Text
                     │
                     └────────────► On-Prem-LLM  /v1/chat/completions   Text → JSON mit Variablen
                     └── Excel-Export (openpyxl)
```

## Start

```bash
cp .env.example .env        # LLM_BASE_URL und LLM_MODEL anpassen
docker compose up -d --build
```

Dann http://localhost:8765 öffnen. Oben rechts zeigt die Seite, ob Extractor und LLM erreichbar sind.

## Bedienung

1. **Variablen definieren**: Name, Beschreibung (Anweisung ans LLM) und Typ (Text, Alphanumerisch, Zahl, Datum, Ja/Nein).
   Die Definition wird in `data/variables.json` gespeichert.
2. **PDFs hochladen**: per Drag & Drop, auch mehrere. Sie werden nacheinander verarbeitet.
3. **Prüfen**: Rechts wird das PDF angezeigt. Die erkannten Werte sind darin orange markiert, in der Tabelle haben diese Zellen einen orangen Rand.
4. **Excel exportieren**: Blatt „Ergebnisse“ (eine Zeile pro PDF) und Blatt „Variablen“ (die verwendete Definition).

## API

| Dienst    | Endpunkt               | Zweck                                  |
|-----------|------------------------|----------------------------------------|
| extractor | `POST /extract`        | PDF (multipart `file`) → Text je Seite |
| extractor | `POST /highlight`      | PDF + Fundstellen → PDF mit orangen Markierungen |
| app       | `GET/PUT /api/variables` | Variablendefinition lesen/speichern  |
| app       | `POST /api/process`    | PDF → Extractor → LLM → Werte          |
| app       | `POST /api/export`     | Ergebnisse → `.xlsx`                   |
| app       | `GET /api/health`      | Erreichbarkeit von Extractor und LLM   |

Swagger-Doku: http://localhost:8765/docs

## Hinweise

- Eingescannte PDFs ohne Textebene liefern keinen Text (keine OCR enthalten); sie werden als Fehler markiert.
- Lange Dokumente werden nach `LLM_MAX_CHARS` Zeichen abgeschnitten. Den Wert an das Kontextfenster des Modells anpassen.
- Unterstützt der LLM-Server `response_format` nicht, `LLM_JSON_MODE=false` setzen.

## Lokale Entwicklung ohne Docker

```bash
pip install -r extractor/requirements.txt -r app/requirements.txt
(cd extractor && uvicorn main:app --port 8001) &
(cd app && DATA_DIR=../data LLM_BASE_URL=http://localhost:11434/v1 uvicorn main:app --port 8000 --reload)
```

## Methode: KI oder Regex

Über das Auswahlfeld „Methode“ in der Oberfläche:

- **Automatisch** (Standard): erst die KI; ist sie nicht erreichbar oder antwortet fehlerhaft, wird per Regex ausgelesen. Die Tabelle zeigt dann „Regex“ und den Grund.
- **KI**: nur die KI.
- **Keine KI**: nur reguläre Ausdrücke (Regex), die KI wird nicht angefragt.

Pro Variable kann ein regulärer Ausdruck hinterlegt werden (Groß-/Kleinschreibung egal). Enthält er eine Klammergruppe, gilt
nur deren Inhalt als Wert, z. B. `Rechnungsnummer:\s*(\S+)`. Datums-Variablen ohne eigenes Muster nehmen das erste Datum im
Dokument, Variablen mit „IBAN“ im Namen die erste IBAN. Variablen ohne Muster bleiben im Regex-Modus leer.

## Tracing mit Langfuse

Jede Verarbeitung erzeugt in Langfuse einen Trace `process-pdf` mit zwei Schritten:

- `pdf-extract`: Aufruf des Extractors (Seiten, Zeichenzahl, Fehler)
- `llm-extract-variables`: der LLM-Aufruf als Generation, mit Modell, Prompt, Antwort, Token-Verbrauch und Dauer

Aktivieren: in der `.env` `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` und `LANGFUSE_BASE_URL` setzen (selbst gehostetes
Langfuse ab Version 3). Ohne Keys ist das Tracing aus und die App läuft unverändert. Mit `LANGFUSE_LOG_CONTENT=false`
werden keine Dokumentinhalte übertragen, nur Metadaten. Ob das Tracing aktiv ist, zeigt die Statusbox in der Oberfläche.

## Aussehen anpassen

Alle Stellschrauben für das Aussehen stehen in **`app/static/css/theme.css`**. Die übrigen CSS-Dateien verwenden nur diese Variablen, man muss sie also nicht anfassen.

| Was | Variable in `theme.css` |
| --- | --- |
| Schriftart | `--font-sans`, `--font-mono` |
| Schriftgröße insgesamt | `--font-size-root` (alle anderen Größen skalieren mit) |
| Einzelne Schriftgrößen | `--text-xs` … `--text-h1`, `--text-lead`, `--text-brand` |
| Abstände | `--space-1` … `--space-7`, `--page-padding-x`, `--panel-gap`, `--panel-padding-x/y` |
| Ecken und Schatten | `--radius-sm`, `--radius-md`, `--panel-shadow` |
| Breite der PDF-Ansicht | `--viewer-width` |
| Farben hell / dunkel | Abschnitt 5 und 6 (`--primary`, `--text`, `--muted`, `--panel` …) |
| Hintergrundmuster | `--pattern`, `--veil` (Dämpfung), `--pattern-size` |

Nach einer Änderung `docker compose up -d --build` ausführen und die Seite neu laden. Bei lokaler Entwicklung ohne Docker reicht Neuladen.

## Aufbau des Codes

```
app/                      Haupt-API und Oberfläche
  main.py                 API-Endpunkte
  pipeline.py             ein PDF verarbeiten: Text -> KI oder Regex -> Markierung
  llm.py                  Anbindung an die interne KI-Infrastruktur
  regex_extract.py        Extraktion ohne KI
  value_types.py          Variablentypen und Umwandlung der Werte
  archive.py              PDFs aus ZIP-Archiven holen
  extractor_client.py     Aufrufe an den Extractor
  storage.py              Variablen und System-Prompt speichern
  models.py               Datenmodelle der API
  excel.py                Excel-Export
  tracing.py              optionales Langfuse-Tracing
  static/
    index.html            Seitenaufbau
    css/theme.css         Design-Stellschrauben
    css/base.css          Schrift, Buttons, Eingabefelder
    css/layout.css        Kopfzeile, Spalten, Boxen, Handy-Ansicht
    css/components.css    einzelne Bereiche (Variablen, Upload, Tabelle, PDF-Ansicht)
    js/main.js            Einstieg, lädt die übrigen Module
    js/*.js               je Bereich ein Modul (variables, prompt, upload, results, viewer …)
extractor/                Microservice: PDF-Text auslesen und Fundstellen markieren
```

## Lizenz

MIT, siehe [LICENSE](LICENSE).
