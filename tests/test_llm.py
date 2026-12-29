import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from custody_report_service import llm


@pytest.fixture(autouse=True)
def fresh_client():
    llm.get_client.cache_clear()
    yield
    llm.get_client.cache_clear()


@pytest.fixture
def fake_gemini(monkeypatch):
    """A local server that answers 503 and counts the requests it gets."""
    state = SimpleNamespace(requests=0, delay=0)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            state.requests += 1
            time.sleep(state.delay)
            self.send_response(503)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv(
        "GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}"
    )
    settings = SimpleNamespace(gemini_api_key=SecretStr("not-a-real-key"))
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    yield state
    server.shutdown()


def test_a_failing_call_is_sent_only_once(fake_gemini):
    with pytest.raises(Exception, match="503"):
        llm.get_client().interactions.create(model="any", input="hello")

    assert fake_gemini.requests == 1


def test_a_slow_call_is_cut_off(fake_gemini, monkeypatch):
    fake_gemini.delay = 2
    monkeypatch.setattr(llm, "TIMEOUT_SECONDS", 0.2)

    client = llm.get_client()

    started = time.perf_counter()
    with pytest.raises(Exception, match="(?i)time"):
        client.interactions.create(model="any", input="hello")

    assert 0.15 < time.perf_counter() - started < 1


def test_missing_key_raises(monkeypatch):
    settings = SimpleNamespace(gemini_api_key=None)
    monkeypatch.setattr(llm, "get_settings", lambda: settings)

    with pytest.raises(RuntimeError, match="DOC_GEMINI_API_KEY"):
        llm.get_client()
