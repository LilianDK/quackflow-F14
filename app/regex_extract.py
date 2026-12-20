"""Regelbasierte Extraktion per regulärem Ausdruck, als Alternative, wenn die KI nicht erreichbar ist."""
import re

from llm import coerce

# Wird verwendet, wenn eine Datums-Variable kein eigenes Muster hat
DEFAULT_PATTERNS = {
    "date": r"\b(\d{1,2}\.\d{1,2}\.\d{2,4}|\d{4}-\d{2}-\d{2})\b",
}
# Für Variablen mit "IBAN" im Namen, wenn kein eigenes Muster hinterlegt ist
IBAN_PATTERN = r"\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?)\b"


def compile_pattern(pattern: str):
    return re.compile(pattern, re.IGNORECASE | re.MULTILINE)


def extract_with_regex(text: str, variables: list[dict]) -> tuple[dict, dict]:
    """Erster Treffer je Variable. Mit Gruppe gilt Gruppe 1 als Wert, sonst der ganze Treffer."""
    values, quotes = {}, {}
    for v in variables:
        pattern = (v.get("regex") or "").strip() or DEFAULT_PATTERNS.get(v.get("type", "text"))
        if not pattern and "iban" in v["name"].lower():
            pattern = IBAN_PATTERN
        values[v["name"]], quotes[v["name"]] = None, None
        if not pattern:
            continue
        m = compile_pattern(pattern).search(text)
        if not m:
            continue
        raw = m.group(1) if m.re.groups >= 1 and m.group(1) is not None else m.group(0)
        raw = " ".join(raw.split())
        values[v["name"]] = coerce(raw, v.get("type", "text"))
        quotes[v["name"]] = raw
    return values, quotes
