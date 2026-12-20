"""Variablentypen: Beschreibung für die KI und Umwandlung der gefundenen Werte."""
import json
import re
from datetime import datetime

# Typname -> Hinweis für die KI, wie der Wert aussehen soll
TYPE_HINTS = {
    "text": "Zeichenkette",
    "number": "Zahl (Punkt als Dezimaltrenner, ohne Tausendertrennzeichen und ohne Einheit)",
    "date": "Datum im Format JJJJ-MM-TT",
    "boolean": "true oder false",
    "alnum": "Zeichenfolge aus Buchstaben und Ziffern (z. B. IBAN, Rechnungs- oder Kundennummer), genau wie im Dokument",
}

TYPE_NAMES = tuple(TYPE_HINTS)


def coerce(value, vtype: str):
    if value is None or value == "":
        return None
    try:
        if vtype == "number":
            if isinstance(value, (int, float)):
                return value
            s = str(value).strip().replace(" ", "")
            if "," in s and "." in s:  # 1.234,56 -> 1234.56
                s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
            else:
                s = s.replace(",", ".")
            s = re.sub(r"[^0-9.\-]", "", s)
            num = float(s)
            return int(num) if num.is_integer() else num
        if vtype == "boolean":
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in ("true", "ja", "yes", "1", "wahr")
        if vtype == "alnum":
            # Leerzeichen entfernen und groß schreiben: "de89 3704 0044" -> "DE8937040044"
            return "".join(str(value).split()).upper()
        if vtype == "date":
            s = str(value).strip()
            for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y"):
                try:
                    return datetime.strptime(s, fmt).date().isoformat()
                except ValueError:
                    pass
            return s
    except (ValueError, TypeError):
        return str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)
