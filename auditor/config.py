"""Configuration loading: ``auditor.toml`` (no secrets) plus environment variables and ``.env``."""

from __future__ import annotations

import logging
import os
import tomllib
from collections.abc import Mapping
from datetime import datetime, time
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, SecretStr, ValidationError, field_validator, model_validator

from auditor.models import Axis

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Invalid or incomplete configuration. Messages never contain secret values."""


class HealthMode(StrEnum):
    """How a provider's health is checked."""

    MODELS = "models"  # GET /models then a 1-token completion (Ollama)
    CHAT = "chat"      # 1-token completion over POST only (proxy that relays POST only)


class ProviderConfig(BaseModel):
    """Settings of one OpenAI-compatible LLM provider.

    The URL and the API key can be read from environment variables so that no
    secret is ever written to ``auditor.toml``.

    Attributes:
        name: Unique provider name.
        base_url: Base URL up to ``/v1``; exclusive with ``base_url_env``.
        base_url_env: Environment variable holding the base URL.
        api_key: Resolved API key (never set from the TOML file).
        api_key_env: Environment variable holding the API key.
        model: Model name sent with each request.
        priority: Lower is preferred; higher priorities are fallbacks.
        max_concurrency: Maximum simultaneous requests to this provider.
        request_timeout_s: Read timeout of a request, in seconds.
        health_mode: How the provider's health is checked.
        extra_body: Extra fields merged into every chat completion request.
    """

    name: str
    base_url: str | None = None
    base_url_env: str | None = None
    api_key: SecretStr | None = None
    api_key_env: str | None = None
    model: str
    priority: int = 0
    max_concurrency: int = Field(default=1, ge=1)
    request_timeout_s: float = Field(default=600.0, gt=0)
    health_mode: HealthMode = HealthMode.CHAT
    extra_body: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_base_url_source(self) -> ProviderConfig:
        """Require exactly one of ``base_url`` and ``base_url_env``."""
        if not self.base_url and not self.base_url_env:
            raise ValueError("base_url ou base_url_env est obligatoire")
        if self.base_url and self.base_url_env:
            raise ValueError("base_url et base_url_env sont exclusifs")
        return self

    @property
    def is_resolved(self) -> bool:
        """Whether the URL and, if required, the API key are known."""
        return bool(self.base_url) and (self.api_key_env is None or self.api_key is not None)

    def resolve_env(self, environ: Mapping[str, str]) -> ProviderConfig:
        """Return a copy whose URL and API key are read from the environment.

        Args:
            environ: Environment variables, typically from :func:`load_environment`.

        Returns:
            A resolved copy of this configuration.

        Raises:
            ConfigError: A required variable is missing or the URL is not HTTP(S).
        """
        updates: dict[str, Any] = {}
        if self.base_url_env:
            updates["base_url"] = self._require(environ, self.base_url_env)
        if self.api_key_env:
            updates["api_key"] = SecretStr(self._require(environ, self.api_key_env))
        resolved = self.model_copy(update=updates)
        if not str(resolved.base_url).startswith(("http://", "https://")):
            origin = self.base_url_env or "base_url"
            raise ConfigError(f"provider '{self.name}' : {origin} doit commencer par http:// ou https://")
        return resolved

    def _require(self, environ: Mapping[str, str], var: str) -> str:
        """Return a non-empty variable, or raise a ConfigError naming the variable only."""
        value = environ.get(var, "").strip()
        if not value:
            raise ConfigError(f"provider '{self.name}' : variable d'environnement {var} absente ou vide")
        return value


class Settings(BaseModel):
    """Run settings loaded from ``auditor.toml``.

    Attributes:
        axes: Axes to audit.
        max_llm_calls: Budget of LLM calls for a run.
        deadline: Local time at which the analysis stops, if any.
        report_every_s: Interval between partial reports, in seconds.
        providers: LLM providers, at least one.
    """

    axes: list[Axis] = Field(default_factory=lambda: list(Axis))
    max_llm_calls: int = Field(default=400, ge=0)
    deadline: time | None = None
    report_every_s: int = Field(default=300, gt=0)
    providers: list[ProviderConfig] = Field(min_length=1)

    @field_validator("deadline", mode="before")
    @classmethod
    def _parse_deadline(cls, value: Any) -> Any:
        """Accept a ``"HH:MM"`` string for the deadline."""
        if isinstance(value, str):
            try:
                return datetime.strptime(value.strip(), "%H:%M").time()
            except ValueError as exc:
                raise ValueError("format attendu HH:MM, ex. 16:30") from exc
        return value

    @field_validator("providers")
    @classmethod
    def _unique_names(cls, providers: list[ProviderConfig]) -> list[ProviderConfig]:
        """Reject duplicate provider names."""
        names = [p.name for p in providers]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"noms de provider en double : {', '.join(duplicates)}")
        return providers

    @classmethod
    def load(cls, path: str | Path) -> Settings:
        """Load and validate a TOML configuration file.

        Args:
            path: Path to ``auditor.toml``.

        Returns:
            The validated settings (environment variables are not resolved yet).

        Raises:
            ConfigError: The file is missing, is not valid TOML, contains an API key
                or fails validation.
        """
        path = Path(path)
        if not path.is_file():
            raise ConfigError(f"fichier de configuration introuvable : {path}")
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"TOML invalide dans {path} : {exc}") from exc

        providers = data.get("providers", [])
        for provider in providers:
            if isinstance(provider, dict) and "api_key" in provider:
                raise ConfigError(
                    f"provider '{provider.get('name', '?')}' : ne mets pas la clé dans {path.name}, "
                    "utilise api_key_env et le fichier .env"
                )
        try:
            settings = cls(**data.get("run", {}), providers=providers)
            logger.debug("configuration %s : axes %s, budget %d, providers %s", path,
                         [a.value for a in settings.axes], settings.max_llm_calls,
                         [p.name for p in settings.providers])
            return settings
        except ValidationError as exc:
            raise ConfigError(f"configuration invalide ({path}) :\n{_format_errors(exc)}") from exc


def _format_errors(exc: ValidationError) -> str:
    """Format pydantic errors without echoing input values, which could be secret."""
    lines = []
    for err in exc.errors(include_input=False, include_url=False):
        loc = ".".join(str(part) for part in err["loc"]) or "(racine)"
        lines.append(f"  - {loc} : {err['msg']}")
    return "\n".join(lines)


def parse_dotenv(text: str) -> dict[str, str]:
    """Parse a minimal ``.env`` file.

    Supports ``KEY=value`` lines, comments, quoted values and the ``export`` prefix.

    Args:
        text: Content of the ``.env`` file.

    Returns:
        The parsed variables.
    """
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if key:
            values[key] = value
    return values


def load_environment(env_file: str | Path | None = ".env") -> dict[str, str]:
    """Merge ``.env`` (if present) with the process environment, which takes precedence.

    Args:
        env_file: Path to the ``.env`` file, or ``None`` to skip it.

    Returns:
        The merged environment variables.
    """
    merged: dict[str, str] = {}
    if env_file is not None:
        path = Path(env_file)
        if path.is_file():
            values = parse_dotenv(path.read_text(encoding="utf-8"))
            logger.debug("%s : variables %s (valeurs jamais journalisées)", path, sorted(values))
            merged.update(values)
        else:
            logger.debug("%s absent : seules les variables d'environnement sont utilisées", path)
    merged.update(os.environ)
    return merged
