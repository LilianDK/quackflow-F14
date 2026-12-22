import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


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
        # Mit Variablen "Je Position": eine Excel-Zeile je Position, Dokumentwerte wiederholt
        rows = r.get("rows") or [{}]
        for position in rows:
            values = {**(r.get("values") or {}), **position}
            row = [r.get("filename")]
            for v in variables:
                val = values.get(v["name"])
                if v.get("type") == "date" and isinstance(val, str):
                    try:
                        val = date.fromisoformat(val)
                    except ValueError:
                        pass
                if v.get("type") == "boolean" and isinstance(val, bool):
                    val = "Ja" if val else "Nein"
                row.append(val)
            row.append({"ki": "KI", "regex": "Regex"}.get(r.get("method"), ""))
            row.append(r.get("error") or r.get("note") or "OK")
            ws.append(row)

    for idx, v in enumerate(variables, start=2):
        if v.get("type") == "date":
            for cell in ws.iter_cols(min_col=idx, max_col=idx, min_row=2):
                for c in cell:
                    c.number_format = "DD.MM.YYYY"
        if v.get("type") == "alnum":  # als Text, damit Excel nichts in Zahlen umwandelt
            for cell in ws.iter_cols(min_col=idx, max_col=idx, min_row=2):
                for c in cell:
                    c.number_format = "@"

    _finish(ws, len(headers))

    # zweites Blatt: Variablendefinitionen zur Nachvollziehbarkeit
    ws2 = wb.create_sheet("Variablen")
    ws2.append(["Name", "Typ", "Je Position", "Regex", "Beschreibung"])
    for cell in ws2[1]:
        cell.font = Font(bold=True)
    for v in variables:
        ws2.append([v["name"], v.get("type", "text"), "Ja" if v.get("per_row") else "", v.get("regex", ""),
                    v.get("description", "")])
    ws2.column_dimensions["A"].width = 25
    ws2.column_dimensions["D"].width = 40
    ws2.column_dimensions["E"].width = 80

    return _save(wb)
