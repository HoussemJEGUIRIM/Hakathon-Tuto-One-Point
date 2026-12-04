"""LLM layer without any real model: JSON checks, OpenAI-compatible client against a local fake server,
pool with a circuit breaker, fallback chain."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from audit.llm import Backend, Fallback, LLMError, Pool, extract_json, get_backend, load_dotenv, validate
from audit.llm.openai_compat import OpenAICompat

SCHEMA = {"type": "object", "required": ["verdict"], "properties": {"verdict": {"type": "string", "enum": ["valid", "invalid"]}}}


def test_validate_and_extract():
    assert validate({"verdict": "valid"}, SCHEMA) == []
    assert validate({"verdict": "maybe"}, SCHEMA)
    assert validate({}, SCHEMA)
    assert extract_json('```json\n{"verdict": "valid"}\n```') == {"verdict": "valid"}
    assert extract_json('Sure: {"verdict": "valid"} hope it helps') == {"verdict": "valid"}
    assert extract_json("no json here") is None


class FakeAPI:
    """OpenAI-compatible server: mode "ok", "500" or "noschema" (refuses response_format json_schema)."""

    def __init__(self, mode="ok"):
        self.mode, self.calls, self.formats = mode, 0, []
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self._send(200, {"data": [{"id": "m"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                api.calls += 1
                rf = (body.get("response_format") or {}).get("type", "none")
                api.formats.append(rf)
                if api.mode == "500":
                    return self._send(500, {"error": {"message": "boom"}})
                if api.mode == "noschema" and rf == "json_schema":
                    return self._send(400, {"error": {"message": "response_format json_schema not supported"}})
                self._send(200, {"choices": [{"message": {"content": '{"verdict": "valid"}'}}],
                                 "usage": {"prompt_tokens": 10, "completion_tokens": 2}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


@pytest.fixture
def api_factory():
    made = []

    def make(mode="ok"):
        made.append(FakeAPI(mode))
        return made[-1]
    yield make
    for a in made:
        a.close()


def provider(tmp_path, api, name="p", **kw):
    cfg = {"base_url": api.url, "model": "m", "retries": 0, "http_retries": 1, **kw}
    return OpenAICompat(name, cfg, tmp_path / "run", tmp_path / f"cache-{name}")


def test_openai_compat_answers_and_counts_tokens(tmp_path, api_factory):
    api = api_factory()
    p = provider(tmp_path, api)
    assert p.check() is None
    assert p.complete_json("sys", "user", SCHEMA, task="t") == {"verdict": "valid"}
    assert p.stats()["tokens_in"] == 10 and p.stats()["remote_calls"] == 1
    assert p.complete_json("sys", "user", SCHEMA, task="t") == {"verdict": "valid"}
    assert api.calls == 1  # second answer from the cache


def test_structured_output_falls_back_to_json_object(tmp_path, api_factory):
    api = api_factory("noschema")
    p = provider(tmp_path, api)
    assert p.complete_json("sys", "user", SCHEMA, task="t") == {"verdict": "valid"}
    assert api.formats == ["json_schema", "json_object"]


def test_missing_key_is_reported(tmp_path, api_factory, monkeypatch):
    monkeypatch.delenv("PRISME_TEST_KEY", raising=False)
    p = provider(tmp_path, api_factory(), api_key_env="PRISME_TEST_KEY")
    assert "PRISME_TEST_KEY" in p.check()


def test_pool_skips_a_broken_provider(tmp_path, api_factory):
    bad, good = api_factory("500"), api_factory()
    pool = Pool([provider(tmp_path, bad, "bad", breaker_failures=2), provider(tmp_path, good, "good")])
    for i in range(6):
        assert pool.complete_json("sys", f"user {i}", SCHEMA, task="t") == {"verdict": "valid"}
    assert bad.calls == 2              # circuit open after 2 failures: no more calls to it
    assert pool.members[0].circuit_open()
    assert pool.source_label() == "m"


class Stub(Backend):
    """Backend that answers, or fails with a hard error."""

    def __init__(self, name, tmp_path, fail=False):
        super().__init__({"retries": 0}, tmp_path / "run", tmp_path / f"cache-{name}")
        self.name, self.model, self.fail = name, name + "-model", fail

    def check(self):
        return None

    def _raw(self, system, user, schema):
        if self.fail:
            raise LLMError("HTTP 429: quota exceeded")
        return '{"verdict": "valid"}'


def test_fallback_chain_switches_and_says_so(tmp_path):
    chain = Fallback([Stub("first", tmp_path, fail=True), Stub("second", tmp_path, fail=True), Stub("third", tmp_path)])
    assert chain.complete_json("sys", "user", SCHEMA, task="t") == {"verdict": "valid"}
    assert chain.active.name == "third"
    assert chain.source_label() == "third-model"
    assert chain.switch["from"] == "first:first-model" and chain.switch["to"] == "third:third-model"


def test_get_backend_builds_the_chain(tmp_path):
    assert not get_backend({"backend": "none", "fallback": "ollama"}, tmp_path / "r", tmp_path / "c").enabled()
    cfg = {"backend": "ollama", "fallback": "none"}
    assert get_backend(cfg, tmp_path / "r", tmp_path / "c").name == "ollama"
    cfg = {"backend": "claude", "fallback": "ollama"}
    assert isinstance(get_backend(cfg, tmp_path / "r", tmp_path / "c"), Fallback)
    cfg = {"backend": "pool", "providers": {"x": {"base_url": "http://127.0.0.1:9/v1", "api_key_env": "PRISME_NOPE",
                                                   "model": "m"}}}
    assert not get_backend(cfg, tmp_path / "r", tmp_path / "c").enabled()  # no key: nothing left in the pool


def test_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISME_ALREADY", "kept")
    monkeypatch.delenv("PRISME_NEW", raising=False)
    (tmp_path / ".env").write_text('# comment\nPRISME_NEW="abc"\nPRISME_ALREADY=other\nEMPTY=\n', encoding="utf-8")
    assert load_dotenv(tmp_path / ".env") == ["PRISME_NEW"]
    import os
    assert os.environ["PRISME_NEW"] == "abc" and os.environ["PRISME_ALREADY"] == "kept"
    monkeypatch.delenv("PRISME_NEW")
