"""Profile: Variablen und System-Prompt je Kunde unter einem Namen speichern, mit Versionen.

Alle Profile liegen in einer Datei im Datenordner und sind für alle sichtbar. Eine gespeicherte Version wird nie
geändert, jede Änderung ergibt die nächste Version. Profile werden archiviert statt gelöscht.
"""
import json
import uuid
from datetime import date
from pathlib import Path
from threading import Lock

import config
import storage
from value_types import with_scope

PROFILES_FILE = Path(config.DATA_DIR) / "profiles.json"
_lock = Lock()  # Lesen, Ändern und Schreiben gehören zusammen (die App läuft mit genau einem Prozess)


class ProfileError(ValueError):
    """Anfrage passt nicht zum gespeicherten Stand, Text ist für die Oberfläche."""


class ProfileNotFound(LookupError):
    pass


def _read() -> list[dict]:
    return json.loads(PROFILES_FILE.read_text(encoding="utf-8")) if PROFILES_FILE.exists() else []


def _save(profiles: list[dict]) -> None:
    storage.write_text(PROFILES_FILE, json.dumps(profiles, ensure_ascii=False, indent=2))


def _find(profiles: list[dict], profile_id: str) -> dict:
    for p in profiles:
        if p["id"] == profile_id:
            return p
    raise ProfileNotFound("Dieses Profil gibt es nicht.")


def version_id(profile_id: str, version: int) -> str:
    return f"{profile_id}-v{version}"


def _entry(profile: dict, version: dict) -> dict:
    """Ein Eintrag je Version, so wie ihn die Oberfläche anzeigt."""
    return {**{k: profile[k] for k in ("customer", "name", "description", "archived")}, **version,
            "variables": [with_scope(v) for v in version["variables"]],
            "profile_id": profile["id"], "id": version_id(profile["id"], version["version"])}


def _new_version(number: int, creator: str, llm: str, note: str, variables: list[dict], system_prompt: str) -> dict:
    if not variables:
        raise ProfileError("Bitte zuerst mindestens eine Variable definieren.")
    return {"version": number,                 # laufende Nummer der Version
            "date": date.today().isoformat(),  # Datum, an dem sie angelegt wurde
            "creator": creator,                # wer sie angelegt hat
            "llm": llm,                        # Sprachmodell, mit dem die Version erprobt ist
            "note": note,                      # Notiz, was sich geändert hat
            "variables": variables,            # Werte, die aus dem Dokument gelesen werden
            "system_prompt": system_prompt}    # Anweisung an das Sprachmodell


def list_versions() -> list[dict]:
    return [_entry(p, v) for p in _read() for v in p["versions"]]


def load_all() -> list[dict]:
    return _read()


def get(profile_id: str) -> dict:
    return _find(_read(), profile_id)


def create(customer: str, name: str, description: str, creator: str, llm: str,
           variables: list[dict], system_prompt: str) -> dict:
    with _lock:
        profiles = _read()
        for p in profiles:
            if (p["customer"].casefold(), p["name"].casefold()) == (customer.casefold(), name.casefold()):
                raise ProfileError("Dieses Profil gibt es für den Kunden schon" + (" (archiviert)." if p["archived"] else "."))
        version = _new_version(1, creator, llm, "", variables, system_prompt)
        profile = {"id": uuid.uuid4().hex, "customer": customer, "name": name, "description": description,
                   "archived": False, "versions": [version]}
        _save([*profiles, profile])
    return _entry(profile, version)


def add_version(profile_id: str, note: str, creator: str, llm: str, variables: list[dict], system_prompt: str) -> dict:
    with _lock:
        profiles = _read()
        profile = _find(profiles, profile_id)
        if profile["archived"]:
            raise ProfileError("Das Profil ist archiviert. Bitte zuerst wiederherstellen.")
        version = _new_version(profile["versions"][-1]["version"] + 1, creator, llm, note, variables, system_prompt)
        profile["versions"].append(version)
        _save(profiles)
    return _entry(profile, version)


def set_archived(profile_id: str, archived: bool) -> None:
    with _lock:
        profiles = _read()
        _find(profiles, profile_id)["archived"] = archived
        _save(profiles)


def get_version(profile_id: str, version: int) -> dict:
    profile = _find(_read(), profile_id)
    for v in profile["versions"]:
        if v["version"] == version:
            return _entry(profile, v)
    raise ProfileNotFound("Diese Version gibt es nicht.")
