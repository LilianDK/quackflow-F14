"""PDF-Extraktions-Microservice: nimmt ein PDF entgegen und liefert den Text zurück."""
import io

import pdfplumber
from fastapi import FastAPI, File, HTTPException, UploadFile

app = FastAPI(title="quackflow-F14 Extractor", version="1.0.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract")
async def extract(file: UploadFile = File(...)):
    data = await file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Die Datei ist kein gültiges PDF.")
    try:
        pages = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                pages.append(page.extract_text() or "")
    except Exception as exc:  # beschädigte oder verschlüsselte PDFs
        raise HTTPException(status_code=422, detail=f"PDF konnte nicht gelesen werden: {exc}")

    text = "\n\n".join(f"--- Seite {i + 1} ---\n{t}" for i, t in enumerate(pages))
    return {
        "filename": file.filename,
        "page_count": len(pages),
        "char_count": sum(len(t) for t in pages),
        "text": text,
    }


# ---------------------------------------------------------------------------
# Markierung: gefundene Werte im PDF orange hervorheben
# ---------------------------------------------------------------------------
import json
import re
from collections import defaultdict

from fastapi import Form
from fastapi.responses import Response
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, FloatObject, NameObject, TextStringObject

HIGHLIGHT_COLOR = "ff8c00"  # Orange


def _pattern(text: str):
    """Regex, die Zeilenumbrüche und mehrfache Leerzeichen im PDF-Text toleriert."""
    tokens = [re.escape(t) for t in str(text).split() if t]
    if not tokens:
        return None
    # ganze Wörter: "Rechnung" soll nicht in "Rechnungsnummer" markiert werden
    return re.compile(r"(?<!\w)" + r"\s+".join(tokens) + r"(?!\w)", re.IGNORECASE)


def _line_boxes(chars):
    """Treffer-Zeichen zeilenweise zu Rechtecken zusammenfassen (top-basiert)."""
    lines = defaultdict(list)
    for c in chars:
        lines[round(c["top"])].append(c)
    boxes = []
    for cs in lines.values():
        boxes.append((min(c["x0"] for c in cs), min(c["top"] for c in cs),
                      max(c["x1"] for c in cs), max(c["bottom"] for c in cs)))
    return boxes


def find_matches(data: bytes, items: list[dict]):
    """Liefert je Seite die Rechtecke der Fundstellen. items: [{name, quote, value}]"""
    found = defaultdict(list)  # page_index -> [(name, box)]
    hit_names = set()
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for item in items:
            candidates = [item.get("quote"), item.get("value")]
            candidates += [_swap_decimal(c) for c in candidates]
            for cand in dict.fromkeys(c for c in candidates if c is not None):
                if cand is None or not str(cand).strip():
                    continue
                pat = _pattern(cand)
                if pat is None:
                    continue
                hit = False
                for pi, page in enumerate(pdf.pages):
                    for m in page.search(pat, return_chars=True):
                        for box in _line_boxes(m["chars"]):
                            found[pi].append((item["name"], box, page.height, page.bbox))
                        hit = True
                if hit:
                    hit_names.add(item["name"])
                    break
            else:
                # Ganzer Text nicht am Stück gefunden (z. B. Tabellenzelle über mehrere Zeilen): Wörter einzeln
                if _mark_words(pdf, item, found):
                    hit_names.add(item["name"])
    return found, hit_names


def _swap_decimal(value):
    """Zahlen in beiden Schreibweisen suchen: 687.00 und 687,00."""
    text = str(value) if value is not None else ""
    if re.fullmatch(r"[\d.,\s]+", text) and re.search(r"[.,]", text):
        return text.translate(str.maketrans(".,", ",."))
    return None


def _mark_words(pdf, item: dict, found) -> bool:
    words = [w for w in str(item.get("quote") or item.get("value") or "").split() if len(w) >= 3]
    if len(words) < 2:
        return False
    hits = []
    for pi, page in enumerate(pdf.pages):
        per_word = [page.search(_pattern(w), return_chars=True) for w in words]
        if not all(per_word):
            continue
        # Anker: ein Wort, das auf der Seite nur einmal vorkommt; die übrigen Wörter jeweils am nächsten dazu
        anchors = [ms[0] for ms in per_word if len(ms) == 1]
        if not anchors:
            continue
        anchor = anchors[0]
        near = [min(ms, key=lambda m: abs(m["top"] - anchor["top"]) + abs(m["x0"] - anchor["x0"]) / 10)
                for ms in per_word]
        if all(abs(m["top"] - anchor["top"]) < 60 for m in near):  # eng beieinander, z. B. eine Tabellenzelle
            hits = [(pi, m) for m in near]
            break
    for pi, m in hits:
        page = pdf.pages[pi]
        for box in _line_boxes(m["chars"]):
            found[pi].append((item["name"], box, page.height, page.bbox))
    return bool(hits)


@app.post("/highlight")
async def highlight(file: UploadFile = File(...), items: str = Form(...)):
    """PDF + JSON-Liste [{name, quote, value}] -> PDF mit orangen Markierungen.
    Header X-Found nennt die gefundenen Variablen (JSON-Liste)."""
    data = await file.read()
    try:
        parsed = json.loads(items)
        found, hit_names = find_matches(data, parsed)
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
        for pi, hits in found.items():
            for name, (x0, top, x1, bottom), height, bbox in hits:
                # pdfplumber misst von oben, PDF von unten; bbox berücksichtigt verschobene Seitenboxen
                ox, oy = bbox[0], bbox[1]
                left, right = ox + x0 - 1, ox + x1 + 1
                y_top, y_bottom = oy + height - top + 1, oy + height - bottom - 1
                quad = ArrayObject([FloatObject(v) for v in (left, y_top, right, y_top, left, y_bottom, right, y_bottom)])
                annot = Highlight(rect=(left, y_bottom, right, y_top), quad_points=quad,
                                  highlight_color=HIGHLIGHT_COLOR, printing=True)
                annot[NameObject("/T")] = TextStringObject("quackflow-F14")
                annot[NameObject("/Contents")] = TextStringObject(name)
                writer.add_annotation(page_number=pi, annotation=annot)
        out = io.BytesIO()
        writer.write(out)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Markierung fehlgeschlagen: {exc}")
    return Response(out.getvalue(), media_type="application/pdf",
                    headers={"X-Found": json.dumps(sorted(hit_names), ensure_ascii=True)})
