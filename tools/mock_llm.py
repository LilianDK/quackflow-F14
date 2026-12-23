"""Kleiner Fake-LLM-Server zum Testen ohne echtes Modell.

Start: uvicorn tools.mock_llm:app --port 11434, dann LLM_BASE_URL=http://localhost:11434/v1 und LLM_MODEL=mock.
Liest die verlangten Schlüssel aus dem JSON-Schema der Anfrage und füllt bekannte Variablen mit festen Werten.
"""
import json

from fastapi import FastAPI, Request

app = FastAPI()

KNOWN = {"Dokumenttyp": "Rechnung", "Datum": "15.03.2026", "Absender": "Muster GmbH", "Betrag": "1.234,56 EUR"}


@app.get("/v1/models")
def models():
    return {"data": [{"id": "mock"}]}


def _cells(keys) -> dict:
    return {k: {"wert": KNOWN.get(k), "fundstelle": KNOWN.get(k)} for k in keys}


@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    schema = body.get("response_format", {}).get("json_schema", {}).get("schema", {})
    props = schema.get("properties", {})
    out = _cells(k for k, p in props.items() if p.get("type") != "array")
    out.update({k: list(_cells([k]).values()) for k, p in props.items() if p.get("type") == "array" and k != "positionen"})
    if "positionen" in props:
        out["positionen"] = [_cells(props["positionen"]["items"]["properties"])]
    prompt = body["messages"][-1]["content"]
    return {"choices": [{"message": {"content": "```json\n" + json.dumps(out, ensure_ascii=False) + "\n```"}}],
            "usage": {"prompt_tokens": len(prompt) // 4, "completion_tokens": 40, "total_tokens": len(prompt) // 4 + 40}}
