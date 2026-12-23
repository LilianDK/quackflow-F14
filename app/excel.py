import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from value_types import SCOPES


# Datum als echtes Excel-Datum, Alphanumerisch als Text (sonst macht Excel aus "00123" die Zahl 123)
_NUMBER_FORMATS = {"date": "DD.MM.YYYY", "alnum": "@"}


def _style_header(ws) -> None:
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0A2A5C")
        cell.alignment = Alignment(vertical="center")


def _finish(ws, column_count: int) -> None:
    for col in range(1, column_count + 1):
        letter = get_column_letter(col)
        width = max(len(str(c.value or "")) for c in ws[letter])
        ws.column_dimensions[letter].width = min(max(12, width + 2), 60)
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions


def _cell(value, vtype: str | None):
    """Wert so umwandeln, dass Excel ihn richtig anzeigt."""
    if vtype == "date" and isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return value
    if vtype == "boolean" and isinstance(value, bool):
        return "Ja" if value else "Nein"
    return value


def _save(wb) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_workbook(variables: list[dict], results: list[dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Ergebnisse"
    headers = ["Datei"] + [v["name"] for v in variables] + ["Methode", "Status"]
    ws.append(headers)
    _style_header(ws)

    for r in results:
        # Mit Variablen "mehrfach" oder "je Position": eine Excel-Zeile je Kombination, Dokumentwerte wiederholt
        method = {"ki": "KI", "regex": "Regex"}.get(r.get("method"), "")
        status = r.get("error") or r.get("note") or "OK"
        for position in r.get("rows") or [{}]:
            values = {**(r.get("values") or {}), **position}
            ws.append([r.get("filename")] + [_cell(values.get(v["name"]), v.get("type")) for v in variables]
                      + [method, status])

    for idx, v in enumerate(variables, start=2):
        number_format = _NUMBER_FORMATS.get(v.get("type"))
        if number_format:
            for (c,) in ws.iter_rows(min_col=idx, max_col=idx, min_row=2):
                c.number_format = number_format

    _finish(ws, len(headers))

    # zweites Blatt: Variablendefinitionen zur Nachvollziehbarkeit
    ws2 = wb.create_sheet("Variablen")
    ws2.append(["Name", "Typ", "Vorkommen", "Regex", "Beschreibung"])
    for cell in ws2[1]:
        cell.font = Font(bold=True)
    for v in variables:
        ws2.append([v["name"], v.get("type", "text"), SCOPES[v.get("scope", "once")], v.get("regex", ""),
                    v.get("description", "")])
    ws2.column_dimensions["A"].width = 25
    ws2.column_dimensions["D"].width = 40
    ws2.column_dimensions["E"].width = 80

    return _save(wb)
