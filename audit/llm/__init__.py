"""Backend-agnostic LLM layer: send this prompt, get valid JSON back.

Two interchangeable backends (ollama, claude) plus "none" (tools only).
Shared by all: disk cache, a log of every prompt and answer, JSON validation, retries.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from ..util import log


class LLMError(Exception):
    pass


def validate(data, schema: dict, path: str = "$") -> list[str]:
    """Minimal JSON Schema validator (type, required, properties, items, enum, maxItems)."""
    errs: list[str] = []
    t = schema.get("type")
    types = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool}
    if t and not isinstance(data, types[t]) or (t in ("integer", "number") and isinstance(data, bool)):
        return [f"{path}: expected {t}"]
    if "enum" in schema and data not in schema["enum"]:
        errs.append(f"{path}: value {data!r} not in {schema['enum']}")
    if t == "object":
        for k in schema.get("required", []):
            if k not in data:
                errs.append(f"{path}.{k} : champ manquant")
        for k, sub in schema.get("properties", {}).items():
            if k in data:
                errs.extend(validate(data[k], sub, f"{path}.{k}"))
    if t == "array":
        for i, it in enumerate(data[: schema.get("maxItems", len(data))]):
            errs.extend(validate(it, schema.get("items", {}), f"{path}[{i}]"))
    return errs


def extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    return None


class Backend:
    name = "none"

    def __init__(self, cfg: dict, run_dir: Path, cache_dir: Path):
        self.cfg = cfg
        self.model = cfg.get("model", "")
        self.run_dir = run_dir
        self.cache_dir = cache_dir
        self.calls = 0
        self.cache_hits = 0
        self.failures = 0
        self.seconds = 0.0
        # footprint: tokens actually used, and tokens saved by the cache
        self.tok_in = 0
        self.tok_out = 0
        self.cost_usd = 0.0
        self.saved_in = 0
        self.saved_out = 0
        self.last_usage: dict = {}
        self.last_error = ""
        self.consec_errors = 0      # consecutive backend errors (quota, connection...), used to decide the switch
        run_dir.mkdir(parents=True, exist_ok=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._log = (run_dir / "prompts.jsonl").open("a", encoding="utf-8")

    @property
    def label(self) -> str:
        return f"{self.name}:{self.model}" if self.model else self.name

    def enabled(self) -> bool:
        return self.name != "none"

    def _raw(self, system: str, user: str, schema: dict) -> str:  # each backend implements this
        raise NotImplementedError

    def complete_json(self, system: str, user: str, schema: dict, *, task: str, max_items: int | None = None):
        """Return a validated dict, or None if the backend failed after its retries."""
        if not self.enabled():
            return None
        # The schema is also repeated in the prompt (as the Ollama docs recommend) so the model knows what to produce.
        user = user + "\n\nAnswer ONLY with a JSON object matching this schema:\n" + json.dumps(schema, ensure_ascii=False)
        key = hashlib.sha256(json.dumps([self.label, system, user, schema], ensure_ascii=False).encode()).hexdigest()[:32]
        cpath = self.cache_dir / f"{key}.json"
        if cpath.exists():
            try:
                data = json.loads(cpath.read_text(encoding="utf-8"))
                usage = {}
                if isinstance(data, dict) and data.get("_v") == 2:
                    usage, data = data.get("usage", {}), data["answer"]
                self.cache_hits += 1
                self.saved_in += usage.get("in", 0)
                self.saved_out += usage.get("out", 0)
                self._write_log(task, system, user, data, 0.0, cached=True)
                return data
            except json.JSONDecodeError:
                pass
        retries = int(self.cfg.get("retries", 2))
        prompt = user
        last_err = ""
        for attempt in range(retries + 1):
            t0 = time.time()
            self.last_usage = {}
            try:
                raw = self._raw(system, prompt, schema)
            except LLMError as e:
                last_err = str(e)
                self.last_error = last_err
                self.consec_errors += 1
                self._write_log(task, system, prompt, None, time.time() - t0, error=last_err)
                break
            self.consec_errors = 0
            dt = time.time() - t0
            self.calls += 1
            self.seconds += dt
            u = self.last_usage
            self.tok_in += u.get("in", 0)
            self.tok_out += u.get("out", 0)
            self.cost_usd += u.get("cost_usd", 0.0)
            data = extract_json(raw)
            errs = ["answer is not JSON"] if data is None else validate(data, schema)
            if not errs:
                cpath.write_text(json.dumps({"_v": 2, "answer": data, "usage": u}, ensure_ascii=False), encoding="utf-8")
                self._write_log(task, system, prompt, data, dt, attempt=attempt, usage=u)
                return data
            last_err = "; ".join(errs[:5])
            self._write_log(task, system, prompt, raw[:4000], dt, error=last_err, attempt=attempt, usage=u)
            prompt = (user + "\n\nYour previous answer was invalid (" + last_err +
                      "). Answer ONLY with a JSON object matching the schema.")
        self.failures += 1
        log(f"      ! {task}: model call failed ({last_err[:120]})")
        return None

    def _write_log(self, task, system, user, response, seconds, **extra):
        rec = {"task": task, "engine": self.label, "seconds": round(seconds, 2), "system": system,
               "prompt": user, "answer": response, **extra}
        self._log.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._log.flush()

    def stats(self) -> dict:
        return {"engine": self.label, "calls": self.calls, "cache": self.cache_hits,
                "failures": self.failures, "seconds": round(self.seconds, 1),
                "tokens_in": self.tok_in, "tokens_out": self.tok_out,
                "tokens_cached": self.saved_in + self.saved_out,
                "api_cost_usd": round(self.cost_usd, 4)}


# Errors meaning this backend will not answer any more: quota used up, rate limit, not logged in...
_HARD_ERROR = re.compile(r"limit|quota|selected model|may not exist|not have access|usage|rate|429|529|overloaded|credit|billing|exceeded|login|auth|api key|"
                         r"unauthori[sz]ed|forbidden|not found|connection|refused", re.I)


class Fallback:
    """Main backend (Claude) with automatic fallback to the local backend (qwen).

    We switch once and for all as soon as the main backend returns a hard error (quota used up, not logged in...)
    or fails 3 times in a row. The current call is replayed on the fallback, so no work is lost, and each
    finding keeps the name of the backend that actually produced it.
    """

    def __init__(self, primary: Backend, secondary: Backend):
        self.primary, self.secondary = primary, secondary
        self.active = primary
        self.switch: dict | None = None

    # --- same interface as a Backend
    @property
    def name(self) -> str:
        return self.active.name

    @property
    def model(self) -> str:
        return self.active.model

    @property
    def label(self) -> str:
        if self.switch:
            return f"{self.primary.label} -> {self.secondary.label}"
        return self.active.label

    def enabled(self) -> bool:
        return True

    def _switch(self, reason: str) -> None:
        self.switch = {"from": self.primary.label, "to": self.secondary.label, "reason": reason[:200],
                       "time": time.strftime("%H:%M"), "calls_before": self.primary.calls}
        self.active = self.secondary
        log(f"   Switching to fallback: {self.primary.label} -> {self.secondary.label} ({reason[:120]})")

    def check(self) -> str | None:
        err = self.primary.check() if hasattr(self.primary, "check") else None
        if not err:
            return None
        err2 = self.secondary.check() if hasattr(self.secondary, "check") else None
        if err2:
            return f"{err} / fallback: {err2}"
        self._switch(err)
        return None

    def complete_json(self, system, user, schema, *, task, max_items=None):
        d = self.active.complete_json(system, user, schema, task=task, max_items=max_items)
        if d is None and self.active is self.primary and (
                _HARD_ERROR.search(self.primary.last_error or "") or self.primary.consec_errors >= 3):
            sec_err = self.secondary.check() if hasattr(self.secondary, "check") else None
            if not sec_err:
                self._switch(self.primary.last_error or "repeated failures")
                d = self.secondary.complete_json(system, user, schema, task=task, max_items=max_items)
        return d

    def stats(self) -> dict:
        engines = [b for b in (self.primary, self.secondary) if b.calls or b.cache_hits or b is self.active]
        per = [b.stats() for b in engines]
        tot = lambda k: sum(s.get(k, 0) for s in per)
        return {"engine": self.label, "calls": tot("calls"), "cache": tot("cache"), "failures": tot("failures"),
                "seconds": round(tot("seconds"), 1), "tokens_in": tot("tokens_in"),
                "tokens_out": tot("tokens_out"), "tokens_cached": tot("tokens_cached"),
                "api_cost_usd": round(tot("api_cost_usd"), 4),
                "remote_calls": sum(b.calls for b in engines if b.name == "claude"),
                "by_engine": per, "switch": self.switch}


def get_backend(cfg: dict, run_dir: Path, cache_dir: Path) -> Backend:
    name = cfg.get("backend", "ollama")
    fb = str(cfg.get("fallback", "") or "")
    if name == "claude" and fb and fb != "claude":
        primary = get_backend({**cfg, "fallback": ""}, run_dir, cache_dir)
        secondary = get_backend({**cfg, "backend": fb, "fallback": ""}, run_dir, cache_dir)
        if secondary.enabled():
            return Fallback(primary, secondary)
        return primary
    if name == "ollama":
        from .ollama import Ollama
        return Ollama(cfg.get("ollama", {}) | {"retries": cfg.get("retries", 2)}, run_dir, cache_dir)
    if name == "claude":
        from .claude_cli import ClaudeCLI
        return ClaudeCLI(cfg.get("claude", {}) | {"retries": cfg.get("retries", 2)}, run_dir, cache_dir)
    return Backend({}, run_dir, cache_dir)
