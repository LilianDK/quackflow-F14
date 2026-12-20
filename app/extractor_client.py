"""Aufrufe an den Extractor-Microservice (Text auslesen, Fundstellen markieren)."""
import json

import httpx

import config

TIMEOUT = 120


class ExtractorError(Exception):
    pass


def _pdf(filename: str, data: bytes) -> dict:
    return {"file": (filename, data, "application/pdf")}


async def check() -> str:
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            r = await client.get(f"{config.EXTRACTOR_URL}/health")
        except httpx.HTTPError as exc:
            return f"nicht erreichbar ({exc.__class__.__name__})"
    return "ok" if r.status_code == 200 else f"Fehler {r.status_code}"


async def extract_text(filename: str, data: bytes) -> dict:
    """Liefert {"text", "page_count", "char_count"}."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await client.post(f"{config.EXTRACTOR_URL}/extract", files=_pdf(filename, data))
    except httpx.HTTPError as exc:
        raise ExtractorError(f"Extractor nicht erreichbar: {exc}")
    if r.status_code != 200:
        try:
            detail = r.json().get("detail", r.text)
        except ValueError:
            detail = r.text
        raise ExtractorError(f"Extraktion fehlgeschlagen: {detail}")
    return r.json()


async def highlight(filename: str, data: bytes, items: list[dict]) -> tuple[bytes, list[str]]:
    """Markiert die Fundstellen orange. Liefert (markiertes PDF, Namen der gefundenen Variablen)."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await client.post(
                f"{config.EXTRACTOR_URL}/highlight",
                files=_pdf(filename, data),
                data={"items": json.dumps(items, ensure_ascii=False, default=str)},
            )
    except httpx.HTTPError as exc:
        raise ExtractorError(str(exc))
    if r.status_code != 200:
        raise ExtractorError(r.text[:300])
    return r.content, json.loads(r.headers.get("X-Found", "[]"))
