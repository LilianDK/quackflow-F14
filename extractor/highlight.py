"""Fundstellen im PDF finden und orange markieren."""
import io
import re
from collections import defaultdict

import pdfplumber
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, FloatObject, NameObject, TextStringObject

HIGHLIGHT_COLOR = "ff8c00"  # Orange


def highlight_pdf(data: bytes, items: list[dict]) -> tuple[bytes, list[str]]:
    """items: [{name, quote, value}] -> (PDF mit Markierungen, Namen der gefundenen Einträge)."""
    found, hit_names = find_matches(data, items)
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    for pi, hits in found.items():
        for name, box, height, bbox in hits:
            writer.add_annotation(page_number=pi, annotation=_annotation(name, box, height, bbox))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue(), sorted(hit_names)


def _annotation(name: str, box, height: float, bbox) -> Highlight:
    """pdfplumber misst von oben, PDF von unten; bbox berücksichtigt verschobene Seitenboxen."""
    x0, top, x1, bottom = box
    ox, oy = bbox[0], bbox[1]
    left, right = ox + x0 - 1, ox + x1 + 1
    y_top, y_bottom = oy + height - top + 1, oy + height - bottom - 1
    quad = ArrayObject([FloatObject(v) for v in (left, y_top, right, y_top, left, y_bottom, right, y_bottom)])
    annot = Highlight(rect=(left, y_bottom, right, y_top), quad_points=quad,
                      highlight_color=HIGHLIGHT_COLOR, printing=True)
    annot[NameObject("/T")] = TextStringObject("quackflow-F14")
    annot[NameObject("/Contents")] = TextStringObject(name)
    return annot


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
            for cand in dict.fromkeys(c for c in candidates if c is not None and str(c).strip()):
                pat = _pattern(cand)
                if pat is None:
                    continue
                hit = False
                for pi, page in enumerate(pdf.pages):
                    for m in page.search(pat, return_chars=True):
                        _add(found, pi, page, item["name"], m)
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
    """Treffer Wort für Wort: alle Wörter (ab 3 Zeichen) nah beieinander auf einer Seite."""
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
        _add(found, pi, pdf.pages[pi], item["name"], m)
    return bool(hits)


def _add(found, pi: int, page, name: str, match) -> None:
    for box in _line_boxes(match["chars"]):
        found[pi].append((name, box, page.height, page.bbox))
