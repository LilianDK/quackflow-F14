"""Gespräch mit dem KI-Server über die OpenAI-kompatible Chat-Completions-API."""
import httpx

import config
import tracing

from . import api_key
from .answer import has_expected_keys, read_answer
from .prompts import build_messages, format_rule, response_schema


CERTIFICATE_HINT = ("Das Zertifikat des KI-Servers wird nicht anerkannt. Bei selbstsignierten Zertifikaten im eigenen Netz "
                    "LLM_VERIFY_TLS=false setzen (im Chart llm.verifyTls)")


def _is_certificate_error(exc: Exception) -> bool:
    return "CERTIFICATE_VERIFY_FAILED" in str(exc)


async def extract_variables(text: str, variables: list[dict], system_prompt: str | None, s) -> tuple[dict, dict, dict]:
    """s: Verbindungseinstellungen (storage.LLMSettings).
    Liefert (Werte, Fundstellen, Info) mit Info = {"raw": Antworttext, "prompt_tokens": ..., "multi": {...}, "rows": [...]}."""
    payload = {"model": s.model, "messages": build_messages(text, variables, system_prompt),
               "temperature": config.LLM_TEMPERATURE}
    if s.json_mode:
        # Festes Antwortschema: das Modell darf nur die definierten Variablen liefern
        payload["response_format"] = response_schema(variables)

    with tracing.observe(
        "llm-extract-variables", as_type="generation", model=s.model,
        model_parameters={"temperature": config.LLM_TEMPERATURE, "json_mode": s.json_mode},
        input=tracing.content(payload["messages"]),
        metadata={"variables": [v["name"] for v in variables], "text_chars": len(text),
                  "truncated": len(text) > config.LLM_MAX_CHARS},
    ) as gen:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT, verify=s.verify_tls) as client:
            data = await _complete(client, s, payload)
            if not has_expected_keys(_content(data), variables):
                # Modell hat ein eigenes Format erfunden: einmal mit klarer Korrektur nachfragen
                payload["messages"] = payload["messages"] + [
                    {"role": "assistant", "content": _content(data)},
                    {"role": "user", "content": "Diese Antwort hat das falsche Format. " + format_rule(variables)},
                ]
                data = await _complete(client, s, payload)
        usage = data.get("usage") or {}
        gen.update(output=tracing.content(_content(data)), usage_details=_usage(usage))

    values, quotes, multi, rows = read_answer(_content(data), variables)
    return values, quotes, {"raw": _content(data), "prompt_tokens": usage.get("prompt_tokens"),
                            "multi": multi, "rows": rows}


def _content(data: dict) -> str:
    return data["choices"][0]["message"].get("content") or ""


def _usage(usage: dict) -> dict | None:
    pairs = {"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens"), "total": usage.get("total_tokens")}
    return {k: v for k, v in pairs.items() if isinstance(v, int)} or None


async def _complete(client: httpx.AsyncClient, s, payload: dict) -> dict:
    resp = await client.post(f"{s.base_url}/chat/completions", json=payload, headers=api_key.headers(s.api_key))
    if resp.status_code in (400, 422) and payload.get("response_format", {}).get("type") == "json_schema":
        # Server kennt kein JSON-Schema: einfacher JSON-Modus
        payload["response_format"] = {"type": "json_object"}
        resp = await client.post(f"{s.base_url}/chat/completions", json=payload, headers=api_key.headers(s.api_key))
    resp.raise_for_status()
    return resp.json()


async def check(s) -> dict:
    """Prüft, ob der KI-Server erreichbar ist und das eingestellte Modell kennt. s: storage.LLMSettings."""
    result = {"llm_base_url": s.base_url, "llm_model": s.model}
    try:
        async with httpx.AsyncClient(timeout=5, verify=s.verify_tls) as client:
            r = await client.get(f"{s.base_url}/models", headers=api_key.headers(s.api_key))
    except api_key.ApiKeyError as exc:
        return {**result, "llm": f"nicht nutzbar ({exc})"}
    except httpx.HTTPError as exc:
        if _is_certificate_error(exc):
            return {**result, "llm": f"nicht erreichbar ({CERTIFICATE_HINT})"}
        return {**result, "llm": f"nicht erreichbar ({exc.__class__.__name__})"}
    if r.status_code in (401, 403):
        return {**result, "llm": f"lehnt den Zugriff ab ({r.status_code}). {api_key.describe(s.api_key)}".rstrip(".")}
    if r.status_code != 200:
        return {**result, "llm": f"Fehler {r.status_code}"}
    try:
        models = [m.get("id") for m in r.json().get("data", []) if m.get("id")]
    except (ValueError, AttributeError):
        return {**result, "llm": "Antwort ist keine OpenAI-kompatible Modellliste"}
    wanted = {s.model, f"{s.model}:latest"}  # Ollama: "gemma4" entspricht "gemma4:latest"
    return {**result, "llm": "ok" if not models or wanted & set(models) else "model_missing", "llm_models": models}


def error_text(exc: Exception, s) -> str:
    """KI-Fehler in einen lesbaren Satz übersetzen. s: storage.LLMSettings."""
    if isinstance(exc, api_key.ApiKeyError):
        return f"KI-Fehler: {exc}"
    if isinstance(exc, httpx.HTTPStatusError):
        try:  # OpenAI-/Ollama-Fehlerformat
            detail = exc.response.json().get("error", {})
            detail = detail.get("message") if isinstance(detail, dict) else detail
        except ValueError:
            detail = None
        text = api_key.redact(str(detail or exc.response.text[:300]), s.api_key)
        if exc.response.status_code in (401, 403):
            return f"KI-Fehler {exc.response.status_code}: {text.rstrip('.')}. {api_key.describe(s.api_key)}"
        return f"KI-Fehler {exc.response.status_code}: {text}"
    if isinstance(exc, httpx.HTTPError):
        if _is_certificate_error(exc):
            return f"KI nicht erreichbar: {CERTIFICATE_HINT}"
        return f"KI nicht erreichbar: {exc}"
    return f"KI-Antwort war kein gültiges JSON: {exc}"
