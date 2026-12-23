"""Verarbeitung eines PDFs: Text auslesen -> Werte finden (KI oder Regex) -> Fundstellen markieren."""
import base64
import re
from dataclasses import dataclass, field

import httpx

import extractor_client
import llm
import storage
import tracing
from regex_extract import extract_rows_with_regex, extract_with_regex

# Typische Kontextgrößen von Ollama und Co.: steht die Prompt-Länge genau darauf, wurde abgeschnitten
_CONTEXT_SIZES = {2048, 4096, 8192, 16384, 32768}


@dataclass
class Extraction:
    """Gefundene Werte eines Dokuments."""
    values: dict                                  # Variablen je Dokument
    quotes: dict                                  # Fundstellen dazu
    rows: list = field(default_factory=list)      # Positionen: [{"values", "quotes"}] (Variablen "je Position")
    method: str = "ki"
    notes: list = field(default_factory=list)

    def note(self, text: str | None) -> None:
        if text:
            self.notes.append(text)


async def process_pdf(filename: str, data: bytes, method: str, variables: list[dict]) -> dict:
    """method: "ki" = nur KI, "regex" = nur reguläre Ausdrücke, "auto" = KI, Lücken und Ausfälle per Regex."""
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
        found = await _find_values(text, method, variables)
    except _KIError as exc:
        result["error"] = str(exc)
        return result
    _, row_vars = llm.split_variables(variables)
    result.update(values=found.values, method=found.method, note=" ".join(found.notes) or None,
                  rows=[r["values"] for r in found.rows] if row_vars else None)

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


async def _find_values(text: str, method: str, variables: list[dict]) -> Extraction:
    if method == "regex":
        return _with_regex(text, variables)
    settings = storage.load_llm_settings()
    try:
        found = await _with_ki(text, variables, settings)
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


async def _with_ki(text: str, variables: list[dict], settings) -> Extraction:
    values, quotes, info = await llm.extract_variables(
        text, variables, storage.load_system_prompt(), settings)
    found = Extraction(values, quotes, info["rows"])
    found.note(_ki_hint(values, info))
    return found


def _with_regex(text: str, variables: list[dict]) -> Extraction:
    doc_vars, row_vars = llm.split_variables(variables)
    with tracing.observe("regex-extract", input={"variables": [v["name"] for v in variables]}) as span:
        values, quotes = extract_with_regex(text, doc_vars)
        span.update(output=tracing.content(values))
    return Extraction(values, quotes, extract_rows_with_regex(text, row_vars), method="regex")


def _fill_gaps_with_regex(found: Extraction, text: str, variables: list[dict]) -> None:
    """Automatisch: was die KI nicht gefunden hat, per Regex ergänzen."""
    doc_vars, row_vars = llm.split_variables(variables)
    missing = [v for v in doc_vars if found.values.get(v["name"]) is None]
    if missing:
        values, quotes = extract_with_regex(text, missing)
        filled = [name for name, value in values.items() if value is not None]
        for name in filled:
            found.values[name], found.quotes[name] = values[name], quotes.get(name)
        if filled:
            found.note(f"Per Regex ergänzt: {', '.join(filled)}.")
    if row_vars and not found.rows:
        found.rows = extract_rows_with_regex(text, row_vars)
        if found.rows:
            found.note("Positionen per Regex ergänzt.")


def _highlight_items(found: Extraction, variables: list[dict]) -> list[dict]:
    """Was im PDF markiert werden soll: [{name, quote, value}]."""
    doc_vars, row_vars = llm.split_variables(variables)
    cells = [(doc_vars, found.values, found.quotes)] + [(row_vars, r["values"], r["quotes"]) for r in found.rows]
    items = [{"name": v["name"], "quote": quotes.get(v["name"]), "value": values.get(v["name"])}
             for vars_, values, quotes in cells for v in vars_ if values.get(v["name"]) is not None]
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
    if values and all(v is None for v in values.values()) and not info.get("rows"):
        raw = " ".join((info.get("raw") or "").split())
        hints.append(f"Die KI hat keinen Wert gefunden. Antwort: {raw[:200] or '(leer)'}")
    return " ".join(hints) or None
