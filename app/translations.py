"""Hinweise zu den Variablen, Beschreibungen und Notizen der Profile auf Deutsch und Englisch.

Regeln und Prompt stehen in bilingual.py, die Ablage in bilingual_texts.py. Gespeichert bleibt immer der Wortlaut, den jemand geschrieben hat:
Mit ihm ist ein Profil erprobt, und eine gespeicherte Version ändert sich nie. Die Übersetzung ist nur für die Anzeige.
"""
import json
import logging

import httpx

import bilingual
import bilingual_texts
import profiles
import storage
from llm import api_key

VARIABLES = ("*.description",)
PROFILE = ("description", "versions.*.note", "versions.*.variables.*.description")
VERSION = ("description", "note", "variables.*.description")   # ein Eintrag je Version, siehe profiles._entry
DEFAULT = "variables/default"
TIMEOUT = 300   # Sekunden je Text
_log = logging.getLogger("translation")


def _documents():
    yield DEFAULT, storage.load_variables(), VARIABLES
    for file in storage.WORKSPACES_DIR.glob("*/variables.json"):
        yield f"variables/{file.parent.name}", json.loads(file.read_text(encoding="utf-8")), VARIABLES
    for profile in profiles.load_all():
        yield f"profile/{profile['id']}", profile, PROFILE


texts = bilingual_texts.Texts(lambda: storage.WORKSPACES_DIR.parent / "translations.db", _documents)


def _ask(prompt: str) -> str | None:
    s = storage.load_llm_settings()
    payload = {"model": s.model, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "stream": False}
    try:
        r = httpx.post(f"{s.base_url}/chat/completions", json=payload, headers=api_key.headers(s.api_key), verify=s.verify_tls,
                       timeout=httpx.Timeout(TIMEOUT, connect=10))
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""
    except Exception as exc:   # noqa: BLE001  egal warum: Die Übersetzung bleibt ausstehend und wird später nachgeholt
        _log.warning("model not usable for translations: %s", type(exc).__name__)
        return None


worker = bilingual.Worker(texts, _ask, lambda: storage.load_llm_settings().model)


# ---------- Variablen ----------
def _place(workspace: str | None) -> str:
    own = workspace and (storage.WORKSPACES_DIR / workspace / "variables.json").exists()
    return f"variables/{workspace}" if own else DEFAULT


def variables(workspace: str | None, lang: str) -> list[dict]:
    return texts.shown(_place(workspace), storage.load_variables(workspace), VARIABLES, lang)


def save_variables(new: list[dict], workspace: str | None, lang: str) -> list[dict]:
    where = f"variables/{workspace}" if workspace else DEFAULT
    stored = texts.accept(where, new, storage.load_variables(workspace), VARIABLES, lang, copied_from=[_place(workspace)])
    storage.save_variables(stored, workspace)
    worker.wake()
    return variables(workspace, lang)


# ---------- Profile ----------
def versions(lang: str) -> list[dict]:
    return [version(entry, lang) for entry in profiles.list_versions()]


def version(entry: dict, lang: str) -> dict:
    return texts.shown(f"profile/{entry['profile_id']}", entry, VERSION, lang)


def saved(entry: dict, workspace: str, lang: str) -> dict:
    """Nach dem Speichern einer Version: Beschreibung und Notiz sind neu, die Hinweise kommen aus den Einstellungen des Browsers."""
    where = f"profile/{entry['profile_id']}"
    texts.accept(where, {"description": entry["description"], "note": entry["note"]}, None, VERSION, lang, entry["creator"])
    texts.copy(_place(workspace), where, entry["variables"], VARIABLES)
    worker.wake()
    return version(entry, lang)


def loaded(entry: dict, workspace: str) -> None:
    texts.copy(f"profile/{entry['profile_id']}", f"variables/{workspace}", entry["variables"], VARIABLES)
    worker.wake()


def of_variables(workspace: str | None) -> dict:
    where = _place(workspace)
    return {"waiting": texts.waiting(where, storage.load_variables(workspace), VARIABLES), "log": texts.log(where)}


def of_profile(profile_id: str) -> dict:
    profile = profiles.get(profile_id)
    where = f"profile/{profile_id}"
    return {"waiting": texts.waiting(where, profile, PROFILE), "log": texts.log(where)}
