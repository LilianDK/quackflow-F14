"""Regelbasierte Extraktion per regulärem Ausdruck, als Alternative, wenn die KI nicht erreichbar ist."""
import re

from value_types import coerce

# Wird verwendet, wenn eine Datums-Variable kein eigenes Muster hat
DEFAULT_PATTERNS = {
    "date": r"\b(\d{1,2}\.\d{1,2}\.\d{2,4}|\d{4}-\d{2}-\d{2})\b",
}
# Für Variablen mit "IBAN" im Namen, wenn kein eigenes Muster hinterlegt ist
IBAN_PATTERN = r"\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?)\b"


# Wertmuster je Typ für die Suche "<Variablenname>: <Wert>"
VALUE_PATTERNS = {
    "number": r"(-?\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?|-?\d+(?:[.,]\d+)?)",
    "date": r"(\d{1,2}\.\d{1,2}\.\d{2,4}|\d{4}-\d{2}-\d{2})",
    "alnum": r"([A-Z0-9][A-Z0-9\-/]{2,})",
    "boolean": r"(ja|nein|yes|no|true|false)",
    "text": r"([^\n]+?)(?=\s{2,}|\n|$)",
}


def name_pattern(name: str, vtype: str) -> str:
    """Sucht den Variablennamen im Text und nimmt den Wert direkt dahinter, z. B. "Gesamtpreis 21,89 €"."""
    label = r"\s+".join(re.escape(t) for t in name.split())
    return r"(?<!\w)" + label + r"\s*[:#]?\s*" + VALUE_PATTERNS.get(vtype, VALUE_PATTERNS["text"])


def compile_pattern(pattern: str):
    return re.compile(pattern, re.IGNORECASE | re.MULTILINE)


def extract_with_regex(text: str, variables: list[dict]) -> tuple[dict, dict]:
    """Erster Treffer je Variable. Mit Gruppe gilt Gruppe 1 als Wert, sonst der ganze Treffer."""
    values, quotes = {}, {}
    for v in variables:
        vtype = v.get("type", "text")
        # Reihenfolge: eigenes Muster, dann IBAN (bei "IBAN" im Namen), "<Name>: <Wert>", Standard für den Typ.
        # Die IBAN zuerst, weil sie Leerzeichen enthält und "<Name>: <Wert>" sonst nur den ersten Block nähme.
        own = (v.get("regex") or "").strip()
        patterns = [own] if own else [IBAN_PATTERN if "iban" in v["name"].lower() else None,
                                      name_pattern(v["name"], vtype),
                                      DEFAULT_PATTERNS.get(vtype)]
        values[v["name"]], quotes[v["name"]] = None, None
        m = None
        for pattern in filter(None, patterns):
            m = compile_pattern(pattern).search(text)
            if m:
                break
        if not m:
            continue
        raw = m.group(1) if m.re.groups >= 1 and m.group(1) is not None else m.group(0)
        raw = " ".join(raw.split())
        values[v["name"]] = coerce(raw, v.get("type", "text"))
        quotes[v["name"]] = raw
    return values, quotes


def extract_rows_with_regex(text: str, variables: list[dict]) -> list[dict]:
    """Variablen "Je Position": alle Treffer des eigenen Musters, der n-te Treffer gehört zur n-ten Zeile.
    Ohne eigenes Muster gibt es per Regex keine Positionen."""
    columns = {}
    for v in variables:
        own = (v.get("regex") or "").strip()
        if not own:
            continue
        found = []
        for m in compile_pattern(own).finditer(text):
            raw = m.group(1) if m.re.groups >= 1 and m.group(1) is not None else m.group(0)
            found.append(" ".join(raw.split()))
        columns[v["name"]] = (v, found)
    count = max((len(f) for _, f in columns.values()), default=0)
    rows = []
    for i in range(count):
        values, quotes = {}, {}
        for v in variables:
            v_, found = columns.get(v["name"], (v, []))
            raw = found[i] if i < len(found) else None
            values[v["name"]] = coerce(raw, v.get("type", "text"))
            quotes[v["name"]] = raw
        rows.append({"values": values, "quotes": quotes})
    return rows
