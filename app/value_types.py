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

# Wie oft ein Wert im Dokument vorkommt (Feld "scope" einer Variable) -> Anzeigename
SCOPES = {
    "once": "einmal",       # ein Wert je Dokument
    "multi": "mehrfach",    # mehrere Werte je Dokument, jeder gilt für alle Positionen
    "row": "je Position",   # eigener Wert je Tabellenzeile
}


def with_scope(v: dict) -> dict:
    """Variablen aus Version 1.14 und älter umstellen: aus dem Haken per_row wird scope."""
    v = dict(v)
    per_row = v.pop("per_row", False)
    v.setdefault("scope", "row" if per_row else "once")
    return v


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


def split_list(value, vtype: str) -> list:
    """Aufzählung in einem Treffer zerlegen: "P-100, P-200 und P-300" -> drei Werte.
    Text bleibt ganz, weil ein Komma dort zum Wert gehören kann ("Muster, Meier GmbH")."""
    if not isinstance(value, str) or vtype not in ("alnum", "number", "date"):
        return [value]
    comma = r",\s*" if vtype == "alnum" else r",\s+"  # bei Zahlen ist das Komma ohne Leerzeichen ein Dezimalkomma
    return re.split(rf"\s*;\s*|{comma}|\s+(?:und|&)\s+", value, flags=re.IGNORECASE)


def distinct(raws: list[tuple], vtype: str) -> list[dict]:
    """[(Rohwert, Fundstelle)] -> [{"value", "quote"}], umgewandelt, ohne leere und doppelte Werte."""
    cells = {}
    for raw, quote in raws:
        value = coerce(raw, vtype)
        if value is not None:
            cells.setdefault(value, {"value": value, "quote": quote})
    return list(cells.values())
