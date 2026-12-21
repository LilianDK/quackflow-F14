"""Anbindung an ein On-Prem-LLM über die OpenAI-kompatible Chat-Completions-API."""
import json
import re

import httpx

import config
import tracing
from value_types import TYPE_HINTS, coerce


DEFAULT_SYSTEM_PROMPT = (
    "Du bist ein präzises System zur Informationsextraktion aus Dokumenten. "
    "Antworte ausschließlich mit einem einzigen JSON-Objekt, ohne Erklärungen und ohne Markdown. "
    "Wenn ein Wert im Dokument nicht vorkommt, setze null. Erfinde keine Werte."
)


def format_rule(variables: list[dict]) -> str:
    keys = ", ".join(f'"{v["name"]}"' for v in variables)
    return ("VERBINDLICHES ANTWORTFORMAT: Antworte nur mit einem JSON-Objekt. Es enthält genau diese Schlüssel, "
            f"wörtlich so geschrieben: {keys}. Jeder Wert ist ein Objekt {{\"wert\": ..., \"fundstelle\": ...}}. "
            "Keine anderen Schlüssel, keine Listen, keine eigene Struktur.")


def build_messages(text: str, variables: list[dict], system_prompt: str | None = None) -> list[dict]:
    lines = []
    for v in variables:
        lines.append(f'- "{v["name"]}" ({TYPE_HINTS.get(v.get("type", "text"), "Zeichenkette")}): {v.get("description", "")}')
    keys = ", ".join(f'"{v["name"]}"' for v in variables)
    # Das Antwortformat hängt immer hinten am System-Prompt, damit ein angepasster Prompt es nicht aushebelt
    system = (system_prompt or DEFAULT_SYSTEM_PROMPT) + "\n\n" + format_rule(variables)
    # Dokument zuerst, Aufgabe am Ende: Schneidet der KI-Server einen zu langen Prompt vorne ab
    # (z. B. Ollama bei kleinem Kontextfenster), bleibt die Aufgabe erhalten.
    user = (
        "DOKUMENT:\n\"\"\"\n"
        + text[: config.LLM_MAX_CHARS]
        + "\n\"\"\"\n\n"
        + "AUFGABE: Extrahiere die folgenden Variablen aus dem Dokument oben:\n"
        + "\n".join(lines)
        + f"\n\nAntworte mit einem JSON-Objekt, das genau diese Schlüssel enthält: {keys}.\n"
        + 'Jeder Schlüssel enthält ein Objekt {"wert": ..., "fundstelle": "..."}. '
        + '"fundstelle" ist der Text, aus dem du den Wert entnommen hast, wörtlich und zeichengenau aus dem Dokument kopiert '
        + "(nur die betreffenden Wörter, höchstens eine Zeile). Wenn der Wert fehlt: {\"wert\": null, \"fundstelle\": null}."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


_SCHEMA_TYPES = {"number": ["number", "null"], "boolean": ["boolean", "null"]}


def response_schema(variables: list[dict]) -> dict:
    """OpenAI-kompatibles JSON-Schema (von Ollama, vLLM, LM Studio unterstützt)."""
    props = {
        v["name"]: {
            "type": "object",
            "properties": {
                "wert": {"type": _SCHEMA_TYPES.get(v.get("type", "text"), ["string", "null"])},
                "fundstelle": {"type": ["string", "null"]},
            },
            "required": ["wert", "fundstelle"],
            "additionalProperties": False,
        }
        for v in variables
    }
    return {"type": "json_schema", "json_schema": {"name": "extraktion", "strict": True, "schema": {
        "type": "object", "properties": props, "required": list(props), "additionalProperties": False}}}


def parse_any_json(content: str):
    """JSON aus der Antwort lösen (Objekt oder Liste), auch mit Denk-Text oder Code-Block drumherum."""
    content = (content or "").strip()
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()  # Denk-Text mancher Modelle
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"[\[{].*[\]}]", content, re.S)
        if not match:
            raise
        return json.loads(match.group(0))


def parse_json(content: str) -> dict:
    data = parse_any_json(content)
    if isinstance(data, list) and data and isinstance(data[0], dict):
        data = data[0]
    if not isinstance(data, dict):
        raise ValueError("Antwort ist kein JSON-Objekt")
    return data


def _norm(key: str) -> str:
    return re.sub(r"[\s_\-]+", "", str(key)).lower()


def _lookup(raw: dict, name: str):
    """Wert zu einer Variable finden, auch wenn das Modell Schreibweise oder Verschachtelung ändert."""
    if name in raw:
        return raw[name]
    wanted = _norm(name)
    for key, value in raw.items():
        if _norm(key) == wanted:
            return value
    for value in raw.values():  # z. B. {"variablen": {...}}
        if isinstance(value, dict) and not ({"wert", "value"} & value.keys()):
            found = _lookup(value, name)
            if found is not None:
                return found
    return None


async def extract_variables(text: str, variables: list[dict], system_prompt: str | None, s) -> tuple[dict, dict, dict]:
    """s: Verbindungseinstellungen (storage.LLMSettings).
    Liefert (Werte, Fundstellen, Info) mit Info = {"raw": Antworttext, "prompt_tokens": ...}."""
    payload = {
        "model": s.model,
        "messages": build_messages(text, variables, system_prompt),
        "temperature": config.LLM_TEMPERATURE,
    }
    if s.json_mode:
        # Festes Antwortschema: das Modell darf nur die definierten Variablen liefern
        payload["response_format"] = response_schema(variables)

    params = {"temperature": config.LLM_TEMPERATURE, "json_mode": s.json_mode}
    with tracing.observe(
        "llm-extract-variables", as_type="generation", model=s.model,
        model_parameters=params, input=tracing.content(payload["messages"]),
        metadata={"variables": [v["name"] for v in variables], "text_chars": len(text),
                  "truncated": len(text) > config.LLM_MAX_CHARS},
    ) as gen:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT, verify=s.verify_ssl) as client:
            data = await _complete(client, s, payload)
            content = data["choices"][0]["message"].get("content") or ""
            try:
                matched = any(_lookup(parse_json(content), v["name"]) is not None for v in variables)
            except ValueError:
                matched = False
            if not matched:
                # Modell hat ein eigenes Format erfunden: einmal mit klarer Korrektur nachfragen
                payload["messages"] = payload["messages"] + [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": "Diese Antwort hat das falsche Format. " + format_rule(variables)},
                ]
                data = await _complete(client, s, payload)
                content = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage") or {}
        gen.update(
            output=tracing.content(content),
            usage_details={k: v for k, v in {"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens"),
                                             "total": usage.get("total_tokens")}.items() if isinstance(v, int)} or None,
        )

    raw = parse_json(content)
    values, quotes = {}, {}
    for v in variables:
        item = _lookup(raw, v["name"])
        if isinstance(item, dict) and ({"wert", "value", "fundstelle", "quote"} & item.keys()):
            value = item.get("wert", item.get("value"))
            quote = item.get("fundstelle", item.get("quote"))
        else:  # Modell hat das einfache Format geliefert
            value, quote = item, None
        values[v["name"]] = coerce(value, v.get("type", "text"))
        quotes[v["name"]] = quote if isinstance(quote, str) and quote.strip() else None
    return values, quotes, {"raw": content, "prompt_tokens": usage.get("prompt_tokens")}


async def extract_free(text: str, system_prompt: str, s) -> tuple[object, dict]:
    """Freies Format: Der System-Prompt bestimmt die JSON-Struktur, die App gibt nichts vor.
    Liefert (JSON der KI, Info)."""
    user = ("DOKUMENT:\n\"\"\"\n" + text[: config.LLM_MAX_CHARS] + "\n\"\"\"\n\n"
            "AUFGABE: Wende deine Anweisungen auf das Dokument oben an. Antworte nur mit JSON im dort beschriebenen Format.")
    payload = {"model": s.model, "temperature": config.LLM_TEMPERATURE,
               "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user}]}
    if s.json_mode:
        payload["response_format"] = {"type": "json_object"}
    with tracing.observe(
        "llm-extract-free", as_type="generation", model=s.model,
        model_parameters={"temperature": config.LLM_TEMPERATURE, "json_mode": s.json_mode},
        input=tracing.content(payload["messages"]),
        metadata={"text_chars": len(text), "truncated": len(text) > config.LLM_MAX_CHARS},
    ) as gen:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT, verify=s.verify_ssl) as client:
            data = await _complete(client, s, payload)
        content = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage") or {}
        gen.update(output=tracing.content(content))
    return parse_any_json(content), {"raw": content, "prompt_tokens": usage.get("prompt_tokens")}


async def _complete(client: httpx.AsyncClient, s, payload: dict) -> dict:
    resp = await client.post(f"{s.base_url}/chat/completions", json=payload, headers=_headers(s))
    if resp.status_code in (400, 422) and payload.get("response_format", {}).get("type") == "json_schema":
        # Server kennt kein JSON-Schema: einfacher JSON-Modus
        payload["response_format"] = {"type": "json_object"}
        resp = await client.post(f"{s.base_url}/chat/completions", json=payload, headers=_headers(s))
    resp.raise_for_status()
    return resp.json()


def _headers(s) -> dict:
    return {"Authorization": f"Bearer {s.api_key}"} if s.api_key else {}


async def check(s) -> dict:
    """Prüft, ob der KI-Server erreichbar ist und das eingestellte Modell kennt. s: storage.LLMSettings."""
    result = {"llm_base_url": s.base_url, "llm_model": s.model}
    try:
        async with httpx.AsyncClient(timeout=5, verify=s.verify_ssl) as client:
            r = await client.get(f"{s.base_url}/models", headers=_headers(s))
    except httpx.HTTPError as exc:
        return {**result, "llm": f"nicht erreichbar ({exc.__class__.__name__})"}
    if r.status_code != 200:
        return {**result, "llm": f"Fehler {r.status_code}"}
    try:
        models = [m.get("id") for m in r.json().get("data", []) if m.get("id")]
    except (ValueError, AttributeError):
        return {**result, "llm": "Antwort ist keine OpenAI-kompatible Modellliste"}
    wanted = {s.model, f"{s.model}:latest"}  # Ollama: "gemma4" entspricht "gemma4:latest"
    return {**result, "llm": "ok" if not models or wanted & set(models) else "model_missing", "llm_models": models}


def error_text(exc: Exception) -> str:
    """KI-Fehler in einen lesbaren Satz übersetzen."""
    if isinstance(exc, httpx.HTTPStatusError):
        try:  # OpenAI-/Ollama-Fehlerformat
            detail = exc.response.json().get("error", {})
            detail = detail.get("message") if isinstance(detail, dict) else detail
        except ValueError:
            detail = None
        return f"KI-Fehler {exc.response.status_code}: {detail or exc.response.text[:300]}"
    if isinstance(exc, httpx.HTTPError):
        return f"KI nicht erreichbar: {exc}"
    return f"KI-Antwort war kein gültiges JSON: {exc}"
