"""Was an die KI geht: System-Prompt, Aufgabe mit den Variablen und das verbindliche Antwortformat."""
import config
from value_types import TYPE_HINTS

DEFAULT_SYSTEM_PROMPT = (
    "Du bist ein präzises System zur Informationsextraktion aus Dokumenten.\n"
    "Regeln:\n"
    "- Übernimm nur Werte, die wörtlich im Dokument stehen. Erfinde, ergänze oder berechne nichts.\n"
    "- Wenn ein Wert nicht eindeutig im Dokument steht, setze null. Lieber null als ein geratener Wert.\n"
    "- Achte auf die Beschriftung: Nimm den Wert, der zur gesuchten Bezeichnung gehört, nicht einen ähnlichen "
    "(z. B. Netto- statt Bruttopreis, Bestellnummer statt Rechnungsnummer).\n"
    "- Bei Tabellen: eine Position je Tabellenzeile, Werte aus derselben Zeile. Summen-, Zwischensummen-, "
    "MwSt.- und Gesamtzeilen sind keine Positionen. Werte aus einer Zelle, die über mehrere Zeilen umbricht, "
    "gehören zusammen.\n"
    "- Antworte ausschließlich mit einem einzigen JSON-Objekt, ohne Erklärungen und ohne Markdown."
)

ROWS_KEY = "positionen"


def split_variables(variables: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """(einmal je Dokument, mehrfach je Dokument, je Position)"""
    def having(scope):
        return [v for v in variables if v.get("scope", "once") == scope]
    return having("once"), having("multi"), having("row")


def _keys(variables: list[dict]) -> str:
    return ", ".join(f'"{v["name"]}"' for v in variables)


def _answer_keys(variables: list[dict]) -> str:
    """Schlüssel der Antwort: Variablen je Dokument und, falls nötig, die Liste der Positionen."""
    doc_vars, multi_vars, row_vars = split_variables(variables)
    return _keys(doc_vars + multi_vars + ([{"name": ROWS_KEY}] if row_vars else []))


def format_rule(variables: list[dict]) -> str:
    doc_vars, multi_vars, row_vars = split_variables(variables)
    rule = ("VERBINDLICHES ANTWORTFORMAT: Antworte nur mit einem JSON-Objekt. Es enthält genau diese Schlüssel, "
            f"wörtlich so geschrieben: {_answer_keys(variables)}. ")
    if doc_vars:
        rule += f'Die Werte von {_keys(doc_vars)} sind jeweils ein Objekt {{"wert": ..., "fundstelle": ...}}. '
    if multi_vars:
        rule += (f'Die Werte von {_keys(multi_vars)} sind jeweils eine Liste mit einem Objekt '
                 '{"wert": ..., "fundstelle": ...} je gefundenem Wert, ohne Treffer eine leere Liste. ')
    if row_vars:
        rule += (f'"{ROWS_KEY}" ist eine Liste mit einem Objekt je Tabellenzeile (Position). Jedes dieser Objekte enthält '
                 f'genau die Schlüssel {_keys(row_vars)}, jeweils als {{"wert": ..., "fundstelle": ...}}. ')
    return rule + "Keine anderen Schlüssel und keine eigene Struktur."


def _describe(v: dict) -> str:
    hint = TYPE_HINTS.get(v.get("type", "text"), "Zeichenkette")
    return f'- "{v["name"]}" ({hint}){": " + v["description"] if v.get("description") else ""}'


def build_messages(text: str, variables: list[dict], system_prompt: str | None = None) -> list[dict]:
    doc_vars, multi_vars, row_vars = split_variables(variables)
    # Das Antwortformat hängt immer hinten am System-Prompt, damit ein angepasster Prompt es nicht aushebelt
    system = (system_prompt or DEFAULT_SYSTEM_PROMPT) + "\n\n" + format_rule(variables)
    task = []
    if doc_vars:
        task.append("Extrahiere diese Werte einmal je Dokument:\n" + "\n".join(map(_describe, doc_vars)))
    if multi_vars:
        task.append("Diese Werte können im Dokument mehrfach vorkommen. Liste jeden verschiedenen Wert genau einmal auf, "
                    "auch wenn mehrere Werte in einer Zeile stehen:\n" + "\n".join(map(_describe, multi_vars)))
    if row_vars:
        task.append(f'Extrahiere diese Werte für jede Tabellenzeile (Position) und liste sie unter "{ROWS_KEY}":\n'
                    + "\n".join(map(_describe, row_vars)))
    # Dokument zuerst, Aufgabe am Ende: Schneidet der KI-Server einen zu langen Prompt vorne ab
    # (z. B. Ollama bei kleinem Kontextfenster), bleibt die Aufgabe erhalten.
    user = (
        "DOKUMENT:\n\"\"\"\n"
        + text[: config.LLM_MAX_CHARS]
        + "\n\"\"\"\n\nAUFGABE: "
        + "\n\n".join(task)
        + f"\n\nAntworte mit einem JSON-Objekt, das genau diese Schlüssel enthält: {_answer_keys(variables)}.\n"
        + 'Jeder Wert ist ein Objekt {"wert": ..., "fundstelle": "..."}. '
        + '"fundstelle" ist der Text, aus dem du den Wert entnommen hast, wörtlich und zeichengenau aus dem Dokument kopiert '
        + "(nur die betreffenden Wörter, höchstens eine Zeile). Wenn der Wert fehlt: {\"wert\": null, \"fundstelle\": null}."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


_SCHEMA_TYPES = {"number": ["number", "null"], "boolean": ["boolean", "null"]}


def _cell_schema(v: dict) -> dict:
    return {
        "type": "object",
        "properties": {
            "wert": {"type": _SCHEMA_TYPES.get(v.get("type", "text"), ["string", "null"])},
            "fundstelle": {"type": ["string", "null"]},
        },
        "required": ["wert", "fundstelle"],
        "additionalProperties": False,
    }


def _object_schema(variables: list[dict]) -> dict:
    props = {v["name"]: _cell_schema(v) for v in variables}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def response_schema(variables: list[dict]) -> dict:
    """OpenAI-kompatibles JSON-Schema (von Ollama, vLLM, LM Studio unterstützt)."""
    doc_vars, multi_vars, row_vars = split_variables(variables)
    schema = _object_schema(doc_vars)
    for v in multi_vars:
        schema["properties"][v["name"]] = {"type": "array", "items": _cell_schema(v)}
        schema["required"].append(v["name"])
    if row_vars:
        schema["properties"][ROWS_KEY] = {"type": "array", "items": _object_schema(row_vars)}
        schema["required"].append(ROWS_KEY)
    return {"type": "json_schema", "json_schema": {"name": "extraktion", "strict": True, "schema": schema}}
