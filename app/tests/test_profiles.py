"""Profile: Versionen, Archiv und getrennte Einstellungen je Browser."""
import json

import pytest
from fastapi.testclient import TestClient

ANNA = {"X-Workspace": "a" * 32}
BERT = {"X-Workspace": "b" * 32}
PROFILE = {"customer": "Musterwerk", "name": "Rechnungen", "description": "Kopfdaten", "creator": "Anna", "llm": "gemma4"}


@pytest.fixture
def client(servers):
    import main
    return TestClient(main.app)


def set_config(client, headers, names, prompt="Eigener Prompt"):
    client.put("/api/variables", json=[{"name": n} for n in names], headers=headers)
    client.put("/api/system-prompt", json={"prompt": prompt}, headers=headers)


def names(client, headers=None):
    return [v["name"] for v in client.get("/api/variables", headers=headers).json()]


def test_settings_are_separate_per_browser(client):
    set_config(client, None, ["Gemeinsam"], "Gemeinsamer Prompt")
    assert names(client, ANNA) == ["Gemeinsam"]  # Startwert, solange nichts Eigenes gespeichert ist
    set_config(client, ANNA, ["Nummer"])
    assert names(client, ANNA) == ["Nummer"]
    assert names(client, BERT) == names(client) == ["Gemeinsam"]
    assert client.get("/api/system-prompt", headers=BERT).json()["prompt"] == "Gemeinsamer Prompt"
    # Zurücksetzen führt zum Standard der App, nicht zum gemeinsamen Prompt
    reset = client.put("/api/system-prompt", json={"prompt": ""}, headers=ANNA).json()
    assert reset["prompt"] == reset["default"]


@pytest.mark.parametrize("value", ["../../etc", "A" * 32, "a" * 31, "a" * 33])
def test_invalid_workspace_rejected(client, value):
    assert client.get("/api/variables", headers={"X-Workspace": value}).status_code == 422


def test_process_uses_own_settings(client, servers):
    set_config(client, ANNA, ["Rechnungsnummer"], "Prompt von Anna")
    servers.llm_answers = [{"Rechnungsnummer": {"wert": "4711", "fundstelle": "4711"}}]
    r = client.post("/api/process", files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")},
                    data={"method": "ki"}, headers=ANNA).json()
    assert r["values"] == {"Rechnungsnummer": "4711"}
    assert servers.llm_requests[0]["messages"][0]["content"].startswith("Prompt von Anna")


def test_versions_and_load(client):
    set_config(client, ANNA, ["Nummer"], "Prompt 1")
    v1 = client.post("/api/profiles", json=PROFILE, headers=ANNA).json()
    assert (v1["version"], v1["customer"], v1["system_prompt"], v1["archived"]) == (1, "Musterwerk", "Prompt 1", False)
    set_config(client, ANNA, ["Nummer", "IBAN"], "Prompt 2")
    v2 = client.post(f"/api/profiles/{v1['profile_id']}/versions", json={"creator": "Anna", "llm": "qwen3", "note": "IBAN"},
                     headers=ANNA).json()
    assert (v2["version"], v2["note"], v2["llm"], v2["name"]) == (2, "IBAN", "qwen3", "Rechnungen")

    listed = client.get("/api/profiles", headers=ANNA).json()
    assert [p["id"] for p in listed["profiles"]] == [v1["id"], v2["id"]] and listed["active_id"] == v2["id"]
    assert [v["name"] for v in listed["profiles"][0]["variables"]] == ["Nummer"]  # Version 1 unverändert

    # Bert sieht die Profile, sein Laden ändert bei Anna nichts
    assert client.get("/api/profiles", headers=BERT).json()["active_id"] is None
    loaded = client.post(f"/api/profiles/{v1['profile_id']}/versions/1/load", headers=BERT).json()
    assert [v["name"] for v in loaded["variables"]] == ["Nummer"] and loaded["system_prompt"]["prompt"] == "Prompt 1"
    assert client.get("/api/profiles", headers=BERT).json()["active_id"] == v1["id"]
    assert names(client, BERT) == ["Nummer"] and names(client, ANNA) == ["Nummer", "IBAN"]


def test_start_new_profile(client):
    set_config(client, None, ["Gemeinsam"], "Gemeinsamer Prompt")
    client.post("/api/profiles", json=PROFILE, headers=ANNA)
    started = client.post("/api/profiles/new", headers=ANNA).json()
    assert started["variables"] == [] and started["system_prompt"]["prompt"] == started["system_prompt"]["default"]
    assert names(client, ANNA) == []  # leer, nicht wieder der gemeinsame Startwert
    after = client.get("/api/profiles", headers=ANNA).json()
    assert after["active_id"] is None and len(after["profiles"]) == 1
    assert names(client) == ["Gemeinsam"] and client.post("/api/profiles/new").status_code == 400


def test_name_is_unique_per_customer(client):
    assert client.post("/api/profiles", json=PROFILE, headers=ANNA).status_code == 200
    twice = client.post("/api/profiles", json={**PROFILE, "name": " rechnungen "}, headers=ANNA)
    assert twice.status_code == 400 and "schon" in twice.json()["detail"]
    assert client.post("/api/profiles", json={**PROFILE, "customer": ""}, headers=ANNA).status_code == 200


def test_archive_keeps_versions(client, data_dir):
    p = client.post("/api/profiles", json=PROFILE, headers=ANNA).json()
    url = f"/api/profiles/{p['profile_id']}"
    assert client.put(f"{url}/archived", json={"archived": True}).status_code == 200
    assert client.get("/api/profiles").json()["profiles"][0]["archived"] is True
    new_version = {"creator": "Anna", "llm": "gemma4"}
    assert client.post(f"{url}/versions", json=new_version, headers=ANNA).status_code == 400
    assert client.post(f"{url}/versions/1/load", headers=ANNA).status_code == 200
    client.put(f"{url}/archived", json={"archived": False})
    assert client.post(f"{url}/versions", json=new_version, headers=ANNA).json()["version"] == 2
    assert len(json.loads((data_dir / "profiles.json").read_text(encoding="utf-8"))[0]["versions"]) == 2


def test_errors(client):
    assert client.post("/api/profiles", json=PROFILE).status_code == 400  # ohne Browser-Kennung
    assert client.post("/api/profiles", json={**PROFILE, "name": "  "}, headers=ANNA).status_code == 422
    assert client.post("/api/profiles/gibtsnicht/versions/1/load", headers=ANNA).status_code == 404
    p = client.post("/api/profiles", json=PROFILE, headers=ANNA).json()
    assert client.post(f"/api/profiles/{p['profile_id']}/versions/9/load", headers=ANNA).status_code == 404
    client.put("/api/variables", json=[], headers=ANNA)
    assert client.post("/api/profiles", json={**PROFILE, "name": "Leer"}, headers=ANNA).status_code == 400
