"""Tests of configuration loading, environment resolution and ``.env`` parsing."""

from datetime import time
from pathlib import Path

import pytest

from auditor.config import ConfigError, HealthMode, ProviderConfig, Settings, load_environment, parse_dotenv
from auditor.models import Axis

from .conftest import FAKE_KEY

REPO_ROOT = Path(__file__).resolve().parent.parent

VALID_TOML = """
[run]
axes = ["security", "green_it"]
max_llm_calls = 50
deadline = "16:30"

[[providers]]
name = "proxy"
base_url_env = "AUDITOR_PROXY_URL"
api_key_env = "AUDITOR_PROXY_API_KEY"
model = "qwen3.5:4b"
max_concurrency = 4

[[providers]]
name = "ollama"
base_url = "http://127.0.0.1:11434/v1"
model = "qwen3.5:4b"
priority = 10
health_mode = "models"

[providers.extra_body]
reasoning_effort = "none"
"""


def write(tmp_path, text):
    """Write ``text`` to ``auditor.toml`` in ``tmp_path`` and return its path."""
    path = tmp_path / "auditor.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_valid(tmp_path):
    settings = Settings.load(write(tmp_path, VALID_TOML))
    assert settings.axes == [Axis.SECURITY, Axis.GREEN_IT]
    assert settings.max_llm_calls == 50
    assert settings.deadline == time(16, 30)
    proxy, ollama = settings.providers
    assert proxy.base_url is None and proxy.base_url_env == "AUDITOR_PROXY_URL"
    assert proxy.health_mode is HealthMode.CHAT
    assert ollama.priority == 10 and ollama.health_mode is HealthMode.MODELS
    assert ollama.extra_body == {"reasoning_effort": "none"}
    assert proxy.extra_body == {}


def test_repository_config_is_valid():
    settings = Settings.load(REPO_ROOT / "auditor.toml")
    names = [p.name for p in settings.providers]
    assert names == ["gemini", "mammouth", "proxy", "ollama"]
    assert all(p.api_key is None for p in settings.providers)
    gemini, mammouth, proxy, ollama = settings.providers
    # gemini, mammouth and the proxy work in parallel, one call each; Ollama is the last resort.
    assert gemini.priority == mammouth.priority == proxy.priority < ollama.priority
    assert gemini.max_concurrency == mammouth.max_concurrency == proxy.max_concurrency == 1
    assert gemini.api_key_env == "GEMINI_API_KEY" and gemini.base_url.startswith("https://generativelanguage")
    assert mammouth.api_key_env == "MAMMOUTH_API_KEY" and mammouth.base_url == "https://api.mammouth.ai/v1"
    assert gemini.model == "gemini-3.6-flash" and mammouth.model  # mammouth : modèle au choix
    assert gemini.extra_body == {"reasoning_effort": "minimal"}
    assert proxy.extra_body == {"reasoning_effort": "none"}
    assert proxy.base_url is None  # the proxy URL stays out of the file


async def test_repository_config_runs_three_providers_in_parallel():
    from auditor.llm.pool import ProviderPool

    settings = Settings.load(REPO_ROOT / "auditor.toml")
    env = {"GEMINI_API_KEY": FAKE_KEY, "MAMMOUTH_API_KEY": FAKE_KEY,
           "AUDITOR_PROXY_URL": "https://llm.test/llm/v1", "AUDITOR_PROXY_API_KEY": FAKE_KEY}
    async with ProviderPool.from_settings(settings, env) as pool:
        assert [s.name for s in pool.active()] == ["gemini", "mammouth", "proxy"]  # Ollama en réserve
        pool.get("gemini").breaker.trip()
        assert [s.name for s in pool.active()] == ["mammouth", "proxy"]  # les deux autres continuent


async def test_repository_config_without_cloud_keys_falls_back_to_proxy():
    from auditor.llm.pool import ProviderPool

    settings = Settings.load(REPO_ROOT / "auditor.toml")
    env = {"AUDITOR_PROXY_URL": "https://llm.test/llm/v1", "AUDITOR_PROXY_API_KEY": FAKE_KEY}
    async with ProviderPool.from_settings(settings, env) as pool:
        assert [s.name for s in pool.slots] == ["proxy", "ollama"]
        assert [s.name for s in pool.active()] == ["proxy"]
        assert len(pool.config_errors) == 2
        assert "GEMINI_API_KEY" in pool.config_errors[0] and "MAMMOUTH_API_KEY" in pool.config_errors[1]


def test_missing_file():
    with pytest.raises(ConfigError, match="introuvable"):
        Settings.load("nexiste/pas.toml")


def test_invalid_toml(tmp_path):
    with pytest.raises(ConfigError, match="TOML invalide"):
        Settings.load(write(tmp_path, "[run\n"))


def test_api_key_in_toml_is_rejected(tmp_path):
    text = VALID_TOML.replace('api_key_env = "AUDITOR_PROXY_API_KEY"', f'api_key = "{FAKE_KEY}"')
    with pytest.raises(ConfigError, match="api_key_env") as excinfo:
        Settings.load(write(tmp_path, text))
    assert FAKE_KEY not in str(excinfo.value)


def test_duplicate_provider_names(tmp_path):
    text = VALID_TOML.replace('name = "ollama"', 'name = "proxy"')
    with pytest.raises(ConfigError, match="double"):
        Settings.load(write(tmp_path, text))


def test_no_provider(tmp_path):
    with pytest.raises(ConfigError, match="providers"):
        Settings.load(write(tmp_path, "[run]\nmax_llm_calls = 1\n"))


def test_bad_deadline(tmp_path):
    with pytest.raises(ConfigError, match="HH:MM"):
        Settings.load(write(tmp_path, VALID_TOML.replace('"16:30"', '"16h30"')))


def test_base_url_sources_are_exclusive():
    with pytest.raises(ValueError):
        ProviderConfig(name="x", model="m")
    with pytest.raises(ValueError):
        ProviderConfig(name="x", model="m", base_url="http://a/v1", base_url_env="URL")


def test_resolve_env_ok():
    cfg = ProviderConfig(name="proxy", model="m", base_url_env="URL", api_key_env="KEY")
    assert not cfg.is_resolved
    resolved = cfg.resolve_env({"URL": "https://vps.test/llm/v1", "KEY": FAKE_KEY})
    assert resolved.is_resolved
    assert resolved.base_url == "https://vps.test/llm/v1"
    assert resolved.api_key.get_secret_value() == FAKE_KEY
    assert FAKE_KEY not in repr(resolved) and FAKE_KEY not in str(resolved.model_dump())


def test_resolve_env_missing_key_names_variable_only():
    cfg = ProviderConfig(name="proxy", model="m", base_url_env="URL", api_key_env="KEY")
    with pytest.raises(ConfigError, match="KEY absente") as excinfo:
        cfg.resolve_env({"URL": "https://vps.test/llm/v1", "KEY": "   "})
    assert "vps.test" not in str(excinfo.value)


def test_resolve_env_rejects_non_http_url():
    cfg = ProviderConfig(name="proxy", model="m", base_url_env="URL")
    with pytest.raises(ConfigError, match="http"):
        cfg.resolve_env({"URL": "vps.test/llm/v1"})


def test_parse_dotenv():
    text = """
# commentaire
AUDITOR_PROXY_URL=https://vps.test/llm/v1
export AUDITOR_PROXY_API_KEY="sk-abc #pas un commentaire"
SIMPLE = valeur # commentaire
VIDE=
LIGNE_INVALIDE
"""
    assert parse_dotenv(text) == {
        "AUDITOR_PROXY_URL": "https://vps.test/llm/v1",
        "AUDITOR_PROXY_API_KEY": "sk-abc #pas un commentaire",
        "SIMPLE": "valeur",
        "VIDE": "",
    }


def test_process_environment_wins_over_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("AUDITOR_TEST_VAR=depuis_fichier\nAUDITOR_ONLY_FILE=fichier\n", encoding="utf-8")
    monkeypatch.setenv("AUDITOR_TEST_VAR", "depuis_process")
    env = load_environment(env_file)
    assert env["AUDITOR_TEST_VAR"] == "depuis_process"
    assert env["AUDITOR_ONLY_FILE"] == "fichier"


def test_missing_dotenv_is_fine(tmp_path):
    assert isinstance(load_environment(tmp_path / "absent.env"), dict)
