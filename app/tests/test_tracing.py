"""Langfuse-Tracing: Jede Verarbeitung ist ein eigener Trace mit "process-pdf" als oberstem Eintrag."""
from contextlib import contextmanager

from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

import main


def test_process_pdf_is_trace_root(servers, monkeypatch):
    monkeypatch.setattr(trace, "get_tracer_provider", lambda provider=TracerProvider(): provider)
    parents = []

    @contextmanager
    def observe(name, **_):
        parents.append((name, trace.get_current_span().get_span_context().is_valid))
        yield main.tracing._NoOp()

    monkeypatch.setattr(main.tracing, "observe", observe)
    client = TestClient(main.app)
    client.put("/api/variables", json=[{"name": "Nr", "regex": r"Nr\. (\d+)"}])
    r = client.post("/api/process", files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")}, data={"method": "regex"})
    assert r.status_code == 200
    assert parents[0] == ("process-pdf", False)
