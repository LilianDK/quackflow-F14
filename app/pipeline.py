"""Verarbeitung eines PDFs: Text auslesen -> Werte finden (KI oder Regex) -> Fundstellen markieren."""
import base64
import itertools
import math
import re
from dataclasses import dataclass, field

import httpx

import extractor_client
import llm
import storage
import tracing
from regex_extract import extract_multi_with_regex, extract_rows_with_regex, extract_with_regex

# Typische Kontextgrößen von Ollama und Co.: steht die Prompt-Länge genau darauf, wurde abgeschnitten
_CONTEXT_SIZES = {2048, 4096, 8192, 16384, 32768}
# Schutz vor einem zu weit gefassten Muster: mehrere Variablen "mehrfach" multiplizieren sich
MAX_ROWS = 5000


@dataclass
class Extraction:
    """Gefundene Werte eines Dokuments."""
    values: dict                                  # Variablen je Dokument
    quotes: dict                                  # Fundstellen dazu
    multi: dict = field(default_factory=dict)     # Variablen "mehrfach": {Name: [{"value", "quote"}]}
    rows: list = field(default_factory=list)      # Positionen: [{"values", "quotes"}] (Variablen "je Position")
    method: str = "ki"  # Verfahren, mit dem die Werte gefunden wurden
    notes: list = field(default_factory=list)  # Hinweise zum Auslesen für die Oberfläche

    def note(self, text: str | None) -> None:
        if text:
            self.notes.append(text)


async def process_pdf(filename: str, data: bytes, method: str, variables: list[dict], system_prompt: str = "") -> dict:
    """system_prompt: leer = Standard. method: "ki" = nur KI, "regex" = nur reguläre Ausdrücke, "auto" = KI, Lücken und Ausfälle per Regex."""
    result = {"filename": filename, "values": None, "rows": None, "error": None,
              "page_count": None, "method": None, "note": None, "found": []}

    # 1) Text auslesen
    try:
        text, result["page_count"] = await _read_text(filename, data)
    except extractor_client.ExtractorError as exc:
        result["error"] = str(exc)
        return result
    if not text:
        result["error"] = "Kein Text im PDF gefunden (evtl. eingescanntes Dokument ohne Textebene)."
        return result

    # 2) Werte finden
    try:
        found = await _find_values(text, method, variables, system_prompt)
    except _KIError as exc:
        result["error"] = str(exc)
        return result
    rows = _combine(found, variables)
    result.update(values=found.values, method=found.method, note=" ".join(found.notes) or None, rows=rows)

    # 3) Fundstellen im PDF orange markieren (optional: ohne Markierung bleibt das Ergebnis gültig)
    items = _highlight_items(found, variables)
    if items:
        with tracing.observe("pdf-highlight", input={"variables": [i["name"] for i in items]}) as span:
            try:
                pdf, result["found"] = await extractor_client.highlight(filename, data, items)
                result["pdf_base64"] = base64.b64encode(pdf).decode()
                span.update(output={"found": result["found"]})
            except extractor_client.ExtractorError as exc:
                span.update(level="WARNING", status_message=str(exc))
    return result


def _combine(found: Extraction, variables: list[dict]) -> list[dict] | None:
    """Ergebniszeilen: jeder Wert einer Variable "mehrfach" mit jeder Position. None = eine Zeile je Dokument."""
    _, multi_vars, row_vars = llm.split_variables(variables)
    positions = [r["values"] for r in found.rows]
    if not multi_vars:
        return positions if row_vars else None
    columns = [[{v["name"]: c["value"]} for c in found.multi.get(v["name"], [])] or [{v["name"]: None}] for v in multi_vars]
    columns.append(positions or [{v["name"]: None for v in row_vars}])
    total = math.prod(map(len, columns))
    if total > MAX_ROWS:
        found.note(f"Nur die ersten {MAX_ROWS} von {total} Kombinationen, bitte die Suchmuster enger fassen.")
    return [{k: value for part in combination for k, value in part.items()}
            for combination in itertools.islice(itertools.product(*columns), MAX_ROWS)]


async def _read_text(filename: str, data: bytes) -> tuple[str, int]:
    """(Text, Seitenzahl). Text ist leer, wenn das PDF keine Textebene hat."""
    with tracing.observe("pdf-extract", input={"filename": filename, "bytes": len(data)}) as span:
        try:
            extracted = await extractor_client.extract_text(filename, data)
        except extractor_client.ExtractorError as exc:
            span.update(level="ERROR", status_message=str(exc))
            raise
        span.update(output={"page_count": extracted["page_count"], "char_count": extracted["char_count"]})
    return (extracted["text"] if extracted["char_count"] else ""), extracted["page_count"]


class _KIError(Exception):
    """KI ausgefallen und Methode "nur KI": kein Ersatz per Regex."""


async def _find_values(text: str, method: str, variables: list[dict], system_prompt: str = "") -> Extraction:
    if method == "regex":
        return _with_regex(text, variables)
    settings = storage.load_llm_settings()
    try:
        found = await _with_ki(text, variables, system_prompt, settings)
    except (httpx.HTTPError, llm.ApiKeyError, ValueError, KeyError) as exc:  # Netzwerk-, HTTP- oder JSON-Fehler der KI
        error = llm.error_text(exc, settings).rstrip(".")
        if method == "ki":
            raise _KIError(error)
        found = _with_regex(text, variables)
        found.note(f"{error}. Ersatzweise per Regex ausgelesen.")
        return found
    if method == "auto":
        _fill_gaps_with_regex(found, text, variables)
    return found


async def _with_ki(text: str, variables: list[dict], system_prompt: str, settings) -> Extraction:
    values, quotes, info = await llm.extract_variables(
        text, variables, system_prompt, settings)
    found = Extraction(values, quotes, info["multi"], info["rows"])
    found.note(_ki_hint(values, info))
    return found


def _with_regex(text: str, variables: list[dict]) -> Extraction:
    doc_vars, multi_vars, row_vars = llm.split_variables(variables)
    with tracing.observe("regex-extract", input={"variables": [v["name"] for v in variables]}) as span:
        values, quotes = extract_with_regex(text, doc_vars)
        span.update(output=tracing.content(values))
    return Extraction(values, quotes, extract_multi_with_regex(text, multi_vars),
                      extract_rows_with_regex(text, row_vars), method="regex")


def _fill_gaps_with_regex(found: Extraction, text: str, variables: list[dict]) -> None:
    """Automatisch: was die KI nicht gefunden hat, per Regex ergänzen."""
    doc_vars, multi_vars, row_vars = llm.split_variables(variables)
    filled = []
    missing = [v for v in doc_vars if found.values.get(v["name"]) is None]
    if missing:
        values, quotes = extract_with_regex(text, missing)
        filled = [name for name, value in values.items() if value is not None]
        for name in filled:
            found.values[name], found.quotes[name] = values[name], quotes.get(name)
    missing_multi = [v for v in multi_vars if not found.multi.get(v["name"])]
    for name, cells in extract_multi_with_regex(text, missing_multi).items():
        if cells:
            found.multi[name] = cells
            filled.append(name)
    if filled:
        found.note(f"Per Regex ergänzt: {', '.join(filled)}.")
    if row_vars and not found.rows:
        found.rows = extract_rows_with_regex(text, row_vars)
        if found.rows:
            found.note("Positionen per Regex ergänzt.")


def _highlight_items(found: Extraction, variables: list[dict]) -> list[dict]:
    """Was im PDF markiert werden soll: [{name, quote, value}]."""
    doc_vars, _, row_vars = llm.split_variables(variables)
    cells = [(doc_vars, found.values, found.quotes)] + [(row_vars, r["values"], r["quotes"]) for r in found.rows]
    items = [{"name": v["name"], "quote": quotes.get(v["name"]), "value": values.get(v["name"])}
             for vars_, values, quotes in cells for v in vars_ if values.get(v["name"]) is not None]
    items += [{"name": name, "quote": c["quote"], "value": c["value"]} for name, cells in found.multi.items() for c in cells]
    # sehr kurze Zahlen (Menge "1", Position "2") kämen überall im Dokument vor: nicht markieren
    return [i for i in items if not _tiny(i["quote"] if i["quote"] is not None else i["value"])]


def _tiny(value) -> bool:
    return bool(re.fullmatch(r"\d{1,2}([.,]0+)?", str(value).strip()))


def _ki_hint(values: dict, info: dict) -> str | None:
    """Hinweis, wenn die KI-Antwort verdächtig ist (alles leer oder Prompt abgeschnitten)."""
    hints = []
    if info.get("prompt_tokens") in _CONTEXT_SIZES:
        hints.append(f"Der KI-Server hat den Text vermutlich auf {info['prompt_tokens']} Tokens gekürzt "
                     "(Kontextfenster zu klein, bei Ollama OLLAMA_CONTEXT_LENGTH erhöhen).")
    asked = values or info.get("multi")
    if asked and all(v is None for v in values.values()) and not any((info.get("multi") or {}).values()) and not info.get("rows"):
        raw = " ".join((info.get("raw") or "").split())
        hints.append(f"Die KI hat keinen Wert gefunden. Antwort: {raw[:200] or '(leer)'}")
    return " ".join(hints) or None
