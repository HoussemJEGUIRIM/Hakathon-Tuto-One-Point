"""Backend for any OpenAI-compatible chat API: Mammouth AI, the team's VPS proxy, Meta Model API (Muse Spark)...

One section per provider in config.toml ([providers.<name>]); keys come from environment variables (or .env),
never from the config file. Checked against the providers' docs (2026-12-04):
- Mammouth: https://api.mammouth.ai/v1, key sent as "Authorization: Bearer".
- Meta Model API: https://api.meta.ai/v1, structured output with response_format json_schema; reasoning_effort
  "none" is refused by Muse Spark (HTTP 400); temperature is best left at its default.

Structured output: we ask for response_format json_schema, then fall back to json_object, then to plain text
if the provider refuses it (HTTP 400). The answer is validated against the schema in any case.

Circuit breaker (adapted from the colleague's auditor/llm/circuit.py): after `breaker_failures` network or server
errors in a row, the provider is skipped for `breaker_cooldown_s`, then one call is let through to test it.
"""
from __future__ import annotations

import json
import os
import random
import threading
import time
import urllib.error
import urllib.request

from . import Backend, LLMError

JSON_MODES = ["json_schema", "json_object", "none"]


class OpenAICompat(Backend):
    remote = True

    def __init__(self, name: str, cfg: dict, run_dir, cache_dir):
        super().__init__(cfg, run_dir, cache_dir)
        self.name = name
        self.model = cfg.get("model", "")
        url = cfg.get("base_url") or os.environ.get(cfg.get("base_url_env", ""), "")
        self.base_url = url.rstrip("/")
        self.key_env = cfg.get("api_key_env", "")
        self.api_key = os.environ.get(self.key_env, "") if self.key_env else ""
        self.timeout = int(cfg.get("timeout", 180))
        self.num_ctx = int(cfg.get("num_ctx", 0))  # context in tokens, when small (local or VPS model)
        self.max_concurrency = max(1, int(cfg.get("max_concurrency", 1)))
        self.slots = threading.BoundedSemaphore(self.max_concurrency)
        mode = cfg.get("json_mode", "json_schema")
        self.json_modes = JSON_MODES[JSON_MODES.index(mode):] if mode in JSON_MODES else JSON_MODES
        self.extra = dict(cfg.get("extra_body") or {})
        self.temperature = cfg.get("temperature", 0)
        # circuit breaker
        self.breaker_failures = int(cfg.get("breaker_failures", 3))
        self.breaker_cooldown = float(cfg.get("breaker_cooldown_s", 60))
        self._fails = 0
        self._open_until = 0.0
        self._lock = threading.Lock()

    # --- availability
    def configured(self) -> str | None:
        if not self.base_url:
            return f"{self.name}: no base URL (set {self.cfg.get('base_url_env') or 'base_url'})"
        if self.key_env and not self.api_key:
            return f"{self.name}: {self.key_env} is not set (environment or .env)"
        if not self.model:
            return f"{self.name}: no model in config.toml"
        return None

    def check(self) -> str | None:
        """Error message if the provider cannot be used. GET /models only (no paid call)."""
        err = self.configured()
        if err:
            return err
        try:
            self._request("GET", "/models", None, timeout=15)
        except LLMError as e:
            msg = str(e)
            if msg.startswith(("HTTP 404", "HTTP 405")):  # some proxies do not relay /models
                return None
            return f"{self.name} is not usable ({msg[:160]})"
        return None

    def circuit_open(self) -> bool:
        return time.time() < self._open_until

    # --- HTTP
    def _request(self, method: str, path: str, body: dict | None, timeout: float):
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "prisme-audit"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.base_url + path, method=method, headers=headers,
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            err = LLMError(f"HTTP {e.code}: {msg}")
            err.status = e.code
            err.retry_after = e.headers.get("Retry-After") if e.headers else None
            raise err
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
            err = LLMError(f"connection error: {e}")
            err.status = 0
            err.retry_after = None
            raise err

    def _payload(self, system: str, user: str, schema: dict, mode: str) -> dict:
        body = {"model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "max_tokens": int(self.cfg.get("max_tokens", 2000)), **self.extra}
        if self.temperature is not None and self.temperature != "":
            body["temperature"] = self.temperature
        if mode == "json_schema":
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "answer", "schema": schema, "strict": False}}
        elif mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        return body

    def _raw(self, system, user, schema):
        if self.circuit_open():
            raise LLMError(f"circuit open: {self.name} failed {self.breaker_failures} times in a row, "
                           f"skipped for {self.breaker_cooldown:.0f} s")
        attempts = int(self.cfg.get("http_retries", 3))
        with self.slots:
            attempt = 0
            while True:
                attempt += 1
                mode = self.json_modes[0]
                try:
                    data = self._request("POST", "/chat/completions",
                                         self._payload(system, user, schema, mode), self.timeout)
                except LLMError as e:
                    st = getattr(e, "status", 0)
                    low = str(e).lower()
                    if st == 400 and len(self.json_modes) > 1 and ("response_format" in low or "json" in low):
                        with self._lock:  # provider refuses this structured output mode: try the next one
                            if mode == self.json_modes[0] and len(self.json_modes) > 1:
                                self.json_modes.pop(0)
                        attempt -= 1  # not a real failure
                        continue
                    if st in (401, 403) or (400 <= st < 500 and st != 429):
                        raise  # key or request problem: retrying will not help
                    if attempt >= attempts:
                        self._failure()
                        raise
                    wait = _retry_after(getattr(e, "retry_after", None)) or min(30.0, 0.5 * 2 ** attempt)
                    time.sleep(wait * (1 + 0.25 * random.random()))
                    continue
                self._success()
                break
        ch = (data.get("choices") or [{}])[0]
        content = (ch.get("message") or {}).get("content") or ""
        if isinstance(content, list):  # some providers return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        u = data.get("usage") or {}
        self.last_usage = {"in": int(u.get("prompt_tokens") or 0), "out": int(u.get("completion_tokens") or 0)}
        if not content.strip():
            raise LLMError(f"empty answer from {self.name} (finish_reason {ch.get('finish_reason')}); "
                           "max_tokens too low or reasoning too long?")
        return content

    def _failure(self) -> None:
        with self._lock:
            self._fails += 1
            if self._fails >= self.breaker_failures:
                self._open_until = time.time() + self.breaker_cooldown
                self._fails = self.breaker_failures - 1  # half-open after the cooldown: one more failure reopens

    def _success(self) -> None:
        with self._lock:
            self._fails = 0
            self._open_until = 0.0


def _retry_after(v) -> float | None:
    try:
        return min(30.0, float(v)) if v else None
    except ValueError:
        return None
