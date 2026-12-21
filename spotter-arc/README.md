# spotter-ARC

Übersicht der Ausschreibungen, die gerade entdeckt und für ein Angebot (Bid) evaluiert werden.
Die Technik folgt quackflow-F14, der Look app-portal (nur dunkel). **Erster Entwurf (0.3.0).**

## Start

```bash
docker compose up -d --build      # http://localhost:8766
```

Ohne Docker:

```bash
pip install -r requirements-dev.txt
(cd app && DATA_DIR=../data uvicorn main:app --port 8766 --reload)
pytest
```

## Docker Hub

Der Workflow `.github/workflows/docker-hub.yml` testet und baut bei jedem Push auf `main` und lädt das Image als
`<benutzer>/spotter-arc` hoch (Tags `latest` und `sha-…`, bei Git-Tags wie `v1.0.0` auch `1.0.0`). Dafür einmalig die Secrets
`DOCKERHUB_USERNAME` und `DOCKERHUB_TOKEN` unter *Settings > Secrets and variables > Actions* anlegen.

Fertiges Image starten:

```bash
docker run -d -p 8766:8000 -e DATA_DIR=/data -v spotter-data:/data <benutzer>/spotter-arc:latest
```

## Stand

- Status: Entdeckt, In Evaluierung, Bid, No-Bid. Die Ansicht „Aktuell“ zeigt die ersten beiden.
- Phase je Ausschreibung: Forming, Storming, Norming, Performing (nach Tuckman), unabhängig vom Status.
- Admin-Ansicht (`#admin`): eigene Felder vom Typ Text, Zahl, Datum, Ja/Nein oder Auswahl, dazu Testnutzer.
  Recht „sehen“: Felder sehen. „anlegen“: zusätzlich neue Felder anlegen. Ändern, Löschen und Testnutzer: nur Admin.
- **Keine Anmeldung:** Der Testnutzer wird im Browser gewählt (Header `X-Test-User`). Das schützt keine Daten.
- Einträge werden von Hand gepflegt und in `data/*.json` gespeichert.
- Beim ersten Start erscheinen erfundene, als „Beispiel“ gekennzeichnete Einträge.
- Noch nicht enthalten: Anbindung an eine Datenquelle, Anmeldung, Helm-Chart.
