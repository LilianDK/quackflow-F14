import io
import json

from fastapi.testclient import TestClient
from pypdf import PdfReader

import main
from conftest import make_pdf

client = TestClient(main.app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_extract_text(table_pdf):
    r = client.post("/extract", files={"file": ("a.pdf", table_pdf, "application/pdf")}).json()
    assert r["page_count"] == 1 and r["char_count"] > 50
    assert r["text"].startswith("--- Seite 1 ---") and "Abrufnummer 655839" in r["text"]


def test_extract_rejects_non_pdf():
    r = client.post("/extract", files={"file": ("a.pdf", b"hallo", "application/pdf")})
    assert r.status_code == 400


def _highlight(pdf, items):
    r = client.post("/highlight", files={"file": ("a.pdf", pdf, "application/pdf")}, data={"items": json.dumps(items)})
    assert r.status_code == 200
    annots = PdfReader(io.BytesIO(r.content)).pages[0].get("/Annots") or []
    return json.loads(r.headers["X-Found"]), [a.get_object()["/Contents"] for a in annots]


def test_highlight_quote_value_and_decimal(table_pdf):
    found, annots = _highlight(table_pdf, [
        {"name": "Abruf", "quote": "Abrufnummer 655839", "value": "655839"},
        {"name": "Preis", "quote": None, "value": "687.00"},          # Punkt statt Komma
        {"name": "Fehlt", "quote": "gibt es nicht", "value": "nix"},
    ])
    assert found == ["Abruf", "Preis"]
    assert annots.count("Abruf") == 1 and annots.count("Preis") == 1


def test_highlight_wrapped_table_cells(table_pdf):
    items = [{"name": "Leistung", "quote": q, "value": q} for q in (
        "A01-Abnahme-Kategorie Basisstation vor Ort", "A02-Abnahme Standardgewerk", "A03-Anfahrt Abnahme-prüfungen vor Ort")]
    found, annots = _highlight(table_pdf, items)
    assert found == ["Leistung"]
    assert annots.count("Leistung") >= 6  # jede der drei Zellen über zwei Zeilen


def test_whole_words_only():
    pdf = make_pdf(["Rechnungsnummer 1", "Eine Rechnung"])
    found, annots = _highlight(pdf, [{"name": "Typ", "quote": "Rechnung", "value": "Rechnung"}])
    assert found == ["Typ"] and len(annots) == 1
