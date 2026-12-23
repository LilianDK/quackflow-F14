"""KI-Server mit internem Zertifikat: echter HTTPS-Server mit eigener Zertifizierungsstelle."""
import asyncio
import json
import runpy
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import trustme

import config
import llm
import storage
from conftest import cell
from pipeline import _find_values
from storage import LLMSettings

VARS = [{"name": "Rechnungsnummer", "type": "alnum", "regex": r"Nr\. (\d+)"}]


class Handler(BaseHTTPRequestHandler):
    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"data": [{"id": "gemma4"}]})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self._send({"choices": [{"message": {"content": json.dumps({"Rechnungsnummer": cell("4711")})}}]})

    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def url():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    trustme.CA().issue_cert("localhost").configure_cert(context)
    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"https://localhost:{server.server_port}/v1"
    server.shutdown()
    server.server_close()


def check(url):
    return asyncio.run(llm.check(LLMSettings(url, "gemma4")))["llm"]


def test_unknown_certificate_is_rejected_with_hint(url, monkeypatch):
    assert "LLM_VERIFY_TLS=false" in check(url)
    monkeypatch.setattr(storage, "load_llm_settings", lambda: LLMSettings(url, "gemma4"))
    found = asyncio.run(_find_values("Nr. 4711", "auto", VARS))
    assert found.method == "regex"
    assert "Zertifikat" in found.notes[0] and "llm.verifyTls" in found.notes[0]


def test_verify_off_accepts_certificate(url):
    settings = LLMSettings(url, "gemma4", verify_tls=False)
    assert asyncio.run(llm.check(settings))["llm"] == "ok"
    values, _, _ = asyncio.run(llm.extract_variables("t", VARS, None, settings))
    assert values == {"Rechnungsnummer": "4711"}


@pytest.mark.parametrize("env, expected", [
    ({}, True), ({"LLM_VERIFY_TLS": "false"}, False), ({"LLM_VERIFY_SSL": "false"}, False),
    ({"LLM_VERIFY_TLS": "true", "LLM_VERIFY_SSL": "False"}, False),
    ({"LLM_VERIFY_TLS": "true", "LLM_VERIFY_SSL": "true"}, True),
])
def test_setting_from_environment(monkeypatch, env, expected):
    for name in ("LLM_VERIFY_TLS", "LLM_VERIFY_SSL"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert runpy.run_path(config.__file__)["LLM_VERIFY_TLS"] is expected
