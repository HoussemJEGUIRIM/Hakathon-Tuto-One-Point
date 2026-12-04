"""Tests of the provider pool and of the ``ping`` command."""

import io

import httpx
import pytest

from auditor.cli import ping_command
from auditor.config import Settings
from auditor.llm.circuit import CircuitState
from auditor.llm.client import HealthStatus
from auditor.llm.pool import ProviderPool, ProviderSlot

from .conftest import FAKE_KEY, chat_ok, provider_config

TOML = """
[[providers]]
name = "proxy"
base_url_env = "AUDITOR_PROXY_URL"
api_key_env = "AUDITOR_PROXY_API_KEY"
model = "qwen3.5:4b"

[[providers]]
name = "fallback"
base_url = "https://fallback.test/v1"
model = "qwen3.5:4b"
priority = 10
health_mode = "models"
"""

ENV = {"AUDITOR_PROXY_URL": "https://vps.test/llm/v1", "AUDITOR_PROXY_API_KEY": FAKE_KEY}


class FakeClient:
    """LLM client stub with a fixed health status."""

    def __init__(self, name, ok=True):
        """Create a stub that is healthy or not."""
        self.name = name
        self.ok = ok
        self.closed = False

    async def complete(self, messages, **kwargs):  # pragma: no cover - unused here
        """Not used by these tests."""
        raise NotImplementedError

    async def health(self, timeout=None):
        """Return the fixed health status."""
        return HealthStatus(provider=self.name, ok=self.ok, model="m", detail="OK" if self.ok else "KO")

    async def aclose(self):
        """Record that the client was closed."""
        self.closed = True


def slot(name, priority, ok=True):
    """Return a provider slot backed by a :class:`FakeClient`."""
    return ProviderSlot(config=provider_config(name=name, priority=priority), client=FakeClient(name, ok))


async def test_slots_sorted_by_priority():
    pool = ProviderPool([slot("fallback", 10), slot("proxy", 0)])
    assert [s.name for s in pool.slots] == ["proxy", "fallback"]


async def test_primary_active_when_healthy():
    pool = ProviderPool([slot("proxy", 0), slot("fallback", 10)])
    statuses = await pool.startup_check()
    assert all(s.ok for s in statuses)
    assert [s.name for s in pool.active()] == ["proxy"]  # fallback reste en réserve


async def test_fallback_active_only_when_primary_down():
    pool = ProviderPool([slot("proxy", 0, ok=False), slot("fallback", 10)])
    await pool.startup_check()
    assert pool.get("proxy").breaker.state is CircuitState.OPEN
    assert [s.name for s in pool.active()] == ["fallback"]


async def test_no_provider_available():
    pool = ProviderPool([slot("proxy", 0, ok=False), slot("fallback", 10, ok=False)])
    await pool.startup_check()
    assert pool.active() == []


async def test_same_priority_providers_are_active_together():
    pool = ProviderPool([slot("vps-a", 0), slot("vps-b", 0), slot("fallback", 10)])
    assert {s.name for s in pool.active()} == {"vps-a", "vps-b"}


async def test_aclose_closes_every_client():
    slots = [slot("proxy", 0), slot("fallback", 10)]
    async with ProviderPool(slots):
        pass
    assert all(s.client.closed for s in slots)


async def test_from_settings_skips_unconfigured_provider(tmp_path):
    path = tmp_path / "auditor.toml"
    path.write_text(TOML, encoding="utf-8")
    settings = Settings.load(path)
    async with ProviderPool.from_settings(settings, {}) as pool:
        assert [s.name for s in pool.slots] == ["fallback"]
        assert len(pool.config_errors) == 1 and "AUDITOR_PROXY_URL" in pool.config_errors[0]


async def test_from_settings_resolves_env(tmp_path):
    path = tmp_path / "auditor.toml"
    path.write_text(TOML, encoding="utf-8")
    async with ProviderPool.from_settings(Settings.load(path), ENV) as pool:
        proxy = pool.get("proxy")
        assert proxy.config.base_url == ENV["AUDITOR_PROXY_URL"]
        assert pool.config_errors == []


# --------------------------------------------------------------------- commande ping


def routed_transport(proxy_status=200):
    """Return a transport simulating both the proxy and fallback, routed by host."""

    def handler(request: httpx.Request):
        """Answer as the POST-only proxy or as fallback depending on the host."""
        if request.url.host == "vps.test":
            if request.method != "POST":
                return httpx.Response(405)
            if proxy_status != 200:
                return httpx.Response(proxy_status)
            assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
            return httpx.Response(200, json=chat_ok("ok"))
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "qwen3.5:4b"}]})
        return httpx.Response(200, json=chat_ok("ok"))

    return httpx.MockTransport(handler)


@pytest.fixture
def ping_files(tmp_path):
    """Write a configuration and a ``.env`` file, and return their paths."""
    config = tmp_path / "auditor.toml"
    config.write_text(TOML, encoding="utf-8")
    env = tmp_path / ".env"
    env.write_text("\n".join(f"{k}={v}" for k, v in ENV.items()), encoding="utf-8")
    return config, env


async def test_ping_all_ok(ping_files, monkeypatch):
    for key in ENV:
        monkeypatch.delenv(key, raising=False)
    config, env = ping_files
    out = io.StringIO()
    code = await ping_command(str(config), str(env), 5, transport=routed_transport(), out=out)
    text = out.getvalue()
    assert code == 0
    assert "proxy" in text and "fallback" in text
    assert "Provider actif : proxy" in text
    assert FAKE_KEY not in text


async def test_ping_falls_back_when_key_refused(ping_files, monkeypatch):
    for key in ENV:
        monkeypatch.delenv(key, raising=False)
    config, env = ping_files
    out = io.StringIO()
    code = await ping_command(str(config), str(env), 5, transport=routed_transport(proxy_status=403), out=out)
    text = out.getvalue()
    assert code == 0
    assert "KO" in text and "clé API refusée" in text
    assert "Provider actif : fallback" in text
    assert FAKE_KEY not in text


async def test_ping_invalid_config(tmp_path):
    out = io.StringIO()
    code = await ping_command(str(tmp_path / "absent.toml"), None, 5, out=out)
    assert code == 2
    assert "introuvable" in out.getvalue()
