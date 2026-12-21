"""Ausschreibungen, eigene Felder und Testnutzer als JSON-Dateien im Datenordner speichern (genau ein Prozess schreibt)."""
import json
import math
import os
import threading
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from models import CustomField, CustomFieldIn, FieldChange, Phase, Status, Tender, TenderIn, User, UserIn

DATA_DIR = Path(os.getenv("DATA_DIR", "./data"))
ADMIN = User(id="admin", name="Admin", right="admin")
DEFAULT_USERS = [
    User(id="test-sehen", name="Testnutzer (sehen)", right="sehen"),
    User(id="test-anlegen", name="Testnutzer (anlegen)", right="anlegen"),
]
_lock = threading.Lock()


def _read(name: str, model, default):
    path = DATA_DIR / name
    if not path.exists():
        return default()
    return [model(**item) for item in json.loads(path.read_text(encoding="utf-8"))]


def _write(name: str, items: list) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / name
    tmp = path.with_suffix(".tmp")   # erst vollständig schreiben, dann ersetzen
    tmp.write_text(json.dumps([i.model_dump(mode="json") for i in items], ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


# ---------- Ausschreibungen ----------


def _examples() -> list[Tender]:
    """Erfundene Einträge, damit die Tabelle beim ersten Start nicht leer ist."""
    today = date.today()
    rows = [
        # Titel, Auftraggeber, Status, Frist in Tagen, entdeckt vor Tagen, Volumen, Verantwortlich, Notiz
        ("Einführung eines Dokumentenmanagementsystems", "Musterstadt", Status.evaluierung, 5, 12, 480000, "Person A",
         "Referenzen aus dem öffentlichen Bereich gefordert. Kapazität im Team klären."),
        ("Rahmenvertrag IT-Beratung", "Beispiel-Landesamt", Status.evaluierung, 16, 9, 1200000, "Person B",
         "Mehrere Lose. Prüfen, welche Lose passen."),
        ("Relaunch der Unternehmenswebsite", "Muster GmbH", Status.entdeckt, 23, 1, 90000, "", ""),
        ("Betrieb einer Kubernetes-Plattform", "Beispielwerke AG", Status.entdeckt, 34, 2, None, "", "Volumen nicht angegeben."),
        ("Schulungen zur Informationssicherheit", "Hochschule Beispielhausen", Status.entdeckt, None, 0, 35000, "", ""),
        ("Datenplattform für Verkehrsdaten", "Verkehrsverbund Muster", Status.bid, 11, 20, 650000, "Person A", "Angebot wird erstellt."),
        ("Austausch von Netzwerkhardware", "Kreis Beispielland", Status.no_bid, 8, 15, 210000, "Person B", "Passt nicht zum Portfolio."),
    ]
    phases = [Phase.norming, Phase.storming, Phase.forming, Phase.forming, Phase.forming, Phase.performing, Phase.storming]
    return [
        Tender(id=f"beispiel-{i}", example=True, title=title, client=client, source="Beispielportal", status=status, phase=phases[i - 1],
               deadline=None if due is None else today + timedelta(days=due), discovered=today - timedelta(days=age),
               volume_eur=volume, owner=owner, notes=notes)
        for i, (title, client, status, due, age, volume, owner, notes) in enumerate(rows, 1)
    ]


def _load() -> list[Tender]:
    return _read("tenders.json", Tender, _examples)


def _save(tenders: list[Tender]) -> None:
    _write("tenders.json", tenders)


def _check_custom(values: dict, old: dict) -> dict:
    """Werte der eigenen Felder gegen die Felddefinition prüfen. Unveränderte Werte bleiben immer gültig."""
    result = {}
    for field in _load_fields():
        value = values.get(field.id)
        if value is None or value == "":
            continue
        if value != old.get(field.id) and not _fits(field, value):
            raise ValueError(f"Der Wert für „{field.name}“ passt nicht zum Feldtyp.")
        result[field.id] = value
    return result


def _fits(field: CustomField, value) -> bool:
    if field.type == "boolean":
        return isinstance(value, bool)
    if field.type == "number":
        return isinstance(value, float) and math.isfinite(value)
    if not isinstance(value, str):
        return False
    if field.type == "select":
        return value in field.options
    if field.type == "date":
        try:
            return date.fromisoformat(value).isoformat() == value
        except ValueError:
            return False
    return len(value) <= 2000


def list_tenders() -> list[Tender]:
    with _lock:
        return _load()


def create(data: TenderIn) -> Tender:
    with _lock:
        data.custom = _check_custom(data.custom, {})
        tender = Tender(id=uuid4().hex, **data.model_dump())
        _save(_load() + [tender])
        return tender


def update(tender_id: str, data: TenderIn) -> Tender | None:
    with _lock:
        tenders = _load()
        for i, old in enumerate(tenders):
            if old.id == tender_id:
                data.custom = _check_custom(data.custom, old.custom)
                tenders[i] = Tender(id=old.id, example=old.example, **data.model_dump())
                _save(tenders)
                return tenders[i]
    return None


def delete(tender_id: str) -> bool:
    with _lock:
        tenders = _load()
        rest = [t for t in tenders if t.id != tender_id]
        if len(rest) == len(tenders):
            return False
        _save(rest)
        return True


def delete_examples() -> None:
    with _lock:
        _save([t for t in _load() if not t.example])


# ---------- Eigene Felder ----------
def _load_fields() -> list[CustomField]:
    return _read("fields.json", CustomField, list)


def list_fields() -> list[CustomField]:
    with _lock:
        return _load_fields()


def _unique(name: str, others: list) -> None:
    if name.casefold() in {o.name.casefold() for o in others}:
        raise ValueError(f"„{name}“ gibt es schon.")


def create_field(data: CustomFieldIn) -> CustomField:
    with _lock:
        fields = _load_fields()
        _unique(data.name, fields)
        field = CustomField(id=uuid4().hex, **data.model_dump())
        _write("fields.json", fields + [field])
        return field


def update_field(field_id: str, data: FieldChange) -> CustomField | None:
    with _lock:
        fields = _load_fields()
        for i, old in enumerate(fields):
            if old.id == field_id:
                _unique(data.name, fields[:i] + fields[i + 1:])
                if old.type == "select" and not data.options:
                    raise ValueError("Eine Auswahl braucht mindestens eine Option.")
                fields[i] = old.model_copy(update=data.model_dump())
                _write("fields.json", fields)
                return fields[i]
    return None


def delete_field(field_id: str) -> bool:
    """Feld samt seinen Werten in allen Ausschreibungen löschen."""
    with _lock:
        fields = _load_fields()
        rest = [f for f in fields if f.id != field_id]
        if len(rest) == len(fields):
            return False
        tenders = _load()
        if any(field_id in t.custom for t in tenders):
            for t in tenders:
                t.custom.pop(field_id, None)
            _save(tenders)
        _write("fields.json", rest)
        return True


# ---------- Testnutzer ----------
def _load_users() -> list[User]:
    return _read("users.json", User, lambda: list(DEFAULT_USERS))


def list_users() -> list[User]:
    with _lock:
        return [ADMIN] + _load_users()


def create_user(data: UserIn) -> User:
    with _lock:
        users = _load_users()
        _unique(data.name, [ADMIN] + users)
        user = User(id=uuid4().hex, **data.model_dump())
        _write("users.json", users + [user])
        return user


def update_user(user_id: str, data: UserIn) -> User | None:
    with _lock:
        users = _load_users()
        for i, old in enumerate(users):
            if old.id == user_id:
                _unique(data.name, [ADMIN] + users[:i] + users[i + 1:])
                users[i] = User(id=old.id, **data.model_dump())
                _write("users.json", users)
                return users[i]
    return None


def delete_user(user_id: str) -> bool:
    with _lock:
        users = _load_users()
        rest = [u for u in users if u.id != user_id]
        if len(rest) == len(users):
            return False
        _write("users.json", rest)
        return True
