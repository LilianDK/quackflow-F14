"""quackflow-F14 · Haupt-API: Web-Oberfläche, Einstellungen, Verarbeitung und Excel-Export.

Aufbau:
  storage.py           Variablen und System-Prompt je Browser speichern, KI-Verbindung aus der .env
  profiles.py          Profile mit Kunde und Versionen, für alle sichtbar
  pipeline.py          ein PDF verarbeiten (Extractor -> KI oder Regex -> Markierung)
  translations.py      Hinweise, Beschreibungen und Notizen in zwei Sprachen (bilingual.py, bilingual_texts.py)
  extractor_client.py  Aufrufe an den Extractor-Microservice
  llm/                 Aufrufe an die interne KI-Infrastruktur (Prompt, Antwort, HTTP)
  regex_extract.py     Extraktion ohne KI
  archive.py           PDFs aus ZIP-Archiven holen
  excel.py             Excel-Datei bauen
  static/              Oberfläche (Aussehen: static/css/theme.css)
"""
import base64
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import config
import extractor_client
import llm
import profiles
import storage
import tracing
import translations
from archive import pdfs_from_zip
from bilingual import language
from excel import build_workbook
from models import Archived, ExportRequest, Method, NewProfile, NewVersion, SystemPrompt, Variable
from pipeline import process_pdf

HERE = Path(__file__).parent
# Versionsnummer steht in app/VERSION (bei jeder Änderung hochzählen), Release Notes in app/RELEASE_NOTES.md
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
NOTES = {"de": "RELEASE_NOTES.md", "en": "RELEASE_NOTES.en.md"}
BUILD = os.getenv("APP_BUILD", "").strip()  # im Cluster der Image-Tag (sha-…), nur in /api/health
MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    translations.worker.start()
    yield
    translations.worker.stop()
    tracing.flush()  # offene Langfuse-Traces beim Beenden senden


# FastAPIs eigenes Tracing bleibt aus: Es würde sich an Langfuse hängen und "process-pdf" wäre dort nicht mehr der oberste Eintrag.
app = FastAPI(title="quackflow-F14", version=VERSION, lifespan=lifespan, telemetry={"tracing": False})


# Kennung des Browsers (von der Oberfläche erzeugt). Keine Anmeldung: Sie trennt nur die Einstellungen.
Workspace = Annotated[str | None, Header(alias="X-Workspace", pattern=r"^[0-9a-f]{32}$")]

# Sprache der Texte in Anfrage und Antwort: de oder en, ohne Angabe Deutsch
Language = Annotated[str, Depends(lambda x_language=Header(None): language(x_language))]


async def read_upload(file: UploadFile) -> bytes:
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"Datei größer als {config.MAX_UPLOAD_MB} MB.")
    return data


# ---------- Status ----------
@app.get("/healthz")
def healthz():
    """Leichter Lebenszeichen-Check für Kubernetes (prüft weder Extractor noch KI)."""
    return {"status": "ok"}


@app.get("/api/health")
async def health():
    return {"app": "ok", "version": app.version, "build": BUILD, "tracing": tracing.enabled(),
            "extractor": await extractor_client.check(), **await llm.check(storage.load_llm_settings())}


# ---------- Einstellungen ----------
@app.get("/api/release-notes")
def release_notes(lang: Literal["de", "en"] = "de"):
    """Inhalt von app/RELEASE_NOTES.md (oder der englischen Fassung) für das Info-Fenster in der Kopfzeile."""
    path = HERE / NOTES[lang]
    return {"version": VERSION, "markdown": path.read_text(encoding="utf-8") if path.exists() else ""}


@app.get("/api/variables")
def get_variables(lang: Language, workspace: Workspace = None):
    return translations.variables(workspace, lang)


@app.put("/api/variables")
def put_variables(variables: list[Variable], lang: Language, workspace: Workspace = None):
    names = [v.name for v in variables]
    if len(names) != len(set(names)):
        raise HTTPException(400, "Variablennamen müssen eindeutig sein.")
    return translations.save_variables([v.model_dump() for v in variables], workspace, lang)


@app.get("/api/variables/translations")
def get_variables_translations(workspace: Workspace = None):
    """Herkunft der Übersetzungen: Quelle, Übersetzung, Richtung, Zeit, Modell, Version der Anweisung und Person."""
    return translations.of_variables(workspace)


def _prompt_response(workspace: str | None) -> dict:
    return {"prompt": storage.load_system_prompt(workspace), "default": llm.DEFAULT_SYSTEM_PROMPT}


@app.get("/api/system-prompt")
def get_system_prompt(workspace: Workspace = None):
    return _prompt_response(workspace)


@app.put("/api/system-prompt")
def put_system_prompt(body: SystemPrompt, workspace: Workspace = None):
    """Leerer Text setzt auf den Standard zurück."""
    storage.save_system_prompt(body.prompt, workspace)
    return _prompt_response(workspace)


# ---------- Profile ----------
@app.exception_handler(profiles.ProfileError)
async def profile_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.exception_handler(profiles.ProfileNotFound)
async def profile_not_found(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=404)


def own_workspace(workspace: Workspace = None) -> str:
    """Laden und Speichern eines Profils betrifft immer genau einen Browser, nie die gemeinsamen Startwerte."""
    if not workspace:
        raise HTTPException(400, "Der Header X-Workspace fehlt.")
    return workspace


OwnWorkspace = Annotated[str, Depends(own_workspace)]


@app.get("/api/profiles")
def get_profiles(lang: Language, workspace: Workspace = None):
    """Alle Profile, ein Eintrag je Version, und die zuletzt geladene Version dieses Browsers."""
    return {"profiles": translations.versions(lang), "active_id": storage.load_active_profile(workspace) if workspace else None}


@app.get("/api/profiles/{profile_id}/translations")
def get_profile_translations(profile_id: str):
    return translations.of_profile(profile_id)


@app.post("/api/profiles")
def create_profile(body: NewProfile, workspace: OwnWorkspace, lang: Language):
    """Aktuelle Einstellungen des Browsers als neues Profil (Version 1) speichern."""
    saved = profiles.create(**body.model_dump(), variables=storage.load_variables(workspace),
                            system_prompt=storage.load_system_prompt(workspace))
    storage.save_active_profile(saved["id"], workspace)
    return translations.saved(saved, workspace, lang)


@app.post("/api/profiles/new")
def start_new_profile(workspace: OwnWorkspace):
    """Neu beginnen: Einstellungen dieses Browsers auf leere Variablen und den Standard-Prompt setzen."""
    storage.save_variables([], workspace)
    storage.save_system_prompt("", workspace)
    storage.save_active_profile("", workspace)
    return {"variables": [], "system_prompt": _prompt_response(workspace)}


@app.post("/api/profiles/{profile_id}/versions")
def add_profile_version(profile_id: str, body: NewVersion, workspace: OwnWorkspace, lang: Language):
    """Aktuelle Einstellungen des Browsers als nächste Version speichern."""
    saved = profiles.add_version(profile_id, **body.model_dump(), variables=storage.load_variables(workspace),
                                 system_prompt=storage.load_system_prompt(workspace))
    storage.save_active_profile(saved["id"], workspace)
    return translations.saved(saved, workspace, lang)


@app.post("/api/profiles/{profile_id}/versions/{version}/load")
def load_profile(profile_id: str, version: int, workspace: OwnWorkspace, lang: Language):
    """Profilversion in die Einstellungen dieses Browsers übernehmen."""
    p = profiles.get_version(profile_id, version)
    storage.save_variables(p["variables"], workspace)
    translations.loaded(p, workspace)
    storage.save_system_prompt(p["system_prompt"], workspace)
    storage.save_active_profile(p["id"], workspace)
    return {"variables": translations.variables(workspace, lang), "system_prompt": _prompt_response(workspace)}


@app.put("/api/profiles/{profile_id}/archived")
def archive_profile(profile_id: str, body: Archived):
    profiles.set_archived(profile_id, body.archived)
    return body


# ---------- Verarbeitung ----------
@app.post("/api/unzip")
async def unzip(file: UploadFile = File(...)):
    """ZIP-Archiv öffnen und alle enthaltenen PDFs zurückgeben."""
    try:
        pdfs, skipped = pdfs_from_zip(await read_upload(file), MAX_BYTES)
    except ValueError as exc:
        raise HTTPException(400, str(exc).replace("Datei ", f"{file.filename} ", 1))
    return {"files": [{"filename": name, "pdf_base64": base64.b64encode(data).decode()} for name, data in pdfs],
            "skipped": skipped}


@app.post("/api/process")
async def process(file: UploadFile = File(...), method: Method = Form("auto"),
                  workspace: Workspace = None):
    """Ein PDF verarbeiten (mit Langfuse-Trace, falls aktiviert)."""
    variables = storage.load_variables(workspace)
    if not variables:
        raise HTTPException(400, "Bitte zuerst mindestens eine Variable definieren.")
    data = await read_upload(file)
    with tracing.observe("process-pdf", input={"filename": file.filename, "method": method}) as span:
        result = await process_pdf(file.filename, data, method, variables, storage.load_system_prompt(workspace))
        output = result["rows"] if result.get("rows") is not None else result["values"]
        span.update(
            output=tracing.content(output) if output is not None else None,
            level="ERROR" if result["error"] else "DEFAULT",
            status_message=result["error"],
            metadata={"page_count": result["page_count"]},
        )
    return result


@app.post("/api/export")
def export(req: ExportRequest):
    content = build_workbook([v.model_dump() for v in req.variables], req.results)
    filename = f"extraktion_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------- Oberfläche ----------
@app.middleware("http")
async def no_stale_static(request, call_next):
    """Browser soll Oberflächen-Dateien immer neu prüfen, damit nach einem Update kein alter Stand gemischt wird."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
