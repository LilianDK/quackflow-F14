"""Gespeicherte Einstellungen: Variablen und System-Prompt im Datenordner.

Jeder Browser hat eigene Einstellungen unter workspaces/<Kennung>/. Solange dort nichts gespeichert ist (oder ohne
Kennung, z. B. bei direkten API-Aufrufen), gelten die gemeinsamen Dateien im Datenordner als Startwerte.
"""
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

import config
from llm import DEFAULT_SYSTEM_PROMPT
from value_types import with_scope

VARIABLES_FILE = Path(config.DATA_DIR) / "variables.json"
SYSTEM_PROMPT_FILE = Path(config.DATA_DIR) / "system_prompt.txt"
WORKSPACES_DIR = Path(config.DATA_DIR) / "workspaces"
ACTIVE_PROFILE = "active_profile.txt"

DEFAULT_VARIABLES = [
    {"name": "Dokumenttyp", "description": "Art des Dokuments, z. B. Rechnung, Vertrag, Angebot", "type": "text"},
    {"name": "Datum", "description": "Ausstellungsdatum des Dokuments", "type": "date"},
    {"name": "Absender", "description": "Name der Firma oder Person, die das Dokument erstellt hat", "type": "text"},
]


def write_text(path: Path, text: str) -> None:
    """Erst daneben schreiben, dann austauschen: Bei einem Abbruch bleibt die alte Datei ganz."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def _own(shared: Path, workspace: str | None) -> Path:
    """Datei zum Schreiben: die eigene des Browsers, ohne Kennung die gemeinsame."""
    return WORKSPACES_DIR / workspace / shared.name if workspace else shared


def _current(shared: Path, workspace: str | None) -> Path:
    """Datei zum Lesen: die eigene des Browsers, falls vorhanden, sonst die gemeinsame."""
    own = _own(shared, workspace)
    return own if own.exists() else shared


def load_variables(workspace: str | None = None) -> list[dict]:
    path = _current(VARIABLES_FILE, workspace)
    if path.exists():
        return [with_scope(_drop_stale_hint(v)) for v in json.loads(path.read_text(encoding="utf-8"))]
    return [with_scope(v) for v in DEFAULT_VARIABLES]


def _drop_stale_hint(v: dict) -> dict:
    """Hinweis einer Standardvariable entfernen, wenn die Variable inzwischen anders heißt
    (z. B. "Datum" in "Projekt-ID" umbenannt, Hinweis "Ausstellungsdatum des Dokuments" blieb stehen)."""
    for default in DEFAULT_VARIABLES:
        if v.get("description") == default["description"] and v.get("name") != default["name"]:
            return {**v, "description": ""}
    return v


def save_variables(variables: list[dict], workspace: str | None = None) -> list[dict]:
    write_text(_own(VARIABLES_FILE, workspace), json.dumps(variables, ensure_ascii=False, indent=2))
    return variables


def load_system_prompt(workspace: str | None = None) -> str:
    path = _current(SYSTEM_PROMPT_FILE, workspace)
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        if text:
            return text
    return DEFAULT_SYSTEM_PROMPT


def save_system_prompt(text: str, workspace: str | None = None) -> str:
    """Leerer Text setzt auf den Standard zurück."""
    write_text(_own(SYSTEM_PROMPT_FILE, workspace), text.strip())
    return load_system_prompt(workspace)


def load_active_profile(workspace: str) -> str | None:
    """Kennung der Profilversion, die dieser Browser zuletzt geladen oder gespeichert hat."""
    path = WORKSPACES_DIR / workspace / ACTIVE_PROFILE
    return (path.read_text(encoding="utf-8") or None) if path.exists() else None


def save_active_profile(version_id: str, workspace: str) -> None:
    """Leer = kein Profil geladen."""
    write_text(WORKSPACES_DIR / workspace / ACTIVE_PROFILE, version_id)


# ---------- KI-Verbindung ----------
@dataclass
class LLMSettings:
    """Verbindung zur KI, ausschließlich aus der .env bzw. den Umgebungsvariablen (im Cluster: ConfigMap/Secret)."""
    base_url: str  # Adresse des Sprachmodells
    model: str  # Name des Modells
    api_key: str = ""  # Schlüssel für den Zugang, leer = ohne
    json_mode: bool = True  # Antwort als JSON erzwingen
    verify_tls: bool = True  # Zertifikat des Servers prüfen


def load_llm_settings() -> LLMSettings:
    return LLMSettings(config.LLM_BASE_URL.rstrip("/"), config.LLM_MODEL, config.LLM_API_KEY,
                       config.LLM_JSON_MODE, config.LLM_VERIFY_TLS)
