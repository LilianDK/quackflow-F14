import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(servers):
    import main
    return TestClient(main.app)


def test_health(client):
    h = client.get("/api/health").json()
    assert h["app"] == "ok" and h["extractor"] == "ok" and h["llm"] == "ok"
    assert h["version"] == (__import__("main").VERSION)


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_variables_roundtrip_and_duplicates(client):
    assert [v["name"] for v in client.get("/api/variables").json()] == ["Dokumenttyp", "Datum", "Absender"]
    saved = client.put("/api/variables", json=[{"name": " Menge ", "type": "number", "per_row": True}]).json()
    assert saved == [{"name": "Menge", "description": "", "type": "number", "regex": "", "scope": "row"}]  # Feld bis 1.14
    assert client.put("/api/variables", json=[{"name": "A"}, {"name": "A"}]).status_code == 400
    assert client.put("/api/variables", json=[{"name": "A", "regex": "("}]).status_code == 422


def test_scope_values_and_saved_per_row(client, data_dir):
    saved = client.put("/api/variables", json=[{"name": "Projekt-ID", "scope": "multi"}]).json()
    assert saved[0]["scope"] == "multi"
    assert client.put("/api/variables", json=[{"name": "A", "scope": "oft"}]).status_code == 422
    (data_dir / "variables.json").write_text('[{"name": "Menge", "per_row": true}, {"name": "Abruf", "per_row": false}]')
    assert client.get("/api/variables").json() == [{"name": "Menge", "scope": "row"}, {"name": "Abruf", "scope": "once"}]


def test_stale_default_hint_removed(client, data_dir):
    (data_dir / "variables.json").write_text('[{"name": "Projekt-ID", "description": "Ausstellungsdatum des Dokuments"}]')
    assert client.get("/api/variables").json()[0]["description"] == ""


def test_system_prompt(client):
    default = client.get("/api/system-prompt").json()
    assert default["prompt"] == default["default"]
    assert client.put("/api/system-prompt", json={"prompt": "Eigener"}).json()["prompt"] == "Eigener"
    assert client.put("/api/system-prompt", json={"prompt": ""}).json()["prompt"] == default["default"]


def test_release_notes(client):
    body = client.get("/api/release-notes").json()
    assert body["markdown"].startswith("# Release Notes") and body["version"]


def test_process_and_export(client, servers):
    client.put("/api/variables", json=[{"name": "Rechnungsnummer", "type": "alnum"}])
    servers.llm_answers = [{"Rechnungsnummer": {"wert": "4711", "fundstelle": "4711"}}]
    r = client.post("/api/process", files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")}, data={"method": "ki"}).json()
    assert r["values"] == {"Rechnungsnummer": "4711"}
    x = client.post("/api/export", json={"variables": [{"name": "Rechnungsnummer"}], "results": [r]})
    assert x.status_code == 200 and x.headers["content-disposition"].startswith('attachment; filename="extraktion_')


def test_process_requires_variables(client):
    client.put("/api/variables", json=[])
    r = client.post("/api/process", files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 400


def test_unzip(client):
    from test_files import PDF, make_zip
    r = client.post("/api/unzip", files={"file": ("a.zip", make_zip({"a.pdf": PDF}), "application/zip")}).json()
    assert [f["filename"] for f in r["files"]] == ["a.pdf"] and r["skipped"] == []


def test_static_no_cache(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache" and "quackflow-F14" in r.text
