import pytest

from regex_extract import extract_rows_with_regex, extract_with_regex
from value_types import coerce

TEXT = "Rechnung\nGesamtpreis 21,89 €\nDatum: 01.02.2026\nIBAN DE89 3704 0044 0532 0130 00\nAuftragsnummer: 318071565737"


def test_name_value_default_patterns():
    vars_ = [{"name": "Gesamtpreis", "type": "number"}, {"name": "Rechnungsdatum", "type": "date"},
             {"name": "IBAN", "type": "alnum"}, {"name": "Auftragsnummer", "type": "alnum"},
             {"name": "Fehlt", "type": "text"}]
    values, quotes = extract_with_regex(TEXT, vars_)
    assert values == {"Gesamtpreis": 21.89, "Rechnungsdatum": "2026-02-01", "IBAN": "DE89370400440532013000",
                      "Auftragsnummer": "318071565737", "Fehlt": None}
    assert quotes["Gesamtpreis"] == "21,89"


def test_own_pattern_with_group():
    values, _ = extract_with_regex("Kunde: K-99", [{"name": "Kunde", "type": "text", "regex": r"Kunde:\s*(\S+)"}])
    assert values == {"Kunde": "K-99"}


def test_rows_from_own_patterns():
    rows = extract_rows_with_regex("Pos A 2\nPos B 5", [
        {"name": "Name", "type": "text", "regex": r"Pos (\w)"}, {"name": "Anzahl", "type": "number", "regex": r"Pos \w (\d)"},
        {"name": "Ohne", "type": "text"}])
    assert [r["values"] for r in rows] == [{"Name": "A", "Anzahl": 2, "Ohne": None}, {"Name": "B", "Anzahl": 5, "Ohne": None}]


@pytest.mark.parametrize("value,vtype,expected", [
    ("1.234,56", "number", 1234.56), ("1,234.56", "number", 1234.56), ("12 €", "number", 12), (3, "number", 3),
    ("ja", "boolean", True), ("nein", "boolean", False), ("de89 3704", "alnum", "DE893704"),
    ("15.03.2026", "date", "2026-03-15"), ("März", "date", "März"), ("", "text", None), ({"a": 1}, "text", '{"a": 1}'),
    ("abc", "number", "abc"),
])
def test_coerce(value, vtype, expected):
    assert coerce(value, vtype) == expected
