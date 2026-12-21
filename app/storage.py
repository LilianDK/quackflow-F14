"""Gespeicherte Einstellungen: Variablen und System-Prompt im Datenordner."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import config
from llm import DEFAULT_SYSTEM_PROMPT

VARIABLES_FILE = Path(config.DATA_DIR) / "variables.json"
SYSTEM_PROMPT_FILE = Path(config.DATA_DIR) / "system_prompt.txt"
LLM_FILE = Path(config.DATA_DIR) / "llm.json"
FORMAT_FILE = Path(config.DATA_DIR) / "prompt_format.json"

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


def load_free_format() -> bool:
    """True: Das Antwortformat steht im System-Prompt, die Variablen werden nicht verwendet."""
    if FORMAT_FILE.exists():
        return bool(json.loads(FORMAT_FILE.read_text(encoding="utf-8")).get("free"))
    return False


def save_free_format(free: bool) -> bool:
    _write(FORMAT_FILE, json.dumps({"free": free}))
    return free


# ---------- KI-Verbindung ----------
@dataclass
class LLMSettings:
    """Verbindung zur KI. Werte aus der Oberfläche (data/llm.json) haben Vorrang vor der .env."""
    base_url: str
    model: str
    api_key: str = ""
    json_mode: bool = True
    verify_ssl: bool = True


def env_llm_settings() -> LLMSettings:
    return LLMSettings(config.LLM_BASE_URL, config.LLM_MODEL, config.LLM_API_KEY, config.LLM_JSON_MODE, config.LLM_VERIFY_SSL)


def load_llm_settings() -> LLMSettings:
    settings = asdict(env_llm_settings())
    if LLM_FILE.exists():
        saved = json.loads(LLM_FILE.read_text(encoding="utf-8"))
        settings.update({k: v for k, v in saved.items() if k in settings and v is not None})
    settings["base_url"] = settings["base_url"].rstrip("/")
    return LLMSettings(**settings)


def save_llm_settings(settings: LLMSettings) -> LLMSettings:
    _write(LLM_FILE, json.dumps(asdict(settings), ensure_ascii=False, indent=2))
    return load_llm_settings()


def reset_llm_settings() -> LLMSettings:
    """Zurück zu den Werten aus der .env."""
    LLM_FILE.unlink(missing_ok=True)
    return load_llm_settings()
