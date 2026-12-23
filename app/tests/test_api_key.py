import asyncio
import base64

import httpx
import pytest

import llm
import storage
from llm import api_key
from pipeline import process_pdf
from storage import LLMSettings

KEY = "sk-Geheim7Qx9Zt4Lm2"
VARS = [{"name": "Rechnungsnummer", "type": "alnum", "regex": r"Nr\. (\d+)"}]


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for name in ("LLM_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def server(servers, monkeypatch):
    """KI-Server, der nur KEY annimmt und den abgelehnten Schlüssel in der Meldung wiederholt."""
    original = servers.handle

    def handle(request):
        sent = request.headers.get("Authorization")
        if "ki.test" in request.url.host and sent != f"Bearer {KEY}":
            return httpx.Response(401, json={"error": {"message": f"API key verification rejected: {sent}"}})
        return original(request)
    monkeypatch.setattr(servers, "handle", handle)
    return servers


def messages(raw, monkeypatch):
    """(Statusbox, Status in der Tabelle) für einen Schlüssel."""
    settings = LLMSettings("http://ki.test/v1", "gemma4", raw)
    monkeypatch.setattr(storage, "load_llm_settings", lambda: settings)
    result = asyncio.run(process_pdf("a.pdf", b"%PDF-1.4", "ki", VARS))
    return asyncio.run(llm.check(settings))["llm"], result["error"]


@pytest.mark.parametrize("raw", [KEY, f" {KEY}\n", f'"{KEY}"', f"Bearer {KEY}", f"'Bearer {KEY}'\r\n"])
def test_surroundings_are_removed(server, monkeypatch, raw):
    server.llm_answers = [{"Rechnungsnummer": "1"}]
    assert messages(raw, monkeypatch) == ("ok", None)


@pytest.mark.parametrize("raw, hint", [
    ("", "kein LLM_API_KEY angekommen"),
    (" \n", "gesetzt, aber leer"),
    ("sk-Falsch123456789", "Form ist unauffällig"),
    (base64.b64encode(KEY.encode()).decode(), "Base64-kodiert"),
    (base64.b64encode(f"{KEY}\n".encode()).decode(), "Base64-kodiert"),
    ("${LLM_API_KEY}", "Platzhalter"),
    ("sk-Falsch 123456789", "enthält Leerzeichen"),
    ("sk-Fal\nsch123456789", "Steuerzeichen"),
    ("sk-Fälsch123456789", "Sonder-"),
    ("sk-\udcff\udc80Falsch12", "Sonder-"),
])
def test_rejected_key_is_explained_without_showing_it(server, monkeypatch, raw, hint):
    for text in messages(raw, monkeypatch):
        assert hint in text
        key = raw.strip()
        if key:
            assert f"{len(key)} Zeichen" in text
            assert key not in text
            assert key[:6] not in text or hint == "Platzhalter"
            assert key[-6:] not in text or hint == "Platzhalter"


def test_missing_key_names_similar_entry(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    text = api_key.describe("")
    assert "OPENAI_API_KEY" in text and KEY not in text


def test_missing_key_when_secret_was_loaded(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    assert "fehlt also nur der Eintrag LLM_API_KEY" in api_key.describe("")


def test_shortened_key_in_server_message_is_hidden():
    assert api_key.redact("Incorrect API key: sk-G****4Lm2 sent", KEY) == "Incorrect API key: [ausgeblendet] sent"
