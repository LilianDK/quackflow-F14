"""Verarbeitung eines PDFs: Text auslesen -> Werte finden (KI oder Regex) -> Fundstellen markieren."""
import base64
import re

import httpx

import extractor_client
import flatten
import llm
import storage
import tracing
from regex_extract import extract_rows_with_regex, extract_with_regex


async def process_pdf(filename: str, data: bytes, method: str, variables: list[dict]) -> dict:
    """method: "ki" = nur KI, "regex" = nur reguläre Ausdrücke, "auto" = KI, bei Ausfall Regex."""
    result = {"filename": filename, "values": None, "rows": None, "columns": None, "error": None,
              "page_count": None, "method": None, "note": None, "found": []}

    # 1) Text auslesen
    with tracing.observe("pdf-extract", input={"filename": filename, "bytes": len(data)}) as span:
        try:
            extracted = await extractor_client.extract_text(filename, data)
        except extractor_client.ExtractorError as exc:
            span.update(level="ERROR", status_message=str(exc))
            result["error"] = str(exc)
            return result
        span.update(output={"page_count": extracted["page_count"], "char_count": extracted["char_count"]})
    result["page_count"] = extracted["page_count"]
    if extracted["char_count"] == 0:
        result["error"] = "Kein Text im PDF gefunden (evtl. eingescanntes Dokument ohne Textebene)."
        return result

    # 2) Werte finden
    text = extracted["text"]
    doc_vars, row_vars = llm.split_variables(variables)
    if storage.load_free_format():
        return await _process_free(result, filename, data, text)
    quotes: dict = {}
    row_items: list = []  # [{"values", "quotes"}] je Tabellenzeile (Variablen "Je Position")
    ki_error = None
    if method in ("ki", "auto"):
        try:
            result["values"], quotes, info = await llm.extract_variables(
                text, variables, storage.load_system_prompt(), storage.load_llm_settings())
            row_items = info["rows"]
            result["method"] = "ki"
            result["note"] = _ki_hint(result["values"], info)
        except (httpx.HTTPError, ValueError, KeyError) as exc:  # Netzwerk-, HTTP- oder JSON-Fehler der KI
            ki_error = llm.error_text(exc)
        if ki_error and method == "ki":
            result["error"] = ki_error
            return result
    if method == "regex" or ki_error:
        with tracing.observe("regex-extract", input={"variables": [v["name"] for v in variables]}) as span:
            result["values"], quotes = extract_with_regex(text, doc_vars)
            row_items = extract_rows_with_regex(text, row_vars)
            span.update(output=tracing.content(result["values"]))
        result["method"] = "regex"
        if ki_error:
            result["note"] = f"{ki_error}. Ersatzweise per Regex ausgelesen."
    elif method == "auto":
        # Automatisch: was die KI nicht gefunden hat, per Regex ergänzen
        missing = [v for v in doc_vars if result["values"].get(v["name"]) is None]
        if missing:
            regex_values, regex_quotes = extract_with_regex(text, missing)
            filled = [name for name, value in regex_values.items() if value is not None]
            for name in filled:
                result["values"][name], quotes[name] = regex_values[name], regex_quotes.get(name)
            if filled:
                result["note"] = " ".join(filter(None, [result["note"], f"Per Regex ergänzt: {', '.join(filled)}."]))
        if row_vars and not row_items:
            row_items = extract_rows_with_regex(text, row_vars)
            if row_items:
                result["note"] = " ".join(filter(None, [result["note"], "Positionen per Regex ergänzt."]))
    if row_vars:
        result["rows"] = [r["values"] for r in row_items]

    # 3) Fundstellen im PDF orange markieren (optional: ohne Markierung bleibt das Ergebnis gültig)
    items = [{"name": v["name"], "quote": quotes.get(v["name"]), "value": result["values"].get(v["name"])}
             for v in doc_vars if result["values"].get(v["name"]) is not None]
    for r in row_items:
        items += [{"name": v["name"], "quote": r["quotes"].get(v["name"]), "value": r["values"].get(v["name"])}
                  for v in row_vars if r["values"].get(v["name"]) is not None]
    # sehr kurze Zahlen (Menge "1", Position "2") kämen überall im Dokument vor: nicht markieren
    items = [i for i in items if not _tiny(i["quote"] if i["quote"] is not None else i["value"])]
    if items:
        with tracing.observe("pdf-highlight", input={"variables": [i["name"] for i in items]}) as span:
            try:
                pdf, result["found"] = await extractor_client.highlight(filename, data, items)
                result["pdf_base64"] = base64.b64encode(pdf).decode()
                span.update(output={"found": result["found"]})
            except extractor_client.ExtractorError as exc:
                span.update(level="WARNING", status_message=str(exc))
    return result


async def _process_free(result: dict, filename: str, data: bytes, text: str) -> dict:
    """Freies Format: Struktur aus dem System-Prompt, eine Tabellenzeile je Listeneintrag (z. B. Position)."""
    try:
        raw, info = await llm.extract_free(text, storage.load_system_prompt(), storage.load_llm_settings())
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        result["error"] = llm.error_text(exc)
        return result
    result["rows"] = flatten.to_rows(raw)
    result["columns"] = flatten.columns(result["rows"])
    result["method"] = "ki"
    result["note"] = _ki_hint({}, info)
    if not any(v not in (None, "") for row in result["rows"] for v in row.values()):
        result["note"] = " ".join(filter(None, [result["note"], "Die KI hat keinen Wert gefunden. Antwort: "
                                                 + (" ".join(info["raw"].split())[:200] or "(leer)")]))

    # Gefundene Werte im PDF markieren (jeden Wert einmal)
    items, seen = [], set()
    for row in result["rows"]:
        for name, value in row.items():
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                continue
            # zusammengefasste Listen ("A, B") einzeln suchen
            for part in {str(value), *str(value).split(", ")}:
                # sehr kurze Zahlen (Menge "1", Position "2") kämen überall im Dokument vor
                if part.strip() and part not in seen and not re.fullmatch(r"\d{1,2}", part.strip()):
                    seen.add(part)
                    items.append({"name": name, "quote": part, "value": part})
    if items:
        try:
            pdf, result["found"] = await extractor_client.highlight(filename, data, items[:300])
            result["pdf_base64"] = base64.b64encode(pdf).decode()
        except extractor_client.ExtractorError:
            pass
    return result


def _tiny(value) -> bool:
    return bool(re.fullmatch(r"\d{1,2}([.,]0+)?", str(value).strip()))


# Typische Kontextgrößen von Ollama und Co.: steht die Prompt-Länge genau darauf, wurde abgeschnitten
_CONTEXT_SIZES = {2048, 4096, 8192, 16384, 32768}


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
