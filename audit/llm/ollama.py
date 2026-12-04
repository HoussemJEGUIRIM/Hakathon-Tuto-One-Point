"""Local Ollama backend (qwen3.5:4b by default).

Choices checked against the Ollama documentation (2026-12-03):
- `think: false` at the top level of the request turns off thinking (on by default for Qwen3.5).
  It also avoids ollama#18916 (thinking-only answers with no content).
- `format` = JSON Schema: structured output enforced by Ollama.
- `temperature: 0`: recommended by the Ollama docs for structured output.
- smaller `num_ctx` (8192): our prompts are short and this saves memory (8 GB of RAM).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import Backend, LLMError


class Ollama(Backend):
    name = "ollama"

    def __init__(self, cfg, run_dir, cache_dir):
        super().__init__(cfg, run_dir, cache_dir)
        self.model = cfg.get("model", "qwen3.5:4b")
        self.url = cfg.get("url", "http://127.0.0.1:11434").rstrip("/")
        self.num_ctx = int(cfg.get("num_ctx", 8192))
        self.timeout = int(cfg.get("timeout", 600))
        self.think_supported = True

    def check(self) -> str | None:
        """Return an error message if Ollama or the model is not available."""
        try:
            with urllib.request.urlopen(self.url + "/api/tags", timeout=5) as r:
                tags = json.loads(r.read().decode())
        except Exception as e:
            return f"Ollama is not reachable at {self.url} ({e}). Run: ollama serve"
        names = {m.get("name") for m in tags.get("models", [])}
        if self.model not in names and f"{self.model}:latest" not in names:
            return f"Model {self.model} is not installed. Run: ollama pull {self.model}"
        return None

    def _raw(self, system, user, schema):
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "seed": 0, "num_ctx": self.num_ctx,
                        "num_predict": int(self.cfg.get("num_predict", 1500))},
            "keep_alive": self.cfg.get("keep_alive", "30m"),
        }
        if self.think_supported:
            body["think"] = False
        req = urllib.request.Request(self.url + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            if "think" in msg.lower() and self.think_supported:
                self.think_supported = False  # model without thinking: retry without the field
                return self._raw(system, user, schema)
            raise LLMError(f"HTTP {e.code}: {msg[:200]}")
        except Exception as e:
            raise LLMError(str(e))
        self.last_usage = {"in": int(data.get("prompt_eval_count") or 0), "out": int(data.get("eval_count") or 0),
                           "gen_s": round((data.get("eval_duration") or 0) / 1e9, 2)}
        msg = data.get("message", {})
        content = msg.get("content") or ""
        if not content.strip() and msg.get("thinking"):
            content = msg["thinking"]  # last resort if only thinking came back
        return content
