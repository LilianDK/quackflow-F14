import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
import main  # noqa: E402
import storage  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    return TestClient(main.app)


def test_first_start_shows_marked_examples(client):
    tenders = client.get("/api/tenders").json()
    assert tenders and all(t["example"] for t in tenders)


def test_create_update_delete(client):
    created = client.post("/api/tenders", json={"title": " Neu ", "url": "https://example.org"}).json()
    assert created["title"] == "Neu" and created["status"] == "entdeckt" and not created["example"]
    path = f"/api/tenders/{created['id']}"
    changed = client.put(path, json={**created, "status": "evaluierung"}).json()
    assert changed["status"] == "evaluierung" and changed["id"] == created["id"]
    assert changed in client.get("/api/tenders").json()
    assert client.delete(path).status_code == 204
    assert client.delete(path).status_code == 404
    assert client.put(path, json=created).status_code == 404


def test_remove_examples_keeps_own_entries(client):
    created = client.post("/api/tenders", json={"title": "Echt"}).json()
    assert client.delete("/api/examples").status_code == 204
    assert client.get("/api/tenders").json() == [created]


@pytest.mark.parametrize("body", [
    {"title": "  "}, {"title": "x", "url": "javascript:alert(1)"},
    {"title": "x", "status": "unbekannt"}, {"title": "x", "volume_eur": -1},
])
def test_rejects_invalid_input(client, body):
    assert client.post("/api/tenders", json=body).status_code == 422


def as_user(user_id):
    return {"X-Test-User": user_id}


def test_phase_defaults_to_forming_and_excludes_adjourning(client):
    assert client.post("/api/tenders", json={"title": "x"}).json()["phase"] == "forming"
    assert client.post("/api/tenders", json={"title": "x", "phase": "performing"}).status_code == 201
    assert client.post("/api/tenders", json={"title": "x", "phase": "adjourning"}).status_code == 422


def test_field_rights(client):
    body = {"name": "Region"}
    assert client.post("/api/fields", json=body, headers=as_user("test-sehen")).status_code == 403
    assert client.post("/api/fields", json=body, headers=as_user("unbekannt")).status_code == 403
    field = client.post("/api/fields", json=body, headers=as_user("test-anlegen")).json()
    assert client.get("/api/fields", headers=as_user("test-sehen")).json() == [field]
    path = f"/api/fields/{field['id']}"
    assert client.put(path, json=body, headers=as_user("test-anlegen")).status_code == 403
    assert client.delete(path, headers=as_user("test-anlegen")).status_code == 403
    assert client.put(path, json={"name": "Land"}).json()["name"] == "Land"
    assert client.post("/api/fields", json={"name": "land"}).status_code == 400


@pytest.mark.parametrize("type_, good, bad", [
    ("text", "abc", 5), ("number", 0, "5"), ("date", "2026-01-31", "2026-02-31"),
    ("boolean", False, "ja"), ("select", "A", "C"),
])
def test_custom_values(client, type_, good, bad):
    field = client.post("/api/fields", json={"name": "F", "type": type_, "options": ["A", "B"]}).json()
    body = {"title": "x", "custom": {field["id"]: good}}
    tender = client.post("/api/tenders", json=body).json()
    assert tender["custom"] == {field["id"]: good}
    assert client.post("/api/tenders", json={"title": "x", "custom": {field["id"]: bad}}).status_code == 400
    client.delete(f"/api/fields/{field['id']}")
    assert all(t["custom"] == {} for t in client.get("/api/tenders").json())


def test_removed_option_keeps_existing_value(client):
    field = client.post("/api/fields", json={"name": "F", "type": "select", "options": ["A", "B"]}).json()
    t = client.post("/api/tenders", json={"title": "x", "custom": {field["id"]: "A"}}).json()
    client.put(f"/api/fields/{field['id']}", json={"name": "F", "options": ["B"]})
    assert client.put(f"/api/tenders/{t['id']}", json={**t, "title": "y"}).json()["custom"] == {field["id"]: "A"}


def test_only_admin_manages_users(client):
    body = {"name": "Neu", "right": "anlegen"}
    assert client.post("/api/users", json=body, headers=as_user("test-anlegen")).status_code == 403
    assert client.post("/api/users", json={"name": "Neu", "right": "admin"}).status_code == 422
    user = client.post("/api/users", json=body).json()
    path = f"/api/users/{user['id']}"
    assert client.put(path, json={"name": "Neu", "right": "sehen"}).json()["right"] == "sehen"
    assert client.post("/api/fields", json={"name": "F"}, headers=as_user(user["id"])).status_code == 403
    assert client.delete(path).status_code == 204
    assert client.delete("/api/users/admin").status_code == 404
