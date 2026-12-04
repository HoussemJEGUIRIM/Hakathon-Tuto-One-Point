"""Claude backend through Claude Code in non-interactive mode (`claude -p`), using the user's subscription.

Options checked in `claude --help` (Claude Code 2.1.x):
--print, --output-format json, --json-schema, --system-prompt, --model, --tools "" (no tools),
--no-session-persistence. Each call is a short isolated task run in an empty folder,
so the model only sees the excerpt given in the prompt.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from ..tools_ext import which
from . import Backend, LLMError


class ClaudeCLI(Backend):
    name = "claude"
    remote = True

    def __init__(self, cfg, run_dir, cache_dir):
        super().__init__(cfg, run_dir, cache_dir)
        self.model = cfg.get("model", "sonnet")
        self.timeout = int(cfg.get("timeout", 300))
        self.exe = which("claude")
        self.use_schema = bool(cfg.get("json_schema", True))
        self._tmp = tempfile.mkdtemp(prefix="audit-claude-")
        self.via_cmd = bool(self.exe and self.exe.lower().endswith((".cmd", ".bat")))

    def check(self) -> str | None:
        if not self.exe:
            return "claude command not found. Install Claude Code and log in (run claude, then /login)."
        return None

    def _raw(self, system, user, schema):
        cmd = [self.exe, "-p", "--output-format", "json", "--model", self.model, "--tools", "",
               "--no-session-persistence"]
        effort = str(self.cfg.get("effort") or "").strip()
        if effort:  # low | medium | high | xhigh | max (Claude Code reasoning effort)
            cmd += ["--effort", effort]
        if self.via_cmd:
            # Windows + claude.cmd: cmd.exe mangles the JSON quotes, so the schema goes through a file.
            sp = Path(self._tmp) / "system.txt"
            sp.write_text(system, encoding="utf-8")
            cmd += ["--system-prompt-file", str(sp)]
            self.use_schema = False
        else:
            cmd += ["--system-prompt", system]
        if self.use_schema:
            cmd += ["--json-schema", json.dumps(schema, ensure_ascii=False)]
        try:
            r = subprocess.run(cmd, input=user, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=self.timeout, cwd=self._tmp)
        except subprocess.TimeoutExpired:
            raise LLMError("timed out")
        except OSError as e:
            raise LLMError(str(e))
        out = r.stdout.strip()
        if r.returncode != 0 and not out:
            err = (r.stderr or "").strip()[:300]
            if self.use_schema and "json-schema" in err:
                self.use_schema = False
                return self._raw(system, user, schema)
            raise LLMError(f"exit code {r.returncode}: {err}")
        try:
            env = json.loads(out)
        except json.JSONDecodeError:
            return out
        us = env.get("usage") or {}
        self.last_usage = {
            # Claude Code adds its own system context: count everything sent to the model
            "in": int(us.get("input_tokens") or 0) + int(us.get("cache_creation_input_tokens") or 0)
                  + int(us.get("cache_read_input_tokens") or 0),
            "out": int(us.get("output_tokens") or 0),
            "cost_usd": float(env.get("total_cost_usd") or 0.0),
        }
        if env.get("is_error"):
            raise LLMError(str(env.get("result") or env.get("subtype") or "error")[:300])
        so = env.get("structured_output")
        if so is not None:
            return json.dumps(so, ensure_ascii=False)
        return str(env.get("result", ""))
