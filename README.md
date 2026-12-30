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

Voraussetzung sind Docker Desktop und ein kostenloses Docker-Konto: Die Basis-Images sind
[Docker Hardened Images](https://docs.docker.com/dhi/) von `dhi.io` und brauchen eine Anmeldung.

```bash
docker login dhi.io         # einmalig, mit der Docker-ID
cp .env.example .env        # optional: LLM_BASE_URL und LLM_MODEL vorbelegen
docker compose up -d --build
```

Dann http://localhost:8765 öffnen. Oben rechts zeigt die Seite, ob Extractor und LLM erreichbar sind.

Die Container laufen ohne Root-Rechte. Unter Linux ohne Docker Desktop in der `.env` `APP_USER=<uid>:<gid>` auf den
Besitzer des Projektordners setzen, sonst kann die App nicht in `data/` schreiben.

## Bedienung

1. **Variablen definieren**: Name, Beschreibung (Anweisung ans LLM) und Typ (Text, Alphanumerisch, Zahl, Datum, Ja/Nein).
   Die Definition gilt für den eigenen Browser (siehe „Extraction Profile“).
2. **PDFs hochladen**: per Drag & Drop, auch mehrere. Sie werden nacheinander verarbeitet.
3. **Prüfen**: Rechts wird das PDF angezeigt. Die erkannten Werte sind darin orange markiert, in der Tabelle haben diese Zellen einen orangen Rand.
4. **Excel exportieren**: Blatt „Ergebnisse“ (eine Zeile pro PDF, Position oder Kombination) und Blatt „Variablen“ (die verwendete Definition).

## API

| Dienst    | Endpunkt               | Zweck                                  |
|-----------|------------------------|----------------------------------------|
| extractor | `POST /extract`        | PDF (multipart `file`) → Text je Seite |
| extractor | `POST /highlight`      | PDF + Fundstellen → PDF mit orangen Markierungen |
| app       | `GET/PUT /api/variables` | Variablendefinition lesen/speichern  |
| app       | `GET/POST /api/profiles` | Profile auflisten, neues Profil speichern |
| app       | `POST /api/profiles/new` | neu beginnen: leere Variablen, Standard-Prompt |
| app       | `POST /api/profiles/{id}/versions` | aktuelle Einstellungen als nächste Version speichern |
| app       | `POST /api/profiles/{id}/versions/{n}/load` | Version in die eigenen Einstellungen laden |
| app       | `PUT /api/profiles/{id}/archived` | Profil archivieren oder wiederherstellen |
| app       | `POST /api/process`    | PDF → Extractor → LLM → Werte          |
| app       | `POST /api/export`     | Ergebnisse → `.xlsx`                   |
| app       | `GET /api/health`      | Erreichbarkeit von Extractor und LLM   |
| app       | `POST /api/unzip`      | ZIP → enthaltene PDFs                  |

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

## Tabellen mit mehreren Positionen

Unter „Variablen verwalten“ legt die Spalte „Vorkommen“ fest, wie oft ein Wert im Dokument steht:

| Vorkommen | Bedeutung | Beispiel |
|---|---|---|
| einmal | ein Wert je Dokument, steht in jeder Zeile | Abrufnummer |
| mehrfach | mehrere Werte je Dokument, jeder gilt für alle Positionen | Projekt-IDs |
| je Position | eigener Wert je Tabellenzeile | Leistungskategorie, Menge, Einzelpreis |

Ergebnistabelle und Excel enthalten eine Zeile je Kombination: zwei Projekt-IDs und drei Positionen ergeben sechs Zeilen.
Beträge je Position stehen dann mehrmals da, eine einfache Summe über die Spalte wäre zu hoch. Per Regex nimmt „mehrfach“
alle verschiedenen Treffer des Musters (z. B. `P-\d+`), „je Position“ ordnet den n-ten Treffer der n-ten Zeile zu.

Der „Hinweis für die KI“ je Variable und der System-Prompt erklären der KI, was gemeint ist (z. B. „netto, nicht
brutto“ oder „Summenzeilen ignorieren“). Das Antwortformat ergänzt die App selbst, es gehört nicht in den Prompt.

## Extraction Profile

Ein Profil enthält Variablen und System-Prompt für eine Art von PDF, dazu Kunde, Name, Beschreibung, Ersteller, Datum und das
LLM, mit dem es erprobt wurde. Das LLM ist eine Angabe: Läuft gerade ein anderes Modell, zeigt die App einen Hinweis.

- Profile sind für alle sichtbar. Jede Änderung ergibt die nächste Version, gespeicherte Versionen werden nie überschrieben.
- Laden und Bearbeiten betrifft nur den eigenen Browser. Die App hat keine Anmeldung: Die Oberfläche erzeugt eine zufällige
  Kennung und schickt sie als Header `X-Workspace` mit. Sie trennt Einstellungen und ist kein Zugriffsschutz. Wer die
  Browserdaten löscht oder den Browser wechselt, beginnt mit den Startwerten und lädt sein Profil neu.
- Startwerte sind die gemeinsamen Dateien `variables.json` und `system_prompt.txt`. API-Aufrufe ohne `X-Workspace`
  lesen und ändern genau diese.

Ablage im Datenordner: `profiles.json` (alle Profile) und `workspaces/<Kennung>/` (Einstellungen je Browser).

## Versionsnummer und Release Notes

Die Versionsnummer steht in `app/VERSION` und wird bei jeder Änderung hochgezählt. Die Release Notes stehen in
`app/RELEASE_NOTES.md` (neueste Version oben, `## <Version>` als Überschrift, Stichpunkte mit `- `). Sie erscheinen
in der App beim Klick auf das Info-Symbol neben der Versionsnummer.

## Tracing mit Langfuse

Jede Verarbeitung erzeugt in Langfuse einen Trace `process-pdf` mit zwei Schritten:

- `pdf-extract`: Aufruf des Extractors (Seiten, Zeichenzahl, Fehler)
- `llm-extract-variables`: der LLM-Aufruf als Generation, mit Modell, Prompt, Antwort, Token-Verbrauch und Dauer

Aktivieren: in der `.env` `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` und `LANGFUSE_BASE_URL` setzen (selbst gehostetes
Langfuse ab Version 3). Ohne Keys ist das Tracing aus und die App läuft unverändert. Mit `LANGFUSE_LOG_CONTENT=false`
werden keine Dokumentinhalte übertragen, nur Metadaten. Ob das Tracing aktiv ist, zeigt die Statusbox in der Oberfläche.

## Lokales LLM anschließen

Die App spricht mit jedem Server, der die OpenAI-kompatible Schnittstelle (`/v1/chat/completions`, `/v1/models`) anbietet,
z. B. Ollama, LM Studio, vLLM oder llama.cpp. Eingestellt wird das ausschließlich über die `.env` bzw. Umgebungsvariablen
(`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_JSON_MODE`, `LLM_VERIFY_TLS`), im Cluster über die Helm-Werte `llm.*`.
Die Statusbox oben zeigt, ob Server und Modell erreichbar sind.

| Wo läuft das Modell? | Adresse |
| --- | --- |
| Ollama auf demselben Rechner | `http://host.docker.internal:11434/v1` |
| LM Studio auf demselben Rechner | `http://host.docker.internal:1234/v1` |
| Ollama als Container in diesem Projekt | `http://ollama:11434/v1` (siehe unten) |
| Server im internen Netz | z. B. `https://llm.intern.example/v1` |

Ollama als Container mitstarten:

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull gemma4
```

Dieser Container (gehärtetes Image) nutzt nur die CPU. Mit Grafikkarte Ollama direkt auf dem Rechner starten und wie
oben anschließen. Wer ihn schon vor Version 1.16.1 genutzt hat, muss das Modell einmal neu laden; das alte Volume
`quackflow-f14_ollama` kann danach weg.

**Ollama und lange Dokumente:** Ollama arbeitet standardmäßig mit einem kleinen Kontextfenster (je nach Version 2048 bis 4096 Tokens)
und kürzt längere Prompts ohne Fehlermeldung. Dann findet die KI kaum noch Werte. Abhilfe: Ollama mit größerem Kontext starten,
z. B. `OLLAMA_CONTEXT_LENGTH=16384`, oder `LLM_MAX_CHARS` verkleinern. Die App zeigt in der Statusspalte einen Hinweis, wenn sie eine Kürzung erkennt.

**Selbstsigniertes oder internes Zertifikat:** Meldet die App, dass das Zertifikat des KI-Servers nicht anerkannt wird, wie bei
firefly-ARC in der `.env` `LLM_VERIFY_TLS=false` setzen, im Cluster als Parameter im Argo-CD-Manifest:

```yaml
helm:
  parameters:
    - name: llm.verifyTls   # nur bei selbstsignierten Zertifikaten im eigenen Netz
      value: "false"
```

Die Verbindung bleibt verschlüsselt, die App prüft dann aber nicht mehr, ob wirklich der eigene KI-Server antwortet.

## Docker Hub

Fertige Images: `<benutzer>/quackflow-f14-app` und `<benutzer>/quackflow-f14-extractor`.

**Automatisch über GitHub Actions** (`.github/workflows/docker-hub.yml`): Einmalig im GitHub-Repository unter
*Settings > Secrets and variables > Actions* die Secrets `DOCKERHUB_USERNAME` und `DOCKERHUB_TOKEN`
(Docker Hub > Account Settings > Personal access tokens, Recht „Read & Write“) anlegen.
Danach wird bei jedem Push auf `main` das Tag `latest` hochgeladen, bei einem Git-Tag wie `v1.1.0` zusätzlich `1.1.0`.
Bei Pull Requests werden die Images nur gebaut und geprüft.

Derselbe Token meldet auch bei `dhi.io` an. Vor dem Hochladen startet der Workflow beide Images mit den
Sicherheitseinstellungen des Clusters und verarbeitet ein Beispiel-PDF (`tools/image_test.sh`, läuft auch lokal).

**Von Hand:**

```bash
docker login
docker login dhi.io
DOCKERHUB_USER=<benutzer> docker compose build
DOCKERHUB_USER=<benutzer> docker compose push app extractor
```

**Starten mit den fertigen Images** (ohne selbst zu bauen):

```bash
DOCKERHUB_USER=<benutzer> docker compose -f docker-compose.yml -f docker-compose.hub.yml up -d
```

## Kubernetes mit Helm und Argo CD

Der Chart liegt in [`charts/quackflowf14`](charts/quackflowf14), aufgebaut wie bei app-portal.

```
 push ──▶ GitHub (LilianDK/quackflow-F14)
            │
            ├─ docker-hub.yml: Images bauen ──▶ Docker Hub  <benutzer>/quackflow-f14-app|extractor:sha-xxxxxxx
            │                  └─ schreibt Image-Namen und Tag in charts/quackflowf14/values-prod.yaml (Commit)
            │
            ├─ chart.yml: helm lint/template mit values-prod.yaml
            │
            └─ charts/quackflowf14  +  values-prod.yaml
                  ▲
                  └── Argo CD synct ──▶ Namespace quackflowf14:
                         HTTPRoute (Plattform) ─▶ Service ─▶ Deployment app ─▶ Service ─▶ Deployment extractor
                                                                 └─ PVC data (Profile, Einstellungen)
```

* **Werte für den Cluster** stehen in [`values-prod.yaml`](charts/quackflowf14/values-prod.yaml), vor allem
  `llm.baseUrl` und `llm.model`.
* **Image-Tag** setzt der Workflow nach jedem Build auf `main` automatisch. Rollback = Git-Revert.
* **Datenspeicher:** ein PVC (`persistence.*`), deshalb läuft die App mit genau einem Pod. Das PVC bleibt erhalten, wenn die App gelöscht wird.
* **Sicherheit:** Container laufen ohne Root-Rechte mit schreibgeschütztem Dateisystem (nur `/data` und `/tmp` beschreibbar).
  Die Images sind gehärtet: keine Shell, kein Paketmanager. `kubectl exec … sh` geht deshalb nicht, stattdessen `kubectl debug` verwenden.
* **Zugriff von außen:** wie bei app-portal über die HTTPRoute der Plattform auf den Service `quackflowf14` (Port 80).

### Einrichtung in Argo CD (UI)

| Feld | Wert |
|---|---|
| Application Name | `quackflowf14` |
| Project | `default` (bzw. dein Projekt) |
| Sync Policy | Automatic, Prune Resources, Self Heal |
| Sync Options | Auto-Create Namespace |
| Repository URL | `https://github.com/LilianDK/quackflow-F14.git` |
| Revision | `main` |
| Path | `charts/quackflowf14` |
| Cluster URL | `https://kubernetes.default.svc` |
| Namespace | `quackflowf14` |
| Helm → Values Files | `values-prod.yaml` |

[`argocd/application.yaml`](argocd/application.yaml) ist dasselbe als YAML.

### Geheime Werte (optional)

API-Schlüssel für die KI und Langfuse-Keys gehören nicht ins öffentliche Repo. Bei Bedarf vor dem ersten Sync anlegen:

```powershell
kubectl create namespace quackflowf14
kubectl -n quackflowf14 create secret generic quackflowf14-secrets --from-literal=LLM_API_KEY=... --from-literal=LANGFUSE_PUBLIC_KEY=... --from-literal=LANGFUSE_SECRET_KEY=...
```

Fehlt das Secret, startet die App trotzdem, nur ohne diese Werte. Sind die Docker-Hub-Images privat, zusätzlich ein Pull-Secret anlegen und unter `imagePullSecrets` eintragen.

### Lokal prüfen

```bash
helm lint charts/quackflowf14 -f charts/quackflowf14/values-prod.yaml --strict
helm template quackflowf14 charts/quackflowf14 -f charts/quackflowf14/values-prod.yaml
```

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
| Entenmarsch (Warteanimation) | `--duck-…` (Enten), `--flag…` (Flagge) |
| Hintergrundmuster | `--pattern`, `--veil` (Dämpfung), `--pattern-size` |

Nach einer Änderung `docker compose up -d --build` ausführen und die Seite neu laden. Bei lokaler Entwicklung ohne Docker reicht Neuladen.

## Aufbau des Codes

```
app/                      Haupt-API und Oberfläche
  main.py                 API-Endpunkte
  pipeline.py             ein PDF verarbeiten: Text -> KI oder Regex -> Markierung
  llm/prompts.py          was an die KI geht (System-Prompt, Aufgabe, Antwortschema)
  llm/answer.py           was zurückkommt (JSON lösen, Werte den Variablen zuordnen)
  llm/api_key.py          API-Schlüssel bereinigen, Hinweise bei abgelehntem Zugriff
  llm/client.py           HTTP-Aufrufe an die KI, Verbindungstest, Fehlertexte
  regex_extract.py        Extraktion ohne KI
  value_types.py          Variablentypen und Umwandlung der Werte
  archive.py              PDFs aus ZIP-Archiven holen
  extractor_client.py     Aufrufe an den Extractor
  storage.py              Variablen und System-Prompt je Browser speichern, KI-Verbindung aus der .env
  profiles.py             Profile mit Kunde und Versionen
  models.py               Datenmodelle der API
  excel.py                Excel-Export
  tracing.py              optionales Langfuse-Tracing
  VERSION, RELEASE_NOTES.md  Versionsnummer und Release Notes (Info-Symbol in der Kopfzeile)
  tests/                  Tests (KI und Extractor werden simuliert)
  static/
    index.html            Seitenaufbau
    css/theme.css         Design-Stellschrauben
    css/base.css          Schrift, Buttons, Eingabefelder
    css/layout.css        Kopfzeile, Spalten, Boxen, Handy-Ansicht
    css/parade.css        Entenmarsch: Warteanimation während eines KI-Laufs
    css/components.css    einzelne Bereiche (Variablen, Upload, Tabelle, PDF-Ansicht)
    css/profiles.css      Extraction Profile
    js/main.js            Einstieg, lädt die übrigen Module
    js/*.js               je Bereich ein Modul (variables, prompt, upload, results, viewer …)
extractor/                Microservice: PDF-Text auslesen und Fundstellen markieren
  main.py                 API-Endpunkte (/extract, /highlight)
  highlight.py            Fundstellen suchen und orange markieren
  tests/                  Tests mit erzeugten Beispiel-PDFs
tools/mock_llm.py         Fake-KI-Server für lokale Tests ohne Modell
tools/image_test.sh       Docker-Images bauen, wie im Cluster starten und ein PDF verarbeiten
charts/quackflowf14/     Helm-Chart für Kubernetes (Argo CD: argocd/application.yaml)
```



## Lizenz

MIT, siehe [LICENSE](LICENSE).
