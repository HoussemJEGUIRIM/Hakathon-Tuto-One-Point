"""Shared fixtures and helpers: fake provider configuration and mocked HTTP clients."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from auditor.config import HealthMode, ProviderConfig
from auditor.llm.client import OpenAICompatClient

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FAKE_KEY = "sk-test-0123456789-secret"
BASE_URL = "https://llm.test/llm/v1"
MESSAGES = [{"role": "user", "content": "bonjour"}]


def chat_ok(content: str = "réponse", model: str = "qwen-test") -> dict[str, Any]:
    """Return a minimal successful chat completion body."""
    return {
        "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3},
    }


def provider_config(**overrides: Any) -> ProviderConfig:
    """Return a resolved proxy configuration, with optional field overrides."""
    values: dict[str, Any] = {
        "name": "proxy",
        "base_url": BASE_URL,
        "api_key": SecretStr(FAKE_KEY),
        "api_key_env": "AUDITOR_PROXY_API_KEY",
        "model": "qwen-test",
        "max_concurrency": 2,
        "request_timeout_s": 30,
        "health_mode": HealthMode.CHAT,
    }
    values.update(overrides)
    return ProviderConfig(**values)


class SleepRecorder:
    """Replacement for ``asyncio.sleep`` that records delays without waiting."""

    def __init__(self) -> None:
        """Start with no recorded delay."""
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        """Record the requested delay."""
        self.delays.append(delay)


def build_mini_repo(dest: Path) -> Path:
    """Copy the static ``mini_repo`` fixture to ``dest`` and add the generated parts.

    Generated parts are kept out of git: a 2 MB image, a vendored ``node_modules``,
    a ``.git`` directory, a minified bundle, a CRLF file and a Latin-1 file.
    """
    repo = dest / "mini_repo"
    shutil.copytree(FIXTURES / "mini_repo", repo)
    (repo / "assets").mkdir()
    (repo / "assets" / "hero.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024))
    lodash = repo / "node_modules" / "lodash"
    lodash.mkdir(parents=True)
    (lodash / "package.json").write_text('{"name": "lodash"}', encoding="utf-8")
    (lodash / "index.js").write_bytes(b"module.exports = {};\n" * 50)
    (repo / ".git").mkdir()
    (repo / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (repo / "public").mkdir()
    (repo / "public" / "vendor.min.js").write_text("var a=1;" * 400, encoding="utf-8")
    (repo / "src").mkdir()
    (repo / "src" / "crlf.js").write_bytes(b"const a = 1;\r\nconst b = 2;\r\n")
    (repo / "docs").mkdir()
    (repo / "docs" / "legacy.txt").write_bytes("Café crème\n".encode("latin-1"))
    return repo


@pytest.fixture
def mini_repo(tmp_path: Path) -> Path:
    """Provide a fresh copy of the ``mini_repo`` fixture with its generated parts."""
    return build_mini_repo(tmp_path)


@pytest.fixture
def sleeps() -> SleepRecorder:
    """Provide a sleep recorder shared with the client built by ``make_client``."""
    return SleepRecorder()


@pytest.fixture
def make_client(sleeps: SleepRecorder) -> Callable[..., OpenAICompatClient]:
    """Provide a factory building a client whose HTTP calls go to a mock handler."""

    def factory(handler: Callable[[httpx.Request], Any], **cfg_overrides: Any) -> OpenAICompatClient:
        """Build a client calling ``handler`` instead of the network."""
        return OpenAICompatClient(
            provider_config(**cfg_overrides),
            transport=httpx.MockTransport(handler),
            sleep=sleeps,
        )

    return factory
