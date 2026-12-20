"""Gespeicherte Einstellungen: Variablen und System-Prompt im Datenordner."""
import json
from pathlib import Path

import config
from llm import DEFAULT_SYSTEM_PROMPT

VARIABLES_FILE = Path(config.DATA_DIR) / "variables.json"
SYSTEM_PROMPT_FILE = Path(config.DATA_DIR) / "system_prompt.txt"

DEFAULT_VARIABLES = [
    {"name": "Dokumenttyp", "description": "Art des Dokuments, z. B. Rechnung, Vertrag, Angebot", "type": "text"},
    {"name": "Datum", "description": "Ausstellungsdatum des Dokuments", "type": "date"},
    {"name": "Absender", "description": "Name der Firma oder Person, die das Dokument erstellt hat", "type": "text"},
]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load_variables() -> list[dict]:
    if VARIABLES_FILE.exists():
        return json.loads(VARIABLES_FILE.read_text(encoding="utf-8"))
    return DEFAULT_VARIABLES


def save_variables(variables: list[dict]) -> list[dict]:
    _write(VARIABLES_FILE, json.dumps(variables, ensure_ascii=False, indent=2))
    return variables


def load_system_prompt() -> str:
    if SYSTEM_PROMPT_FILE.exists():
        text = SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()
        if text:
            return text
    return DEFAULT_SYSTEM_PROMPT


def save_system_prompt(text: str) -> str:
    """Leerer Text setzt auf den Standard zurück."""
    _write(SYSTEM_PROMPT_FILE, text.strip())
    return load_system_prompt()
