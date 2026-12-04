"""Explorer agent: walks the repo with tools (list_dir, read_file, grep), then sets priorities.

A bounded agent loop: the model picks the next action, our code runs it (read-only, confined to the repo)
and sends back the result. If no model is available, or it gets lost, a deterministic ordering is used.
"""
from __future__ import annotations

import re
from pathlib import Path

from .. import prompts
from ..inventory import Inventory
from ..util import log, redact_text

ENTRY_HINTS = re.compile(
    r"(^|/)(index|app|main|server|routes?|router|api|views?|pages?|controllers?|handlers?|login|auth|admin|"
    r"user|account|db|database|models?|config|settings|contact|form|checkout|payment|upload)[\w.-]*$", re.I)
KIND_WEIGHT = {"markup": 3, "jsx": 3, "script": 3, "python": 3, "backend": 3, "config": 2, "style": 1}


def deterministic_priority(inv: Inventory) -> list[str]:
    scored = []
    for f in inv.files:
        if f.kind not in KIND_WEIGHT or f.minified or not f.text():
            continue
        s = KIND_WEIGHT[f.kind]
        if ENTRY_HINTS.search(f.path):
            s += 3
        if f.path.count("/") <= 1:
            s += 1
        if re.search(r"(test|spec|mock|fixture|example|sample|docs?)/|\.(test|spec)\.", f.path, re.I):
            s -= 3
        if f.size > 200_000:
            s -= 2
        scored.append((-s, f.path))
    return [p for _, p in sorted(scored)]


class Explorer:
    def __init__(self, inv: Inventory, llm, max_steps: int = 5):
        self.inv = inv
        self.llm = llm
        self.max_steps = max_steps

    # --- read-only tools, confined to the repo
    def _safe(self, arg: str) -> Path | None:
        p = (self.inv.root / arg.strip().lstrip("/\\")).resolve()
        try:
            p.relative_to(self.inv.root)
        except ValueError:
            return None
        return p

    def list_dir(self, arg: str) -> str:
        p = self._safe(arg or ".")
        if not p or not p.is_dir():
            return "Dossier introuvable."
        prefix = p.relative_to(self.inv.root).as_posix()
        prefix = "" if prefix == "." else prefix + "/"
        entries = sorted({f.path[len(prefix):].split("/")[0] + ("/" if "/" in f.path[len(prefix):] else "")
                          for f in self.inv.files if f.path.startswith(prefix)})
        return "\n".join(entries[:60]) or "(vide)"

    def read_file(self, arg: str) -> str:
        fi = self.inv.get(arg.strip().lstrip("/"))
        if not fi or not fi.is_text:
            return "File not found or binary."
        return redact_text("\n".join(fi.lines()[:60]))[:2500]

    def grep(self, arg: str) -> str:
        word = arg.strip()[:60]
        if not word:
            return "Empty keyword."
        hits = []
        for f in self.inv.files:
            if not f.is_text or f.minified:
                continue
            for n, l in enumerate(f.lines(), 1):
                if word.lower() in l.lower():
                    hits.append(f"{f.path}:{n}: {l.strip()[:120]}")
                    break
            if len(hits) >= 25:
                break
        return redact_text("\n".join(hits)) or "No results."

    def run(self) -> dict:
        prio = deterministic_priority(self.inv)
        result = {"summary": "", "technologies": [], "priority_files": prio[:15], "risk_areas": [],
                  "steps": [], "source": "deterministic"}
        if not self.llm.enabled():
            return result
        summary = self.inv.summary()
        ctx = (f"The repo has {summary['files']} files. Manifests: {', '.join(summary['manifests']) or 'none'}.\n"
               f"Tree (excerpt):\n{self.inv.tree(80)}")
        history = []
        for step in range(1, self.max_steps + 1):
            hist = "\n\n".join(history[-4:])
            user = f"{ctx}\n\nPrevious observations:\n{hist or '(none)'}\n\nStep {step}/{self.max_steps}: which action?"
            d = self.llm.complete_json(prompts.SYSTEM_EXPLORE, user, prompts.EXPLORE_STEP_SCHEMA, task=f"explorer/step-{step}")
            if not d or d["action"] == "done":
                break
            obs = getattr(self, d["action"])(d.get("argument", ""))
            log(f"      step {step}: {d['action']}({d.get('argument', '')[:50]})")
            result["steps"].append({"action": d["action"], "argument": d.get("argument", ""), "goal": d.get("goal", "")})
            history.append(f"> {d['action']}({d.get('argument', '')})\n{obs[:1500]}")
        user = (f"{ctx}\n\nObservations:\n" + "\n\n".join(history[-5:]) +
                "\n\nSummarise the project in 3 to 5 sentences (what it does, its technology, its entry points) without describing "
                "what is left to review, then list the files to audit first (exact paths from the tree).")
        final = self.llm.complete_json(prompts.SYSTEM_EXPLORE, user, prompts.EXPLORE_FINAL_SCHEMA, task="explorer/summary")
        if final:
            known = {f.path for f in self.inv.files}
            llm_prio = [p.strip().lstrip("./") for p in final.get("priority_files", []) if p.strip().lstrip("./") in known]
            result.update({k: final[k] for k in ("summary", "technologies", "risk_areas")})
            result["priority_files"] = llm_prio + [p for p in prio if p not in llm_prio]
            result["source"] = f"agent ({self.llm.label})"
        return result
