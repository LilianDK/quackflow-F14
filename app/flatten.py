"""Freies Antwortformat: beliebiges JSON der KI in Tabellenzeilen umwandeln.

Beispiel: {"projekt_ids": ["A", "B"], "positionen": [{"menge": "10"}, {"menge": "2"}]}
wird zu zwei Zeilen {"projekt_ids": "A, B", "menge": "10"} und {"projekt_ids": "A, B", "menge": "2"}.
Die längste Liste von Objekten bestimmt die Zeilen, alles andere wird in jeder Zeile wiederholt.
"""


def _is_rows(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(i, dict) for i in value)


def _cells(data: dict, prefix: str = "", skip: str | None = None) -> dict:
    """Ein Objekt flach machen: verschachtelte Schlüssel mit Punkt, Listen als Text."""
    out = {}
    for key, value in data.items():
        name = f"{prefix}{key}"
        if name == skip:
            continue
        if isinstance(value, dict):
            out.update(_cells(value, f"{name}."))
        elif _is_rows(value):
            out[name] = "; ".join(", ".join(f"{k}: {v}" for k, v in _cells(i).items()) for i in value)
        elif isinstance(value, list):
            out[name] = ", ".join("" if i is None else str(i) for i in value) or None
        else:
            out[name] = value
    return out


def _row_lists(data: dict, prefix: str = "") -> list[tuple[str, list]]:
    found = []
    for key, value in data.items():
        if _is_rows(value):
            found.append((f"{prefix}{key}", value))
        elif isinstance(value, dict):
            found += _row_lists(value, f"{prefix}{key}.")
    return found


def to_rows(data) -> list[dict]:
    if _is_rows(data):
        return [_cells(i) for i in data]
    if not isinstance(data, dict):
        return [{"Antwort": data}]
    lists = _row_lists(data)
    if not lists:
        return [_cells(data)]
    path, items = max(lists, key=lambda pair: len(pair[1]))
    common = _cells(data, skip=path)
    rows = [_cells(item) for item in items]
    # Spaltennamen der Positionen kurz halten, nur bei Namensgleichheit den Listennamen voranstellen
    clash = set(common) & {k for row in rows for k in row}
    return [{**common, **{(f"{path}.{k}" if k in clash else k): v for k, v in row.items()}} for row in rows]


def columns(rows: list[dict]) -> list[str]:
    """Alle Spalten in der Reihenfolge ihres ersten Auftretens."""
    seen = {}
    for row in rows:
        for key in row:
            seen.setdefault(key, None)
    return list(seen)
