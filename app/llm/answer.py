"""Was von der KI zurückkommt: JSON aus der Antwort lösen und den Variablen zuordnen."""
import json
import re

from value_types import coerce

from .prompts import ROWS_KEY, split_variables


def parse_json(content: str) -> dict:
    """JSON-Objekt aus der Antwort lösen, auch mit Denk-Text, Code-Block oder Text drumherum."""
    content = (content or "").strip()
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()  # Denk-Text mancher Modelle
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"[\[{].*[\]}]", content, re.S)
        if not match:
            raise
        data = json.loads(match.group(0))
    if isinstance(data, list) and data and isinstance(data[0], dict):
        data = data[0]
    if not isinstance(data, dict):
        raise ValueError("Antwort ist kein JSON-Objekt")
    return data


def _norm(key: str) -> str:
    return re.sub(r"[\s_\-]+", "", str(key)).lower()


def lookup(raw: dict, name: str):
    """Wert zu einer Variable finden, auch wenn das Modell Schreibweise oder Verschachtelung ändert."""
    if name in raw:
        return raw[name]
    wanted = _norm(name)
    for key, value in raw.items():
        if _norm(key) == wanted:
            return value
    for value in raw.values():  # z. B. {"variablen": {...}}
        if isinstance(value, dict) and not ({"wert", "value"} & value.keys()):
            found = lookup(value, name)
            if found is not None:
                return found
    return None


def has_expected_keys(content: str, variables: list[dict]) -> bool:
    """False, wenn das Modell ein eigenes Format erfunden hat (kein einziger erwarteter Schlüssel)."""
    try:
        answer = parse_json(content)
    except ValueError:
        return False
    return any(lookup(answer, v["name"]) is not None for v in variables) or isinstance(lookup(answer, ROWS_KEY), list)


def read_cells(raw: dict, variables: list[dict]) -> tuple[dict, dict]:
    """(Werte, Fundstellen) für die Variablen aus einem Antwortobjekt."""
    values, quotes = {}, {}
    for v in variables:
        item = lookup(raw, v["name"])
        if isinstance(item, dict) and ({"wert", "value", "fundstelle", "quote"} & item.keys()):
            value = item.get("wert", item.get("value"))
            quote = item.get("fundstelle", item.get("quote"))
        else:  # Modell hat das einfache Format geliefert
            value, quote = item, None
        values[v["name"]] = coerce(value, v.get("type", "text"))
        quotes[v["name"]] = quote if isinstance(quote, str) and quote.strip() else None
    return values, quotes


def read_answer(content: str, variables: list[dict]) -> tuple[dict, dict, list[dict]]:
    """(Werte je Dokument, Fundstellen, Positionen) mit Positionen = [{"values", "quotes"}]."""
    raw = parse_json(content)
    doc_vars, row_vars = split_variables(variables)
    values, quotes = read_cells(raw, doc_vars)
    rows = []
    items = lookup(raw, ROWS_KEY) if row_vars else None
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict):
            row_values, row_quotes = read_cells(item, row_vars)
            if any(v is not None for v in row_values.values()):
                rows.append({"values": row_values, "quotes": row_quotes})
    return values, quotes, rows
