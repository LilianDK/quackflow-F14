"""Regelbasierte Extraktion per regulärem Ausdruck, als Alternative, wenn die KI nicht erreichbar ist."""
import re

from value_types import coerce, distinct, split_list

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


def name_list_pattern(name: str, vtype: str) -> str:
    """Wie name_pattern, nimmt aber eine ganze Aufzählung mit: "Projekt-IDs: P-100, P-200 und P-300"."""
    if vtype not in ("alnum", "number", "date"):
        return name_pattern(name, vtype)
    label = r"\s+".join(re.escape(t) for t in name.split())
    value = VALUE_PATTERNS[vtype].replace("(", "(?:", 1)
    # Weitere Werte müssen eine Ziffer enthalten, sonst würde "P-100 und Beratung" zu zwei IDs
    more = r"(?:(?:\s*[,;]\s*|\s+(?:und|&)\s+)(?=[A-Z\-/]*\d)" + value + ")*"
    return r"(?<!\w)" + label + r"s?\s*[:#]?\s*(" + value + more + ")"


def compile_pattern(pattern: str):
    return re.compile(pattern, re.IGNORECASE | re.MULTILINE)


def _raw(m) -> str:
    """Mit Gruppe gilt Gruppe 1 als Wert, sonst der ganze Treffer."""
    raw = m.group(1) if m.re.groups >= 1 and m.group(1) is not None else m.group(0)
    return " ".join(raw.split())


def _patterns(v: dict, by_name) -> list[str]:
    """Reihenfolge: eigenes Muster, sonst IBAN (bei "IBAN" im Namen), "<Name>: <Wert>", Standard für den Typ.
    Die IBAN zuerst, weil sie Leerzeichen enthält und "<Name>: <Wert>" sonst nur den ersten Block nähme."""
    own = (v.get("regex") or "").strip()
    if own:
        return [own]
    vtype = v.get("type", "text")
    return [p for p in (IBAN_PATTERN if "iban" in v["name"].lower() else None,
                        by_name(v["name"], vtype), DEFAULT_PATTERNS.get(vtype)) if p]


def extract_with_regex(text: str, variables: list[dict]) -> tuple[dict, dict]:
    """Erster Treffer je Variable."""
    values, quotes = {}, {}
    for v in variables:
        values[v["name"]], quotes[v["name"]] = None, None
        m = None
        for pattern in _patterns(v, name_pattern):
            m = compile_pattern(pattern).search(text)
            if m:
                break
        if not m:
            continue
        raw = _raw(m)
        values[v["name"]] = coerce(raw, v.get("type", "text"))
        quotes[v["name"]] = raw
    return values, quotes


def extract_multi_with_regex(text: str, variables: list[dict]) -> dict:
    """Variablen "mehrfach": alle verschiedenen Treffer, {Name: [{"value", "quote"}]}."""
    result = {}
    for v in variables:
        vtype, cells = v.get("type", "text"), []
        for pattern in _patterns(v, name_list_pattern):
            parts = [p for m in compile_pattern(pattern).finditer(text) for p in split_list(_raw(m), vtype)]
            cells = distinct([(p, p) for p in parts], vtype)
            if cells:
                break
        if vtype == "alnum" and not (v.get("regex") or "").strip():
            # "Projekt-ID siehe Anhang" ist kein Treffer, wenn es Kennungen mit Ziffern gibt
            cells = [c for c in cells if re.search(r"\d", c["value"])] or cells
        result[v["name"]] = cells
    return result


def extract_rows_with_regex(text: str, variables: list[dict]) -> list[dict]:
    """Variablen "Je Position": alle Treffer des eigenen Musters, der n-te Treffer gehört zur n-ten Zeile.
    Ohne eigenes Muster gibt es per Regex keine Positionen."""
    columns = {}
    for v in variables:
        own = (v.get("regex") or "").strip()
        if not own:
            continue
        columns[v["name"]] = (v, [_raw(m) for m in compile_pattern(own).finditer(text)])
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
