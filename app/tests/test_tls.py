"""KI-Server mit internem Zertifikat: echter HTTPS-Server mit eigener Zertifizierungsstelle."""
import asyncio
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import trustme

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
def ca():
    return trustme.CA()


@pytest.fixture(scope="module")
def url(ca):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ca.issue_cert("localhost").configure_cert(context)
    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"https://localhost:{server.server_port}/v1"
    server.shutdown()
    server.server_close()


def check(url, **kwargs):
    return asyncio.run(llm.check(LLMSettings(url, "gemma4", **kwargs)))["llm"]


def test_unknown_ca_is_rejected_with_hint(url, monkeypatch):
    assert "Zertifikat nicht akzeptiert" in check(url)
    monkeypatch.setattr(storage, "load_llm_settings", lambda: LLMSettings(url, "gemma4"))
    found = asyncio.run(_find_values("Nr. 4711", "auto", VARS))
    assert found.method == "regex"
    assert "LLM_CA_FILE" in found.notes[0] and "CERTIFICATE_VERIFY_FAILED" in found.notes[0]


@pytest.mark.parametrize("form", ["pem", "der"])
def test_own_ca_is_accepted(url, ca, tmp_path, form):
    pem = ca.cert_pem.bytes()
    path = tmp_path / "ca.crt"
    path.write_bytes(pem if form == "pem" else ssl.PEM_cert_to_DER_cert(pem.decode()))
    assert check(url, ca_file=str(path)) == "ok"
    values, _, _ = asyncio.run(llm.extract_variables("t", VARS, None, LLMSettings(url, "gemma4", ca_file=str(path))))
    assert values == {"Rechnungsnummer": "4711"}


def test_other_ca_is_still_rejected(url, tmp_path):
    trustme.CA().cert_pem.write_to_path(tmp_path / "ca.crt")
    assert "Zertifikat nicht akzeptiert" in check(url, ca_file=str(tmp_path / "ca.crt"))


def test_verify_off_ignores_ca_file(url):
    assert check(url, verify_ssl=False, ca_file="/gibt/es/nicht") == "ok"


@pytest.mark.parametrize("content, reason", [(None, "nicht gefunden"), (b"kein Zertifikat", "nicht lesbar")])
def test_bad_ca_file_falls_back_to_regex(url, tmp_path, monkeypatch, content, reason):
    path = tmp_path / "ca.crt"
    if content:
        path.write_bytes(content)
    settings = LLMSettings(url, "gemma4", ca_file=str(path))
    assert reason in asyncio.run(llm.check(settings))["llm"]
    monkeypatch.setattr(storage, "load_llm_settings", lambda: settings)
    found = asyncio.run(_find_values("Nr. 4711", "auto", VARS))
    assert found.method == "regex" and found.values == {"Rechnungsnummer": "4711"}
    assert reason in found.notes[0]
