"""spotter-ARC · Übersicht der Ausschreibungen, die entdeckt und für ein Angebot evaluiert werden.

Aufbau:
  models.py    Datenmodelle
  storage.py   Speichern im Datenordner, Beispieldaten, Prüfung eigener Felder
  static/      Oberfläche (Aussehen: static/css/theme.css)
"""
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import storage
from models import CustomField, CustomFieldIn, FieldChange, Tender, TenderIn, User, UserIn

BASE = Path(__file__).parent
VERSION = (BASE / "VERSION").read_text(encoding="utf-8").strip()
BUILD = os.getenv("APP_BUILD", "").strip()
app = FastAPI(title="spotter-ARC", version=VERSION)
NOT_FOUND = "Diese Ausschreibung gibt es nicht mehr."


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/health")
def health():
    return {"app": "ok", "version": VERSION, "build": BUILD}


@app.get("/api/tenders")
def get_tenders() -> list[Tender]:
    return storage.list_tenders()


@app.post("/api/tenders", status_code=201)
def post_tender(body: TenderIn) -> Tender:
    return storage.create(body)


@app.put("/api/tenders/{tender_id}")
def put_tender(tender_id: str, body: TenderIn) -> Tender:
    tender = storage.update(tender_id, body)
    if tender is None:
        raise HTTPException(404, NOT_FOUND)
    return tender


@app.delete("/api/tenders/{tender_id}", status_code=204)
def delete_tender(tender_id: str) -> None:
    if not storage.delete(tender_id):
        raise HTTPException(404, NOT_FOUND)


@app.delete("/api/examples", status_code=204)
def delete_examples() -> None:
    storage.delete_examples()


# ---------- Rechte ----------
# ACHTUNG: Das ist noch keine Anmeldung. Der Browser nennt den gewählten Testnutzer selbst, damit sich die Rechte
# ausprobieren lassen. Vor dem echten Betrieb muss current_user durch eine richtige Anmeldung ersetzt werden.
def current_user(x_test_user: str = Header("admin")) -> User:
    for user in storage.list_users():
        if user.id == x_test_user:
            return user
    raise HTTPException(403, "Diesen Testnutzer gibt es nicht mehr.")


def admin_only(user: User = Depends(current_user)) -> None:
    if user.right != "admin":
        raise HTTPException(403, "Das darf nur der Admin.")


def may_create_fields(user: User = Depends(current_user)) -> None:
    if user.right not in ("admin", "anlegen"):
        raise HTTPException(403, "Dieser Nutzer darf Felder nur sehen.")


@app.exception_handler(ValueError)
async def invalid_value(request: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


# ---------- Eigene Felder ----------
@app.get("/api/fields")
def get_fields() -> list[CustomField]:
    return storage.list_fields()


@app.post("/api/fields", status_code=201, dependencies=[Depends(may_create_fields)])
def post_field(body: CustomFieldIn) -> CustomField:
    return storage.create_field(body)


@app.put("/api/fields/{field_id}", dependencies=[Depends(admin_only)])
def put_field(field_id: str, body: FieldChange) -> CustomField:
    field = storage.update_field(field_id, body)
    if field is None:
        raise HTTPException(404, "Dieses Feld gibt es nicht mehr.")
    return field


@app.delete("/api/fields/{field_id}", status_code=204, dependencies=[Depends(admin_only)])
def delete_field(field_id: str) -> None:
    if not storage.delete_field(field_id):
        raise HTTPException(404, "Dieses Feld gibt es nicht mehr.")


# ---------- Testnutzer ----------
@app.get("/api/users")
def get_users() -> list[User]:
    return storage.list_users()


@app.post("/api/users", status_code=201, dependencies=[Depends(admin_only)])
def post_user(body: UserIn) -> User:
    return storage.create_user(body)


@app.put("/api/users/{user_id}", dependencies=[Depends(admin_only)])
def put_user(user_id: str, body: UserIn) -> User:
    user = storage.update_user(user_id, body)
    if user is None:
        raise HTTPException(404, "Diesen Testnutzer gibt es nicht mehr.")
    return user


@app.delete("/api/users/{user_id}", status_code=204, dependencies=[Depends(admin_only)])
def delete_user(user_id: str) -> None:
    if not storage.delete_user(user_id):
        raise HTTPException(404, "Diesen Testnutzer gibt es nicht mehr.")


@app.middleware("http")
async def no_stale_static(request, call_next):
    """Browser soll Oberflächen-Dateien nach einem Update immer neu prüfen."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")
