import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from custody_report_service import llm


@pytest.fixture(autouse=True)
def fresh_client():
    llm.get_client.cache_clear()
    yield
    llm.get_client.cache_clear()


def gemini_response(answer):
    """Wrap an answer the way the Gemini API does."""
    content = [{"type": "text", "text": json.dumps(answer)}]
    steps = [{"type": "model_output", "content": content}]
    usage = {"total_input_tokens": 1754, "total_output_tokens": 2657}
    body = {"id": "fake", "status": "completed", "steps": steps, "usage": usage}
    return json.dumps(body).encode()


@pytest.fixture
def fake_gemini(monkeypatch):
    """A local server that answers 503 and counts the requests it gets."""
    state = SimpleNamespace(requests=0, delay=0, answer=None, received=None)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            state.requests += 1
            length = int(self.headers["Content-Length"])
            state.received = json.loads(self.rfile.read(length))
            time.sleep(state.delay)
            body = b"" if state.answer is None else gemini_response(state.answer)
            self.send_response(503 if state.answer is None else 200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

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


def test_extract_turns_the_answer_into_a_report(fake_gemini):
    row = {
        "isin": "US0433218197",
        "quantity": "433",
        "price": None,
        "currency": "USD",
        "value": "7300.38",
    }
    section = {
        "custodian": "BNY",
        "valuation_date": "2026-11-30",
        "total": "7300.38",
        "rows": [row],
    }
    fake_gemini.answer = {"sections": [section]}

    report = llm.GeminiExtractor().extract("report text")

    assert fake_gemini.received["input"] == "report text"
    assert report.sections[0].custodian == "BNY"
    assert report.sections[0].rows[0].price is None


def test_extract_rejects_an_answer_with_the_wrong_shape(fake_gemini):
    fake_gemini.answer = {"holdings": []}

    with pytest.raises(ValidationError):
        llm.GeminiExtractor().extract("report text")


def test_usage_is_logged_even_when_the_answer_is_rejected(fake_gemini, caplog):
    caplog.set_level("INFO", logger=llm.__name__)
    fake_gemini.answer = {"holdings": []}

    with pytest.raises(ValidationError):
        llm.GeminiExtractor().extract("report text")

    assert "input_tokens=1754 output_tokens=2657" in caplog.text
    assert "report text" not in caplog.text


def test_a_failed_call_is_logged(fake_gemini, caplog):
    caplog.set_level("INFO", logger=llm.__name__)

    with pytest.raises(Exception, match="503"):
        llm.GeminiExtractor().extract("report text")

    assert "input_tokens=None" in caplog.text
