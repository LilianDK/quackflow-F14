"""PDF-Extraktions-Microservice: Text aus PDFs auslesen und Fundstellen orange markieren.

  main.py       HTTP-Schnittstelle (/extract, /highlight, /health)
  highlight.py  Fundstellen suchen und als Markierung ins PDF schreiben
"""
import io
import json

import pdfplumber
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from highlight import highlight_pdf

app = FastAPI(title="quackflow-F14 Extractor", version="1.0.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract")
async def extract(file: UploadFile = File(...)):
    """PDF -> {"text", "page_count", "char_count"}; der Text trägt je Seite eine Kopfzeile "--- Seite n ---"."""
    data = await file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Die Datei ist kein gültiges PDF.")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
    except Exception as exc:  # beschädigte oder verschlüsselte PDFs
        raise HTTPException(status_code=422, detail=f"PDF konnte nicht gelesen werden: {exc}")

    return {
        "filename": file.filename,
        "page_count": len(pages),
        "char_count": sum(len(t) for t in pages),
        "text": "\n\n".join(f"--- Seite {i + 1} ---\n{t}" for i, t in enumerate(pages)),
    }


@app.post("/highlight")
async def highlight(file: UploadFile = File(...), items: str = Form(...)):
    """PDF + JSON-Liste [{name, quote, value}] -> PDF mit orangen Markierungen.
    Header X-Found nennt die gefundenen Variablen (JSON-Liste)."""
    data = await file.read()
    try:
        pdf, hit_names = highlight_pdf(data, json.loads(items))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Markierung fehlgeschlagen: {exc}")
    return Response(pdf, media_type="application/pdf", headers={"X-Found": json.dumps(hit_names, ensure_ascii=True)})
