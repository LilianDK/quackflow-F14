import io
import zipfile

import pytest
from openpyxl import load_workbook

from archive import pdfs_from_zip
from excel import build_workbook

PDF = b"%PDF-1.4 test"


def make_zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_zip_nested_and_skipped():
    inner = make_zip({"c.pdf": PDF})
    pdfs, skipped = pdfs_from_zip(make_zip({"a.pdf": PDF, "ordner/b.pdf": PDF, "x.zip": inner, "fake.pdf": b"nope",
                                            "__MACOSX/._a.pdf": PDF, "notes.txt": b"x"}), 10_000)
    assert [name for name, _ in pdfs] == ["a.pdf", "ordner/b.pdf", "x.zip/c.pdf"]
    assert skipped == ["fake.pdf (kein PDF)"]


def test_zip_invalid():
    with pytest.raises(ValueError):
        pdfs_from_zip(b"kein zip", 1000)


def test_excel_rows_per_position():
    variables = [{"name": "Abruf", "type": "alnum"}, {"name": "Datum", "type": "date"},
                 {"name": "Menge", "type": "number", "per_row": True}, {"name": "Ok", "type": "boolean"}]
    results = [{"filename": "a.pdf", "values": {"Abruf": "A1", "Datum": "2026-03-15", "Ok": True},
                "rows": [{"Menge": 2}, {"Menge": 5}], "method": "ki", "note": None},
               {"filename": "b.pdf", "values": None, "rows": None, "method": None, "error": "kaputt"}]
    ws = load_workbook(io.BytesIO(build_workbook(variables, results)))["Ergebnisse"]
    rows = [[c.value for c in r] for r in ws.iter_rows()]
    assert rows[0] == ["Datei", "Abruf", "Datum", "Menge", "Ok", "Methode", "Status"]
    assert rows[1][:2] == ["a.pdf", "A1"] and rows[1][3] == 2 and rows[1][4] == "Ja" and rows[1][5:] == ["KI", "OK"]
    assert rows[2][3] == 5 and rows[2][1] == "A1"
    assert rows[3] == ["b.pdf", None, None, None, None, None, "kaputt"]  # leere Methode bleibt leer
    assert ws["C2"].number_format == "DD.MM.YYYY" and ws["B2"].number_format == "@"
