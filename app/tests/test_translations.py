"""Hinweise und Profile in zwei Sprachen über die API."""
import pytest
from fastapi.testclient import TestClient

import main
import translations

WS = {"X-Workspace": "a" * 32}
ENGLISH = {**WS, "X-Language": "en"}
DE, EN = "Nettopreis aus der Tabelle, nicht brutto", "Net price from the table, not gross"


@pytest.fixture
def client(monkeypatch):
    answers = {EN: DE, "For the invoices of the customer": "Für die Rechnungen des Kunden"}
    monkeypatch.setattr(translations.worker, "ask", lambda prompt: answers.get(prompt.split("<text>\n", 2)[-1].rsplit("\n</text>", 1)[0], ""))
    translations.worker.stopped.clear()
    translations.worker.refused.clear()
    return TestClient(main.app)


def hint(client, headers):
    return client.get("/api/variables", headers=headers).json()[0]["description"]


def test_die_ki_bekommt_den_originalwortlaut(client):
    client.put("/api/variables", json=[{"name": "Preis", "description": EN}], headers=ENGLISH)
    assert translations.worker.run_once() == 1
    assert (hint(client, WS), hint(client, ENGLISH)) == (DE, EN)
    assert main.storage.load_variables("a" * 32)[0]["description"] == EN
    client.put("/api/variables", json=client.get("/api/variables", headers=WS).json(), headers=WS)   # unverändert gespeichert
    assert main.storage.load_variables("a" * 32)[0]["description"] == EN and translations.worker.run_once() == 0
    lineage = client.get("/api/variables/translations", headers=WS).json()
    assert lineage["waiting"] == 0 and [(e["source"], e["de"], e["en"]) for e in lineage["log"]] == [("en", DE, EN)]


def test_profil_nimmt_die_uebersetzungen_mit(client):
    client.put("/api/variables", json=[{"name": "Preis", "description": EN}], headers=ENGLISH)
    translations.worker.run_once()
    body = {"name": "Rechnungen", "description": "For the invoices of the customer", "creator": "Test", "llm": "m"}
    saved = client.post("/api/profiles", json=body, headers=ENGLISH).json()
    assert translations.worker.run_once() == 1   # nur die Beschreibung ist neu
    german = client.get("/api/profiles", headers=WS).json()["profiles"][0]
    assert (german["description"], german["variables"][0]["description"]) == ("Für die Rechnungen des Kunden", DE)
    other = {"X-Workspace": "b" * 32}
    loaded = client.post(f"/api/profiles/{saved['profile_id']}/versions/1/load", headers=other).json()
    assert loaded["variables"][0]["description"] == DE and translations.worker.run_once() == 0
    log = client.get(f"/api/profiles/{saved['profile_id']}/translations", headers=WS).json()["log"]
    assert {e["user"] for e in log} == {"Test", ""}
