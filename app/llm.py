"""Anbindung an ein On-Prem-LLM über die OpenAI-kompatible Chat-Completions-API."""
import json
import re
from datetime import datetime

import httpx

import config
import tracing

TYPE_HINTS = {
    "text": "Zeichenkette",
    "number": "Zahl (Punkt als Dezimaltrenner, ohne Tausendertrennzeichen und ohne Einheit)",
    "date": "Datum im Format JJJJ-MM-TT",
    "boolean": "true oder false",
    "alnum": "Zeichenfolge aus Buchstaben und Ziffern (z. B. IBAN, Rechnungs- oder Kundennummer), genau wie im Dokument",
}


DEFAULT_SYSTEM_PROMPT = (
    "Du bist ein präzises System zur Informationsextraktion aus Dokumenten. "
    "Antworte ausschließlich mit einem einzigen JSON-Objekt, ohne Erklärungen und ohne Markdown. "
    "Wenn ein Wert im Dokument nicht vorkommt, setze null. Erfinde keine Werte."
)


def build_messages(text: str, variables: list[dict], system_prompt: str | None = None) -> list[dict]:
    lines = []
    for v in variables:
        lines.append(f'- "{v["name"]}" ({TYPE_HINTS.get(v.get("type", "text"), "Zeichenkette")}): {v.get("description", "")}')
    keys = ", ".join(f'"{v["name"]}"' for v in variables)
    system = system_prompt or DEFAULT_SYSTEM_PROMPT
    user = (
        "Extrahiere die folgenden Variablen aus dem Dokument:\n"
        + "\n".join(lines)
        + f"\n\nDas JSON-Objekt muss genau diese Schlüssel enthalten: {keys}.\n"
        + 'Jeder Schlüssel enthält ein Objekt {"wert": ..., "fundstelle": "..."}. '
        + '"fundstelle" ist der Text, aus dem du den Wert entnommen hast, wörtlich und zeichengenau aus dem Dokument kopiert '
        + "(nur die betreffenden Wörter, höchstens eine Zeile). Wenn der Wert fehlt: {\"wert\": null, \"fundstelle\": null}.\n\n"
        + "DOKUMENT:\n\"\"\"\n"
        + text[: config.LLM_MAX_CHARS]
        + "\n\"\"\""
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse_json(content: str) -> dict:
    content = content.strip()
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, re.S)
        if match:
            return json.loads(match.group(0))
        raise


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


async def extract_variables(text: str, variables: list[dict], system_prompt: str | None = None):
    payload = {
        "model": config.LLM_MODEL,
        "messages": build_messages(text, variables, system_prompt),
        "temperature": config.LLM_TEMPERATURE,
    }
    if config.LLM_JSON_MODE:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {}

    params = {"temperature": config.LLM_TEMPERATURE, "json_mode": config.LLM_JSON_MODE}
    with tracing.observe(
        "llm-extract-variables", as_type="generation", model=config.LLM_MODEL,
        model_parameters=params, input=tracing.content(payload["messages"]),
        metadata={"variables": [v["name"] for v in variables], "text_chars": len(text),
                  "truncated": len(text) > config.LLM_MAX_CHARS},
    ) as gen:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT, verify=config.LLM_VERIFY_SSL) as client:
            resp = await client.post(f"{config.LLM_BASE_URL}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        gen.update(
            output=tracing.content(content),
            usage_details={k: v for k, v in {"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens"),
                                             "total": usage.get("total_tokens")}.items() if isinstance(v, int)} or None,
        )

    raw = parse_json(content)
    values, quotes = {}, {}
    for v in variables:
        item = raw.get(v["name"])
        if isinstance(item, dict) and ({"wert", "value", "fundstelle", "quote"} & item.keys()):
            value = item.get("wert", item.get("value"))
            quote = item.get("fundstelle", item.get("quote"))
        else:  # Modell hat das einfache Format geliefert
            value, quote = item, None
        values[v["name"]] = coerce(value, v.get("type", "text"))
        quotes[v["name"]] = quote if isinstance(quote, str) and quote.strip() else None
    return values, quotes
