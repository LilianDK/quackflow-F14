"""Gespräch mit dem KI-Server über die OpenAI-kompatible Chat-Completions-API."""
import ssl
from pathlib import Path

import httpx

import config
import tracing

from .answer import has_expected_keys, read_answer
from .prompts import build_messages, format_rule, response_schema


class CAFileError(Exception):
    """Das hinterlegte CA-Zertifikat (LLM_CA_FILE) fehlt oder ist unbrauchbar."""


def _verify(s) -> ssl.SSLContext | bool:
    """Zertifikatsprüfung für httpx: aus, Standard oder Standard plus eigenes CA-Zertifikat."""
    if not s.verify_ssl or not s.ca_file:
        return s.verify_ssl
    context = httpx.create_ssl_context()
    try:
        data = Path(s.ca_file).read_bytes()
        if b"-----BEGIN" in data:
            context.load_verify_locations(cafile=s.ca_file)
        else:  # Windows exportiert Zertifikate standardmäßig binär (DER)
            context.load_verify_locations(cadata=data)
    except (OSError, ValueError) as exc:  # ssl.SSLError ist ein OSError
        reason = "nicht gefunden" if isinstance(exc, FileNotFoundError) else f"nicht lesbar ({exc})"
        raise CAFileError(f"CA-Zertifikat {s.ca_file} {reason}, bitte LLM_CA_FILE prüfen") from exc
    return context


def _untrusted(exc: Exception) -> bool:
    return "CERTIFICATE_VERIFY_FAILED" in str(exc)


async def extract_variables(text: str, variables: list[dict], system_prompt: str | None, s) -> tuple[dict, dict, dict]:
    """s: Verbindungseinstellungen (storage.LLMSettings).
    Liefert (Werte, Fundstellen, Info) mit Info = {"raw": Antworttext, "prompt_tokens": ..., "rows": [...]}."""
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
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT, verify=_verify(s)) as client:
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

    values, quotes, rows = read_answer(_content(data), variables)
    return values, quotes, {"raw": _content(data), "prompt_tokens": usage.get("prompt_tokens"), "rows": rows}


def _content(data: dict) -> str:
    return data["choices"][0]["message"].get("content") or ""


def _usage(usage: dict) -> dict | None:
    pairs = {"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens"), "total": usage.get("total_tokens")}
    return {k: v for k, v in pairs.items() if isinstance(v, int)} or None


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
        async with httpx.AsyncClient(timeout=5, verify=_verify(s)) as client:
            r = await client.get(f"{s.base_url}/models", headers=_headers(s))
    except CAFileError as exc:
        return {**result, "llm": f"nicht erreichbar ({exc})"}
    except httpx.HTTPError as exc:
        if _untrusted(exc):
            return {**result, "llm": f"nicht erreichbar (Zertifikat nicht akzeptiert: {exc})"}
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
    if isinstance(exc, CAFileError):
        return f"KI nicht erreichbar: {exc}"
    if isinstance(exc, httpx.HTTPError) and _untrusted(exc):
        return ("KI nicht erreichbar: Zertifikat des KI-Servers wird nicht akzeptiert, "
                f"bitte CA-Zertifikat über LLM_CA_FILE hinterlegen ({exc})")
    if isinstance(exc, httpx.HTTPError):
        return f"KI nicht erreichbar: {exc}"
    return f"KI-Antwort war kein gültiges JSON: {exc}"
