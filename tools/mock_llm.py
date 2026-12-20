"""Kleiner Fake-LLM-Server zum Testen ohne echtes Modell (gibt fixe Werte zurück)."""
import json
from fastapi import FastAPI, Request
app = FastAPI()

@app.get("/v1/models")
def models():
    return {"data": [{"id": "mock"}]}

@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    prompt = body["messages"][-1]["content"]
    keys = json.loads("[" + prompt.split("genau diese Schlüssel enthalten: ")[1].split(".\n")[0] + "]")
    known = {"Dokumenttyp": ("Rechnung", "Rechnung"), "Datum": ("15.03.2026", "15.03.2026"),
             "Absender": ("Muster GmbH", "Muster GmbH"), "Betrag": ("1.234,56 EUR", "1.234,56 EUR")}
    out = {k: {"wert": known[k][0], "fundstelle": known[k][1]} if k in known else {"wert": None, "fundstelle": None} for k in keys}
    return {"choices": [{"message": {"content": "```json\n" + json.dumps(out, ensure_ascii=False) + "\n```"}}],
            "usage": {"prompt_tokens": len(prompt) // 4, "completion_tokens": 40, "total_tokens": len(prompt) // 4 + 40}}
