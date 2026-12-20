"""Haupt-API: Web-Oberfläche, Variablenverwaltung, Orchestrierung (Extractor -> LLM) und Excel-Export."""
import base64
import io
import zipfile
import re
import json
from datetime import datetime
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

import config
import tracing
from excel import build_workbook
from llm import DEFAULT_SYSTEM_PROMPT, extract_variables
from regex_extract import compile_pattern, extract_with_regex

app = FastAPI(title="quackflow-F14", version="1.0.0")


@app.on_event("shutdown")
def _flush_traces():
    tracing.flush()
VARIABLES_FILE = Path(config.DATA_DIR) / "variables.json"
SYSTEM_PROMPT_FILE = Path(config.DATA_DIR) / "system_prompt.txt"

DEFAULT_VARIABLES = [
    {"name": "Dokumenttyp", "description": "Art des Dokuments, z. B. Rechnung, Vertrag, Angebot", "type": "text"},
    {"name": "Datum", "description": "Ausstellungsdatum des Dokuments", "type": "date"},
    {"name": "Absender", "description": "Name der Firma oder Person, die das Dokument erstellt hat", "type": "text"},
]


class Variable(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    type: Literal["text", "number", "date", "boolean", "alnum"] = "text"
    regex: str = ""

    @field_validator("regex")
    @classmethod
    def check_regex(cls, v: str) -> str:
        v = (v or "").strip()
        if v:
            try:
                compile_pattern(v)
            except re.error as exc:
                raise ValueError(f"Ungültiger regulärer Ausdruck: {exc}")
        return v

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()


class SystemPrompt(BaseModel):
    prompt: str = Field(max_length=20000)


def load_system_prompt() -> str:
    if SYSTEM_PROMPT_FILE.exists():
        text = SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()
        if text:
            return text
    return DEFAULT_SYSTEM_PROMPT


class ExportRequest(BaseModel):
    variables: list[Variable]
    results: list[dict]


def load_variables() -> list[dict]:
    if VARIABLES_FILE.exists():
        return json.loads(VARIABLES_FILE.read_text(encoding="utf-8"))
    return DEFAULT_VARIABLES


@app.get("/api/health")
async def health():
    status = {"app": "ok", "version": app.version, "llm_base_url": config.LLM_BASE_URL, "llm_model": config.LLM_MODEL,
              "tracing": tracing.enabled()}
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            r = await client.get(f"{config.EXTRACTOR_URL}/health")
            status["extractor"] = "ok" if r.status_code == 200 else f"Fehler {r.status_code}"
        except httpx.HTTPError as exc:
            status["extractor"] = f"nicht erreichbar ({exc.__class__.__name__})"
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {}
    async with httpx.AsyncClient(timeout=5, verify=config.LLM_VERIFY_SSL) as client:
        try:
            r = await client.get(f"{config.LLM_BASE_URL}/models", headers=headers)
            if r.status_code != 200:
                status["llm"] = f"Fehler {r.status_code}"
            else:
                models = [m.get("id") for m in r.json().get("data", []) if m.get("id")]
                status["llm_models"] = models
                # Ollama: "gemma4" entspricht "gemma4:latest"
                wanted = {config.LLM_MODEL, f"{config.LLM_MODEL}:latest"}
                if not models or wanted & set(models):
                    status["llm"] = "ok"
                else:
                    status["llm"] = "model_missing"
        except httpx.HTTPError as exc:
            status["llm"] = f"nicht erreichbar ({exc.__class__.__name__})"
    return status


@app.get("/api/variables")
def get_variables():
    return load_variables()


@app.put("/api/variables")
def put_variables(variables: list[Variable]):
    names = [v.name for v in variables]
    if len(names) != len(set(names)):
        raise HTTPException(400, "Variablennamen müssen eindeutig sein.")
    data = [v.model_dump() for v in variables]
    VARIABLES_FILE.parent.mkdir(parents=True, exist_ok=True)
    VARIABLES_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


@app.get("/api/system-prompt")
def get_system_prompt():
    return {"prompt": load_system_prompt(), "default": DEFAULT_SYSTEM_PROMPT}


@app.put("/api/system-prompt")
def put_system_prompt(body: SystemPrompt):
    """Leerer Text setzt auf den Standard zurück."""
    SYSTEM_PROMPT_FILE.parent.mkdir(parents=True, exist_ok=True)
    SYSTEM_PROMPT_FILE.write_text(body.prompt.strip(), encoding="utf-8")
    return {"prompt": load_system_prompt(), "default": DEFAULT_SYSTEM_PROMPT}


MAX_ZIP_PDFS = 500


@app.post("/api/unzip")
async def unzip(file: UploadFile = File(...)):
    """ZIP-Archiv öffnen und alle enthaltenen PDFs zurückgeben (auch aus Unterordnern und verschachtelten ZIPs)."""
    data = await file.read()
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    if len(data) > limit:
        raise HTTPException(413, f"Datei größer als {config.MAX_UPLOAD_MB} MB.")
    pdfs, skipped = [], []

    def walk(blob: bytes, prefix: str, depth: int):
        try:
            zf = zipfile.ZipFile(io.BytesIO(blob))
        except zipfile.BadZipFile:
            raise HTTPException(400, f"{prefix or file.filename} ist kein gültiges ZIP-Archiv.")
        for info in zf.infolist():
            name = info.filename
            if info.is_dir() or name.startswith("__MACOSX/") or Path(name).name.startswith("._"):
                continue
            lower = name.lower()
            if not (lower.endswith(".pdf") or (lower.endswith(".zip") and depth < 2)):
                continue
            if info.file_size > limit:  # Schutz vor übergroßen bzw. präparierten Archiven
                skipped.append(f"{prefix}{name} (größer als {config.MAX_UPLOAD_MB} MB)")
                continue
            if len(pdfs) >= MAX_ZIP_PDFS:
                skipped.append(f"{prefix}{name} (mehr als {MAX_ZIP_PDFS} PDFs)")
                continue
            try:
                content = zf.read(info)
            except RuntimeError:  # verschlüsselt
                skipped.append(f"{prefix}{name} (passwortgeschützt)")
                continue
            if lower.endswith(".zip"):
                walk(content, f"{prefix}{name}/", depth + 1)
            elif content[:5] == b"%PDF-":
                pdfs.append({"filename": f"{prefix}{name}", "pdf_base64": base64.b64encode(content).decode()})
            else:
                skipped.append(f"{prefix}{name} (kein PDF)")

    walk(data, "", 0)
    return {"files": pdfs, "skipped": skipped}


@app.post("/api/process")
async def process(file: UploadFile = File(...), method: Literal["auto", "ki", "regex"] = Form("auto")):
    """Ein PDF verarbeiten (mit Langfuse-Trace, falls aktiviert).
    method: "ki" = nur KI, "regex" = nur reguläre Ausdrücke, "auto" = KI, bei Ausfall Regex."""
    with tracing.observe("process-pdf", input={"filename": file.filename, "method": method}) as span:
        result = await _process(file, method)
        span.update(
            output=tracing.content(result["values"]) if result["values"] is not None else None,
            level="ERROR" if result["error"] else "DEFAULT",
            status_message=result["error"],
            metadata={"page_count": result["page_count"]},
        )
    return result


async def _process(file: UploadFile, method: str = "auto"):
    """Ein PDF verarbeiten: an den Extractor senden, Text ans LLM geben, Variablen zurückgeben."""
    variables = load_variables()
    if not variables:
        raise HTTPException(400, "Bitte zuerst mindestens eine Variable definieren.")
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Datei größer als {config.MAX_UPLOAD_MB} MB.")

    result = {"filename": file.filename, "values": None, "error": None, "page_count": None,
              "method": None, "note": None}

    # 1) PDF-Extraktion über den Microservice
    try:
        with tracing.observe("pdf-extract", input={"filename": file.filename, "bytes": len(data)}) as span:
            async with httpx.AsyncClient(timeout=120) as client:
                r = await client.post(
                    f"{config.EXTRACTOR_URL}/extract",
                    files={"file": (file.filename, data, "application/pdf")},
                )
            if r.status_code == 200:
                span.update(output={"page_count": r.json()["page_count"], "char_count": r.json()["char_count"]})
            else:
                span.update(level="ERROR", status_message=r.text[:300])
        if r.status_code != 200:
            result["error"] = f"Extraktion fehlgeschlagen: {r.json().get('detail', r.text)}"
            return result
        extracted = r.json()
    except httpx.HTTPError as exc:
        result["error"] = f"Extractor nicht erreichbar: {exc}"
        return result

    result["page_count"] = extracted["page_count"]
    if extracted["char_count"] == 0:
        result["error"] = "Kein Text im PDF gefunden (evtl. eingescanntes Dokument ohne Textebene)."
        return result

    # 2) Variablen extrahieren: KI, Regex oder automatisch (KI, bei Ausfall Regex)
    ki_error = None
    if method in ("ki", "auto"):
        try:
            result["values"], quotes = await extract_variables(extracted["text"], variables, load_system_prompt())
            result["method"] = "ki"
        except httpx.HTTPStatusError as exc:
            try:  # OpenAI-/Ollama-Fehlerformat lesbar machen
                detail = exc.response.json().get("error", {})
                detail = detail.get("message") if isinstance(detail, dict) else detail
            except ValueError:
                detail = None
            ki_error = f"KI-Fehler {exc.response.status_code}: {detail or exc.response.text[:300]}"
        except httpx.HTTPError as exc:
            ki_error = f"KI nicht erreichbar: {exc}"
        except (ValueError, KeyError) as exc:
            ki_error = f"KI-Antwort war kein gültiges JSON: {exc}"
        if ki_error and method == "ki":
            result["error"] = ki_error
            return result
    if method == "regex" or ki_error:
        with tracing.observe("regex-extract", input={"variables": [v["name"] for v in variables]}) as span:
            result["values"], quotes = extract_with_regex(extracted["text"], variables)
            span.update(output=tracing.content(result["values"]))
        result["method"] = "regex"
        if ki_error:
            result["note"] = f"{ki_error}. Ersatzweise per Regex ausgelesen."

    # 3) Fundstellen im PDF orange markieren
    items = [{"name": v["name"], "quote": quotes.get(v["name"]), "value": result["values"].get(v["name"])}
             for v in variables if result["values"].get(v["name"]) is not None]
    result["found"] = []
    if items:
        try:
            with tracing.observe("pdf-highlight", input={"variables": [i["name"] for i in items]}) as span:
                async with httpx.AsyncClient(timeout=120) as client:
                    r = await client.post(
                        f"{config.EXTRACTOR_URL}/highlight",
                        files={"file": (file.filename, data, "application/pdf")},
                        data={"items": json.dumps(items, ensure_ascii=False, default=str)},
                    )
                if r.status_code == 200:
                    result["found"] = json.loads(r.headers.get("X-Found", "[]"))
                    result["pdf_base64"] = base64.b64encode(r.content).decode()
                    span.update(output={"found": result["found"]})
                else:
                    span.update(level="WARNING", status_message=r.text[:300])
        except httpx.HTTPError:
            pass  # Markierung ist optional, Ergebnis bleibt gültig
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


@app.middleware("http")
async def no_stale_static(request, call_next):
    """Browser soll Oberflächen-Dateien immer neu prüfen, damit nach einem Update kein alter Stand gemischt wird."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
