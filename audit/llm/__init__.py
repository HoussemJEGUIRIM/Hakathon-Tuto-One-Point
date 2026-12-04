"""Backend-agnostic LLM layer: send this prompt, get valid JSON back.

Interchangeable backends: ollama (local), claude (Claude Code CLI), any OpenAI-compatible provider declared
in config.toml ([providers.<name>]: Mammouth, the VPS proxy, Meta Model API...), "pool" (all configured
providers in parallel) and "none" (tools only). A fallback chain switches to the next backend when one stops
answering. Shared by all: disk cache, a log of every prompt and answer, JSON validation, retries.
Calls may come from several threads (auditors run in parallel when workers > 1).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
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
                errs.append(f"{path}.{k}: missing field")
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
    remote = False  # runs on someone else's servers (footprint)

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
        self._tl = threading.local()  # per-thread usage and error of the last call
        self._stats_lock = threading.Lock()
        self.last_error = ""
        self.consec_errors = 0      # consecutive backend errors (quota, connection...), used to decide the switch
        run_dir.mkdir(parents=True, exist_ok=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
        self._log = (run_dir / "prompts.jsonl").open("a", encoding="utf-8")

    @property
    def label(self) -> str:
        return f"{self.name}:{self.model}" if self.model else self.name

    @property
    def last_usage(self) -> dict:
        return getattr(self._tl, "usage", {})

    @last_usage.setter
    def last_usage(self, v: dict) -> None:
        self._tl.usage = v

    def source_label(self) -> str:
        """Model that answered the last call made by this thread (for the finding's source)."""
        return self.model or self.name

    def available(self) -> bool:
        return True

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
        self._tl.error = ""
        for attempt in range(retries + 1):
            t0 = time.time()
            self.last_usage = {}
            try:
                raw = self._raw(system, prompt, schema)
            except LLMError as e:
                last_err = str(e)
                self._tl.error = last_err
                with self._stats_lock:
                    self.last_error = last_err
                    self.consec_errors += 1
                self._write_log(task, system, prompt, None, time.time() - t0, error=last_err)
                break
            dt = time.time() - t0
            u = self.last_usage
            with self._stats_lock:
                self.consec_errors = 0
                self.calls += 1
                self.seconds += dt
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
        with self._stats_lock:
            self.failures += 1
        log(f"      ! {task}: model call failed on {self.label} ({last_err[:120]})")
        return None

    def thread_error(self) -> str:
        """Error of the last call made by this thread ("" if it succeeded or failed on invalid JSON only)."""
        return getattr(self._tl, "error", "")

    _log_lock = threading.Lock()

    def _write_log(self, task, system, user, response, seconds, **extra):
        rec = {"task": task, "engine": self.label, "seconds": round(seconds, 2), "system": system,
               "prompt": user, "answer": response, **extra}
        with Backend._log_lock:
            self._log.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self._log.flush()

    def stats(self) -> dict:
        return {"engine": self.label, "calls": self.calls, "cache": self.cache_hits,
                "failures": self.failures, "seconds": round(self.seconds, 1),
                "tokens_in": self.tok_in, "tokens_out": self.tok_out,
                "tokens_cached": self.saved_in + self.saved_out,
                "api_cost_usd": round(self.cost_usd, 4),
                "remote_calls": self.calls if self.remote else 0}


# Errors meaning this backend will not answer any more: quota used up, rate limit, not logged in...
_HARD_ERROR = re.compile(r"limit|quota|selected model|may not exist|not have access|usage|rate|429|529|overloaded|credit|billing|exceeded|login|auth|api key|"
                         r"unauthori[sz]ed|forbidden|not found|connection|refused|circuit open|HTTP 40[13]|HTTP 5\d\d", re.I)


def _stats_sum(backends: list, label: str, switch=None) -> dict:
    per = [b.stats() for b in backends]
    tot = lambda k: sum(s.get(k, 0) for s in per)  # noqa: E731
    return {"engine": label, "calls": tot("calls"), "cache": tot("cache"), "failures": tot("failures"),
            "seconds": round(tot("seconds"), 1), "tokens_in": tot("tokens_in"),
            "tokens_out": tot("tokens_out"), "tokens_cached": tot("tokens_cached"),
            "api_cost_usd": round(tot("api_cost_usd"), 4),
            "remote_calls": sum(s.get("remote_calls", s.get("calls", 0) if b.remote else 0)
                                for b, s in zip(backends, per)),
            "by_engine": per, "switch": switch}


class Pool:
    """Several OpenAI-compatible providers working in parallel on the same queue of calls (idea and settings
    from the colleague's auditor/llm/pool.py). Each call goes to the least busy provider whose circuit is
    closed; if it fails there, the next provider gets it. A provider without its key is left out."""
    remote = True

    def __init__(self, members: list):
        self.members = members
        self.name = "pool"
        self.model = "+".join(m.model for m in members)
        self._tl = threading.local()
        self._busy = {id(m): 0 for m in members}
        self._lock = threading.Lock()

    @property
    def label(self) -> str:
        return "pool(" + ", ".join(m.label for m in self.members) + ")"

    @property
    def max_concurrency(self) -> int:
        return sum(m.max_concurrency for m in self.members)

    @property
    def num_ctx(self) -> int:
        sizes = [m.num_ctx for m in self.members if m.num_ctx]
        return min(sizes) if sizes else 0

    def enabled(self) -> bool:
        return True

    def available(self) -> bool:
        return any(not m.circuit_open() for m in self.members)

    def source_label(self) -> str:
        return getattr(self._tl, "model", self.model)

    def thread_error(self) -> str:
        return getattr(self._tl, "error", "")

    @property
    def last_error(self) -> str:
        return self.thread_error()

    @property
    def consec_errors(self) -> int:
        return min(m.consec_errors for m in self.members)

    @property
    def calls(self) -> int:
        return sum(m.calls for m in self.members)

    def check(self) -> str | None:
        errs, ok = [], []
        for m in self.members:
            e = m.check()
            (errs if e else ok).append(e or m)
        for e in errs:
            log(f"   ! {e}: left out of the pool")
        self.members = ok or self.members
        return None if ok else " / ".join(errs)

    def complete_json(self, system, user, schema, *, task, max_items=None):
        tried, err = [], ""
        while True:
            with self._lock:
                cands = [m for m in self.members if m not in tried and not m.circuit_open()]
                if not cands:
                    break
                m = min(cands, key=lambda x: self._busy[id(x)] / x.max_concurrency)
                self._busy[id(m)] += 1
            try:
                d = m.complete_json(system, user, schema, task=task, max_items=max_items)
            finally:
                with self._lock:
                    self._busy[id(m)] -= 1
            if d is not None:
                self._tl.model, self._tl.error = m.model or m.name, ""
                return d
            err = m.thread_error()
            if not err:  # the model answered, but not valid JSON: another provider may do better
                err = "invalid answer"
            tried.append(m)
        self._tl.error = err or "every provider of the pool is unavailable (circuit open)"
        return None

    def stats(self) -> dict:
        return _stats_sum(self.members, self.label)


class Fallback:
    """Fallback chain: the first backend, then the next ones when it stops answering (e.g. pool -> claude ->
    ollama, or the default claude -> ollama).

    We switch for good as soon as the active backend returns a hard error (quota used up, not logged in, circuit
    open...) or fails 3 times in a row. The current call is replayed on the next backend, so no work is lost,
    and each finding keeps the name of the backend that actually produced it.
    """

    def __init__(self, chain: list):
        self.chain = chain
        self.i = 0
        self.switches: list[dict] = []
        self._lock = threading.Lock()
        self._tl = threading.local()

    @property
    def primary(self):
        return self.chain[0]

    @property
    def active(self):
        return self.chain[self.i]

    # --- same interface as a Backend
    @property
    def name(self) -> str:
        return self.active.name

    @property
    def model(self) -> str:
        return self.active.model

    @property
    def remote(self) -> bool:
        return self.active.remote

    @property
    def max_concurrency(self) -> int:
        return getattr(self.active, "max_concurrency", 1)

    @property
    def switch(self) -> dict | None:
        """First switch (shown in the report header), with the whole path if there were several."""
        if not self.switches:
            return None
        first = dict(self.switches[0])
        first["to"] = self.active.label
        return first

    @property
    def label(self) -> str:
        if self.switches:
            return " -> ".join(b.label for b in self.chain[:self.i + 1])
        return self.active.label

    def enabled(self) -> bool:
        return True

    def source_label(self) -> str:
        return getattr(self._tl, "src", self.active.source_label())

    def available(self) -> bool:
        return any(b.available() for b in self.chain[self.i:])

    @property
    def num_ctx(self) -> int:
        return getattr(self.active, "num_ctx", 0) or 0

    def _switch(self, frm, reason: str) -> bool:
        """Move to the next usable backend after `frm`. False if there is none."""
        with self._lock:
            if self.active is not frm:  # another thread already switched
                return True
            for j in range(self.i + 1, len(self.chain)):
                nxt = self.chain[j]
                err = nxt.check() if hasattr(nxt, "check") else None
                if err:
                    log(f"   ! fallback {nxt.label} not usable: {err[:120]}")
                    continue
                self.switches.append({"from": frm.label, "to": nxt.label, "reason": reason[:200],
                                      "time": time.strftime("%H:%M"), "calls_before": frm.calls})
                log(f"   Switching to fallback: {frm.label} -> {nxt.label} ({reason[:120]})")
                self.i = j
                return True
            return False

    def check(self) -> str | None:
        errs = []
        for b in self.chain:
            err = b.check() if hasattr(b, "check") else None
            if not err:
                if b is not self.chain[0]:
                    self.switches.append({"from": self.chain[0].label, "to": b.label, "reason": errs[0][:200],
                                          "time": time.strftime("%H:%M"), "calls_before": 0})
                    log(f"   Using fallback {b.label} ({errs[0][:120]})")
                self.i = self.chain.index(b)
                return None
            errs.append(err)
        return " / fallback: ".join(errs)

    def complete_json(self, system, user, schema, *, task, max_items=None):
        while True:
            cur = self.active
            d = cur.complete_json(system, user, schema, task=task, max_items=max_items)
            if d is not None:
                self._tl.src = cur.source_label()
                return d
            err = cur.thread_error() if hasattr(cur, "thread_error") else cur.last_error
            if not (_HARD_ERROR.search(err or "") or cur.consec_errors >= 3):
                return None
            if self.i >= len(self.chain) - 1 or not self._switch(cur, err or "repeated failures"):
                return None

    def stats(self) -> dict:
        used = [b for b in self.chain if b.calls or getattr(b, "cache_hits", 0) or b is self.active]
        st = _stats_sum(used, self.label, self.switch)
        return st


def load_dotenv(path: Path) -> list[str]:
    """KEY=VALUE lines of a .env file into os.environ (variables already set win). Returns the names loaded."""
    loaded = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return loaded
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip().removeprefix("export ").strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v
            loaded.append(k)
    return loaded


def _single(name: str, cfg: dict, run_dir: Path, cache_dir: Path):
    common = {"retries": cfg.get("retries", 2)}
    if name == "ollama":
        from .ollama import Ollama
        return Ollama(cfg.get("ollama", {}) | common, run_dir, cache_dir)
    if name == "claude":
        from .claude_cli import ClaudeCLI
        return ClaudeCLI(cfg.get("claude", {}) | common, run_dir, cache_dir)
    providers = cfg.get("providers", {})
    if name == "pool":
        from .openai_compat import OpenAICompat
        members = [OpenAICompat(n, p | common, run_dir, cache_dir) for n, p in providers.items()
                   if p.get("pool", True)]
        members = [m for m in members if not m.configured()]  # no key: left out
        if not members:
            log("   ! pool: no provider has its URL and key set (see .env.example)")
            return Backend({}, run_dir, cache_dir)
        return Pool(members)
    if name in providers:
        from .openai_compat import OpenAICompat
        return OpenAICompat(name, providers[name] | common, run_dir, cache_dir)
    if name not in ("none", ""):
        log(f"   ! unknown backend {name!r} (ollama, claude, pool, none or a [providers.*] name)")
    return Backend({}, run_dir, cache_dir)


def backend_names(cfg: dict) -> list[str]:
    return ["claude", "ollama", "pool", "none", *cfg.get("providers", {})]


def get_backend(cfg: dict, run_dir: Path, cache_dir: Path):
    names = [str(cfg.get("backend", "ollama"))]
    if names[0] in ("none", ""):  # tools only: no fallback either
        return Backend({}, run_dir, cache_dir)
    fb = cfg.get("fallback", "") or ""
    names += [x.strip() for x in (fb if isinstance(fb, list) else str(fb).split(",")) if x.strip()]
    names = list(dict.fromkeys(n for n in names if n != "none")) or ["none"]
    chain = [b for b in (_single(n, cfg, run_dir, cache_dir) for n in names) if b.enabled()]
    if not chain:
        return Backend({}, run_dir, cache_dir)
    return chain[0] if len(chain) == 1 else Fallback(chain)
