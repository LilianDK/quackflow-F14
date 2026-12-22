"""Tests des Extractors. Start: im Ordner extractor/ "python -m pytest" (braucht reportlab für Test-PDFs)."""
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def make_pdf(lines=None, table=None) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

    style = getSampleStyleSheet()["Normal"]
    story = [Paragraph(line, style) for line in (lines or [])]
    if table:
        story += [Spacer(1, 10), Table([[Paragraph(c, style) if len(c) > 12 else c for c in row] for row in table],
                                       colWidths=[30, 150, 50, 80])]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4).build(story)
    return buf.getvalue()


@pytest.fixture
def table_pdf():
    return make_pdf(["Bitte immer unsere Abrufnummer 655839 angeben."], [
        ["Pos.", "Leistungskategorie", "Menge", "Einzelpreis"],
        ["1", "A01-Abnahme-Kategorie Basisstation vor Ort", "1", "307,00"],
        ["2", "A02-Abnahme Standardgewerk", "2", "687,00"],
        ["3", "A03-Anfahrt Abnahme-prüfungen vor Ort", "1", "631,00"],
    ])
