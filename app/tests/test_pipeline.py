import asyncio

from conftest import cell
from pipeline import process_pdf

VARS = [{"name": "Rechnungsnummer", "type": "alnum", "regex": r"Nr\. (\d+)"},
        {"name": "Datum", "type": "date"}]


def run(method, variables=VARS):
    return asyncio.run(process_pdf("a.pdf", b"%PDF-1.4", method, variables))


def test_ki_values_and_highlight(servers):
    servers.llm_answers = [{"Rechnungsnummer": cell("4711", "Nr. 4711"), "Datum": cell("15.03.2026")}]
    r = run("ki")
    assert r["values"] == {"Rechnungsnummer": "4711", "Datum": "2026-03-15"}
    assert r["method"] == "ki" and r["error"] is None and r["page_count"] == 1
    assert r["found"] == ["Rechnungsnummer"] and r["pdf_base64"]
    assert {i["name"] for i in servers.highlight_items} == {"Rechnungsnummer", "Datum"}


def test_auto_fills_missing_with_regex(servers):
    servers.llm_answers = [{"Rechnungsnummer": cell(None), "Datum": cell("15.03.2026")}]
    r = run("auto")
    assert r["values"]["Rechnungsnummer"] == "4711"
    assert "Per Regex ergänzt: Rechnungsnummer." in r["note"]


def test_regex_only(servers):
    r = run("regex")
    assert r["method"] == "regex"
    assert r["values"] == {"Rechnungsnummer": "4711", "Datum": "2026-03-15"}
    assert servers.llm_requests == []


def test_auto_falls_back_to_regex_when_ki_fails(servers):
    servers.llm_answers = ["kein json"]  # zwei Mal unbrauchbar -> Fehler
    servers.llm_answers.append("immer noch kein json")
    r = run("auto")
    assert r["method"] == "regex" and "Ersatzweise per Regex" in r["note"]


def test_ki_only_reports_error(servers):
    servers.llm_answers = ["kein json", "kein json"]
    r = run("ki")
    assert r["error"].startswith("KI-Antwort war kein gültiges JSON")


def test_rows_and_tiny_numbers_not_highlighted(servers):
    servers.text = "Abruf 655839\nMontage 2 307,00\nWartung 1 20,00"
    variables = [{"name": "Abruf", "type": "alnum"}, {"name": "Leistung", "type": "text", "scope": "row"},
                 {"name": "Menge", "type": "number", "scope": "row"}]
    servers.llm_answers = [{"Abruf": cell("655839"), "positionen": [
        {"Leistung": cell("Montage"), "Menge": cell("2")}, {"Leistung": cell("Wartung"), "Menge": cell("1")}]}]
    r = run("auto", variables)
    assert r["rows"] == [{"Leistung": "Montage", "Menge": 2}, {"Leistung": "Wartung", "Menge": 1}]
    assert sorted(i["quote"] for i in servers.highlight_items) == ["655839", "Montage", "Wartung"]


def test_empty_answer_hint(servers):
    servers.llm_answers = [{"Rechnungsnummer": cell(None), "Datum": cell(None)}]
    r = run("ki")
    assert "Die KI hat keinen Wert gefunden" in r["note"]


def test_scanned_pdf_without_text(servers):
    servers.text = ""
    r = run("auto")
    assert r["error"].startswith("Kein Text im PDF")


# ---------- Variablen "mehrfach" ----------
MULTI = [{"name": "Projekt-ID", "type": "alnum", "scope": "multi", "regex": r"P-\d+"},
         {"name": "Leistung", "type": "text", "scope": "row", "regex": r"^\d+ (\w+)"}]
COMBINATIONS = [{"Projekt-ID": p, "Leistung": l} for p in ("P-100", "P-200") for l in ("Beratung", "Entwicklung")]


def test_multi_regex_combines_every_value_with_every_position(servers):
    servers.text = "Projekte P-100, P-200\n1 Beratung\n2 Entwicklung\nFußzeile P-100"
    r = run("regex", MULTI)
    assert r["rows"] == COMBINATIONS
    assert [i["quote"] for i in servers.highlight_items if i["name"] == "Projekt-ID"] == ["P-100", "P-200"]


def test_multi_ki(servers):
    servers.llm_answers = [{"Projekt-ID": [cell("P-100"), cell("P-200"), cell("p-100")],
                            "positionen": [{"Leistung": cell("Beratung")}, {"Leistung": cell("Entwicklung")}]}]
    assert run("ki", MULTI)["rows"] == COMBINATIONS


def test_multi_auto_fills_missing_with_regex(servers):
    servers.text = "Projekte P-100, P-200"
    servers.llm_answers = [{"Projekt-ID": [], "positionen": [{"Leistung": cell("Beratung")}, {"Leistung": cell("Entwicklung")}]}]
    r = run("auto", MULTI)
    assert r["rows"] == COMBINATIONS and "Per Regex ergänzt: Projekt-ID." in r["note"]


def test_multi_without_hits_keeps_positions(servers):
    servers.text = "1 Beratung"
    assert run("regex", MULTI)["rows"] == [{"Projekt-ID": None, "Leistung": "Beratung"}]


def test_multi_without_positions_and_empty_ki_answer(servers):
    servers.text = "P-100 P-200"
    assert run("regex", MULTI[:1])["rows"] == [{"Projekt-ID": "P-100"}, {"Projekt-ID": "P-200"}]
    servers.llm_answers = [{"Projekt-ID": []}]
    assert "Die KI hat keinen Wert gefunden" in run("ki", MULTI[:1])["note"]


def test_multi_row_limit(servers, monkeypatch):
    import pipeline
    monkeypatch.setattr(pipeline, "MAX_ROWS", 3)
    servers.text = "P-100 P-200\n1 Beratung\n2 Entwicklung"
    r = run("regex", MULTI)
    assert r["rows"] == COMBINATIONS[:3] and "ersten 3 von 4 Kombinationen" in r["note"]
