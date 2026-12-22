"""quackflow-F14 · Haupt-API: Web-Oberfläche, Einstellungen, Verarbeitung und Excel-Export.

Aufbau:
  storage.py           Variablen und System-Prompt speichern, KI-Verbindung aus der .env
  pipeline.py          ein PDF verarbeiten (Extractor -> KI oder Regex -> Markierung)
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

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

import config
import extractor_client
import llm
import storage
import tracing
from archive import pdfs_from_zip
from excel import build_workbook
from models import ExportRequest, Method, SystemPrompt, Variable
from pipeline import process_pdf

HERE = Path(__file__).parent
# Versionsnummer steht in app/VERSION (bei jeder Änderung hochzählen), Release Notes in app/RELEASE_NOTES.md
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
BUILD = os.getenv("APP_BUILD", "").strip()  # im Cluster der Image-Tag (sha-…), nur in /api/health
MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    tracing.flush()  # offene Langfuse-Traces beim Beenden senden


app = FastAPI(title="quackflow-F14", version=VERSION, lifespan=lifespan)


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
def release_notes():
    """Inhalt von app/RELEASE_NOTES.md für das Info-Fenster in der Kopfzeile."""
    path = HERE / "RELEASE_NOTES.md"
    return {"version": VERSION, "markdown": path.read_text(encoding="utf-8") if path.exists() else ""}


@app.get("/api/variables")
def get_variables():
    return storage.load_variables()


@app.put("/api/variables")
def put_variables(variables: list[Variable]):
    names = [v.name for v in variables]
    if len(names) != len(set(names)):
        raise HTTPException(400, "Variablennamen müssen eindeutig sein.")
    return storage.save_variables([v.model_dump() for v in variables])


def _prompt_response() -> dict:
    return {"prompt": storage.load_system_prompt(), "default": llm.DEFAULT_SYSTEM_PROMPT}


@app.get("/api/system-prompt")
def get_system_prompt():
    return _prompt_response()


@app.put("/api/system-prompt")
def put_system_prompt(body: SystemPrompt):
    """Leerer Text setzt auf den Standard zurück."""
    storage.save_system_prompt(body.prompt)
    return _prompt_response()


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
async def process(file: UploadFile = File(...), method: Method = Form("auto")):
    """Ein PDF verarbeiten (mit Langfuse-Trace, falls aktiviert)."""
    variables = storage.load_variables()
    if not variables:
        raise HTTPException(400, "Bitte zuerst mindestens eine Variable definieren.")
    data = await read_upload(file)
    with tracing.observe("process-pdf", input={"filename": file.filename, "method": method}) as span:
        result = await process_pdf(file.filename, data, method, variables)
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
