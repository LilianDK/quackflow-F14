"""Gemeinsame Hilfen für die Tests der App. Start: im Ordner app/ "python -m pytest"."""
import json
import sys
from pathlib import Path

import httpx
import pytest

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Jeder Test bekommt einen eigenen, leeren Datenordner."""
    import profiles
    import storage
    monkeypatch.setattr(storage, "VARIABLES_FILE", tmp_path / "variables.json")
    monkeypatch.setattr(storage, "SYSTEM_PROMPT_FILE", tmp_path / "system_prompt.txt")
    monkeypatch.setattr(storage, "WORKSPACES_DIR", tmp_path / "workspaces")
    monkeypatch.setattr(profiles, "PROFILES_FILE", tmp_path / "profiles.json")
    import translations
    monkeypatch.setattr(translations.worker, "start", lambda: None)   # Tests rufen run_once() selbst auf
    return tmp_path


class FakeServers:
    """Ersetzt Extractor und KI-Server: jede HTTP-Anfrage der App landet hier."""

    def __init__(self):
        self.llm_answers: list = []      # nacheinander gelieferte KI-Antworten (dict oder str)
        self.llm_requests: list = []     # empfangene Anfragen an /chat/completions
        self.reject_json_schema = False  # simuliert Server ohne JSON-Schema-Unterstützung
        self.text = "Rechnung Nr. 4711 vom 15.03.2026"
        self.page_count = 1
        self.found = ["Rechnungsnummer"]
        self.highlight_items: list = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/chat/completions"):
            body = json.loads(request.content)
            self.llm_requests.append(body)
            if self.reject_json_schema and body.get("response_format", {}).get("type") == "json_schema":
                return httpx.Response(400, json={"error": {"message": "json_schema nicht unterstützt"}})
            answer = self.llm_answers.pop(0) if self.llm_answers else {}
            content = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                             "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}})
        if path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gemma4:latest"}]})
        if path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if path == "/extract":
            return httpx.Response(200, json={"text": self.text, "page_count": self.page_count,
                                             "char_count": len(self.text)})
        if path == "/highlight":
            self.highlight_items = json.loads(_form_field(request, "items"))
            return httpx.Response(200, content=b"%PDF-marked", headers={"X-Found": json.dumps(self.found)})
        return httpx.Response(404)


def _form_field(request: httpx.Request, name: str) -> str:
    body = request.content.decode("latin-1")
    part = body.split(f'name="{name}"', 1)[1]
    return part.split("\r\n\r\n", 1)[1].split("\r\n--", 1)[0].encode("latin-1").decode("utf-8")


@pytest.fixture
def servers(monkeypatch):
    fake = FakeServers()
    original = httpx.AsyncClient

    class Client(original):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(fake.handle)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    return fake


def cell(value, quote=None):
    """KI-Antwort für eine Variable im verlangten Format."""
    return {"wert": value, "fundstelle": quote if quote is not None else value}
