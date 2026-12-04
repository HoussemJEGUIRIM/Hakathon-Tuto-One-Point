"""Entry point: python -m audit <folder or git URL> [options]

Steps: explorer, tools, model auditors, verifier, fixer, reporter.
A report is written as soon as the tools are done, so there is output even if the model fails.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None

from . import coverage, footprint, good_practices, proof, report, threat, tools_ext, zones
from .agents import auditor, explorer, variants, verifier
from .findings import AXIS_LABEL, dedupe
from .inventory import build_inventory
from .llm import backend_names, get_backend, load_dotenv
from .rules import a11y, ecoindex, green, security
from .util import log, setup_console

ROOT = Path(__file__).resolve().parent.parent


def _mini_toml(text: str) -> dict:
    """Minimal TOML reader (sections, strings, numbers, booleans, lists) for Python < 3.11 (e.g. Ubuntu 22.04)."""
    cfg: dict = {}
    cur = cfg
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and "]" in line:
            cur = cfg
            for part in line[1:line.index("]")].strip().split("."):  # [providers.meta] -> nested tables
                cur = cur.setdefault(part.strip(), {})
            continue
        if "=" not in line:
            continue
        key, val = (s.strip() for s in line.split("=", 1))
        # drop an end-of-line comment that is outside quotes
        out, quote = "", ""
        for ch in val:
            if ch in "\"'" and (not quote or quote == ch):
                quote = "" if quote else ch
            if ch == "#" and not quote:
                break
            out += ch
        cur[key] = _mini_value(out.strip())
    return cfg


def _mini_value(val: str):
    import ast
    if val.startswith("{") and val.endswith("}"):  # inline table: { a = "x", b = 1 }
        d = {}
        for pair in re.findall(r'([\w-]+)\s*=\s*("[^"]*"|\'[^\']*\'|[^,}]+)', val[1:-1]):
            d[pair[0]] = _mini_value(pair[1].strip())
        return d
    val = re.sub(r"\btrue\b", "True", re.sub(r"\bfalse\b", "False", val))
    try:
        return ast.literal_eval(val)
    except (ValueError, SyntaxError):
        return val.strip("\"'")


def load_config(path: Path) -> dict:
    if not path.exists():
        return {}
    if tomllib:
        with open(path, "rb") as f:
            return tomllib.load(f)
    return _mini_toml(path.read_text(encoding="utf-8"))


def git(args: list[str], cwd: Path) -> str:
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def resolve_target(target: str) -> Path:
    if re.match(r"^(https?://|git@)", target):
        name = re.sub(r"\.git$", "", target.rstrip("/").split("/")[-1])
        dest = ROOT / "targets" / name
        if not dest.exists():
            log(f"Cloning {target}")
            r = subprocess.run(["git", "clone", "--depth", "200", target, str(dest)])
            if r.returncode != 0:
                sys.exit("git clone failed.")
        return dest
    p = Path(target).expanduser().resolve()
    if not p.is_dir():
        sys.exit(f"Folder not found: {p}")
    return p


def github_base(repo: Path) -> str | None:
    url = git(["remote", "get-url", "origin"], repo)
    sha = git(["rev-parse", "HEAD"], repo)
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(\.git)?$", url)
    if m and sha:
        prefix = git(["rev-parse", "--show-prefix"], repo).strip("/")  # target may be a subfolder of a repo
        return f"https://github.com/{m.group(1)}/{m.group(2)}/blob/{sha}" + (f"/{prefix}" if prefix else "")
    return None


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(prog="python -m audit", description="Prisme: accessibility, security and green IT audit of a code repo.")
    ap.add_argument("target", help="local folder or git URL of the repo to audit")
    ap.add_argument("--backend", help="backend for the model agents: claude, ollama, none, pool (every "
                                      "OpenAI-compatible provider with a key, in parallel) or a provider name "
                                      "from config.toml (mammouth, proxy, meta)")
    ap.add_argument("--model", help="model (e.g. qwen3.5:4b, sonnet, opus, muse-spark-1.3)")
    ap.add_argument("--fallback", help="fallback chain if the backend stops answering, comma-separated "
                                       "(e.g. claude,ollama; none to turn it off; default from config.toml)")
    ap.add_argument("--workers", type=int, help="model calls in parallel for the auditors (default: what the "
                                                "backend allows, 1 for claude and ollama)")
    ap.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"],
                    help="Claude reasoning effort (claude backend only)")
    ap.add_argument("--axes", help="comma-separated axes (accessibility,security,green)")
    ap.add_argument("--max-tasks", type=int, help="maximum number of auditor calls")
    ap.add_argument("--budget", type=float, help="time budget for the auditors, in minutes")
    ap.add_argument("--deadline", help="local time (HH:MM) by which the report must be final; the model "
                                       "steps stop in time and the report is marked partial")
    ap.add_argument("--report-every", type=float, help="rewrite the partial report every N minutes (default 5)")
    ap.add_argument("--no-explorer", action="store_true", help="turn off the explorer agent")
    ap.add_argument("--no-verify", action="store_true", help="turn off the model second opinion (anchoring still runs)")
    ap.add_argument("--no-fix", action="store_true", help="turn off the fixer agent")
    ap.add_argument("--out", default=str(ROOT / "reports"), help="reports folder")
    ap.add_argument("--name", help="report name (default: name of the audited folder)")
    ap.add_argument("--config", default=str(ROOT / "config.toml"))
    a = ap.parse_args(argv)

    cfg = load_config(Path(a.config))
    load_dotenv(ROOT / ".env")  # provider keys (MAMMOUTH_API_KEY...); variables already set win
    if a.backend:
        if a.backend not in backend_names(cfg):
            ap.error(f"--backend: choose among {', '.join(backend_names(cfg))}")
        cfg["backend"] = a.backend
    if a.model:
        b = cfg.get("backend", "ollama")
        (cfg.setdefault("providers", {}).setdefault(b, {}) if b in cfg.get("providers", {})
         else cfg.setdefault(b, {}))["model"] = a.model
    if a.fallback:
        cfg["fallback"] = "" if a.fallback == "none" else a.fallback
    if a.effort:
        cfg.setdefault("claude", {})["effort"] = a.effort
    ag = cfg.setdefault("agents", {})
    if a.axes:
        ag["axes"] = [x.strip() for x in a.axes.split(",")]
    if a.max_tasks is not None:
        ag["max_tasks"] = a.max_tasks
    if a.budget is not None:
        ag["budget_minutes"] = a.budget
    if a.deadline:
        ag["deadline"] = a.deadline
    if a.report_every is not None:
        ag["report_every_minutes"] = a.report_every
    if ag.get("deadline"):
        ag["deadline_ts"] = deadline_ts(str(ag["deadline"]))
    if a.workers:
        ag["workers"] = a.workers
    if a.no_explorer:
        ag["explorer"] = False
    if a.no_verify:
        ag["verify_with_llm"] = False
    if a.no_fix:
        ag["fix_max"] = 0
    ag.setdefault("trusted_verifiers", cfg.get("review", {}).get("trusted_verifiers", ["claude"]))
    axes = ag.get("axes", ["accessibility", "security", "green"])
    unknown = [x for x in axes if x not in AXIS_LABEL]
    if unknown:
        ap.error(f"unknown axis {', '.join(unknown)} (expected: {', '.join(AXIS_LABEL)})")

    repo = resolve_target(a.target)
    name = a.name or repo.name
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(a.out) / name
    run_dir = Path(os.environ.get("PRISME_RUNS_DIR") or ROOT / "runs") / name / stamp  # prompt logs
    t0 = time.time()
    gpu = footprint.GpuSampler().start()  # samples GPU power during the whole audit (NVIDIA only)

    meta = {
        "repo": name, "date": report.now(), "commit": git(["rev-parse", "--short", "HEAD"], repo) or "not a git repo",
        "base_link": github_base(repo), "log": f"runs/{name}/{stamp}/prompts.jsonl", "axes": axes,
    }

    log(f"== Auditing {repo}")
    log("1/6 Inventory")
    inv = build_inventory(repo, cfg.get("inventory", {}).get("ignore"))
    s = inv.summary()
    mb = s["bytes"] / 1024 / 1024
    log(f"   {s['files']} files, {mb:.1f} MB, kinds: " + ", ".join(f"{k}={v['files']}" for k, v in sorted(s["by_kind"].items())))

    llm = get_backend(cfg, run_dir, ROOT / ".cache" / "llm")
    if llm.enabled():
        err = llm.check() if hasattr(llm, "check") else None
        if err:
            log(f"   ! {err}")
            log("   ! Carrying on with the tools only (the report is still produced).")
            llm = get_backend({"backend": "none"}, run_dir, ROOT / ".cache" / "llm")
    meta["engine"] = llm.label if llm.enabled() else "tools only"

    log("2/6 Deterministic tools")
    found = []
    if "accessibility" in axes:
        found += a11y.run(inv)
    if "security" in axes:
        found += security.run(inv)
    if "green" in axes:
        found += green.run(inv)
        pages, eco = ecoindex.run(inv)
        found += eco
        meta["ecoindex"] = pages
        if pages:
            log("   Estimated EcoIndex: " + ", ".join(f"{p['page']} {p['grade']} ({p['score']})" for p in pages[:6]))
    n_rules = len(found)
    ext, status = tools_ext.run_all(inv, cfg)
    found += [f for f in ext if f.axis in axes]
    found = dedupe(found)
    found, zst = zones.apply(found)  # test code: dropped, or lowered one level and grouped
    tm = threat.model(inv)
    adj = threat.adjust(found, tm)
    meta["threat_model"] = tm | {"adjusted": adj, "text": threat.summary(tm, adj)}
    meta["tools"] = {"built-in rules": f"{n_rules} finding(s)"} | status
    log(f"   {len(found)} findings after deduplication"
        + (f" ({zst['test_findings_dropped']} dropped and {zst['test_findings_grouped']} grouped in "
           f"{zst['test_files']} test files)" if zst["test_files"] else ""))
    meta["coverage"] = coverage.compute(inv, {}, meta["tools"], axes, zst)
    meta["good_practices"] = [p for p in good_practices.detect(inv) if p["axis"] in axes]
    write(found, meta, out_dir, llm, t0, stage="tools", gpu=gpu, cfg=cfg)

    if llm.enabled():
        llm_found: list = []  # filled as the auditors go, so a partial report can use it

        def partial(reason: str) -> None:
            """Report with the tool findings plus the model findings so far (anchored, not yet reviewed)."""
            pending = [replace(f, status="to_confirm", confidence="low",
                               detail=(f.detail + " Not reviewed yet (partial report).").strip())
                       for f in llm_found if f.status == "kept" and verifier.anchor(replace(f), inv)]
            pmeta = dict(meta, partial=reason, coverage=coverage.compute(inv, auditor.COVERAGE, meta["tools"], axes, zst))
            write(dedupe(found + pending), pmeta, out_dir, llm, t0, stage="partial", gpu=gpu, cfg=cfg)

        try:
            ts = ag.get("deadline_ts")
            reserve = float(ag.get("deadline_reserve_minutes", 4)) * 60
            if ts and time.time() > ts - 2 * reserve:
                log("3/6 Explorer agent skipped: the deadline is close (deterministic priorities)")
                ag["explorer"] = False
            elif not ag.get("explorer", True):
                log("3/6 Explorer agent off (deterministic priorities)")
            else:
                log(f"3/6 Explorer agent ({llm.label})")
            expl = explorer.Explorer(inv, llm, int(ag.get("explorer_steps", 5))).run() if ag.get("explorer", True) \
                else {"priority_files": explorer.deterministic_priority(inv), "source": "deterministic"}
            meta["summary"] = expl.get("summary", "")
            meta["exploration"] = expl
            log("4/6 Auditor agents")
            auditor.run(inv, llm, expl["priority_files"], axes, found, ag, sink=llm_found,
                        on_progress=lambda: partial("audit still running"))
            if not auditor.COVERAGE.get("stopped", "").startswith(("deadline", "time")):
                llm_found.extend(auditor.wide_angle(inv, llm, axes, found, ag))
            log(f"   {len(llm_found)} findings proposed by the agents")
            log("5/6 Verifier and fixer")
            verifier.verify(llm_found, inv, llm, ag)
            verifier.review_tool_secrets(found, inv, llm, ag)
            if ag.get("variants", True):  # same code elsewhere as a confirmed model finding
                var, _ = variants.hunt(found + llm_found, inv, ag)
                if var:
                    verifier.verify(var, inv, llm, ag)
                    llm_found.extend(var)
                    meta["variants"] = {"candidates": len(var), "kept": sum(1 for v in var if v.status == "kept")}
            everything = found + llm_found
            merged = dedupe([f for f in everything if f.status != "rejected"]) + [f for f in everything if f.status == "rejected"]
            more = threat.adjust(merged, tm)
            adj = {k: adj[k] + more[k] for k in adj}
            meta["threat_model"] = tm | {"adjusted": adj, "text": threat.summary(tm, adj)}
            verifier.add_fixes(merged, inv, llm, ag)
            meta["patches"] = proof.prove(merged, inv, deadline_ts=ag.get("deadline_ts"))
            found = merged
            meta["coverage"] = coverage.compute(inv, auditor.COVERAGE, meta["tools"], axes, zst)
            stop = auditor.COVERAGE.get("stopped", "")
            unreviewed = sum(1 for f in llm_found if f.detail.endswith("Not reviewed: deadline reached."))
            if stop.startswith("deadline"):
                meta["partial"] = f"{stop}: {auditor.COVERAGE.get('tasks_done', 0)} of " \
                                  f"{auditor.COVERAGE.get('tasks_possible', 0)} chunks were read by the model"
            elif unreviewed:
                meta["partial"] = f"deadline {ag.get('deadline')}: {unreviewed} model finding(s) had no second opinion"
        except KeyboardInterrupt:
            log("   ! Interrupted (Ctrl+C): writing the partial report. Run the same command again to resume: "
                "answers already received come from the cache.")
            gpu.stop()
            partial("interrupted with Ctrl+C")
            if any(t.name.startswith("auditor") for t in threading.enumerate()):
                os._exit(130)  # do not wait for the model calls still in flight
            return 130
    else:
        log("3-5/6 Model agents off (backend none or unavailable)")

    log("6/6 Report")
    gpu.stop()
    res = write(found, meta, out_dir, llm, t0, stage="final", gpu=gpu, cfg=cfg)
    log(f"== Done in {time.time() - t0:.0f} s: {res['kept']} findings kept, "
        f"{res['to_confirm']} to confirm, {res['rejected']} rejected")
    log(f"   Report: {out_dir / 'REPORT.md'}")
    e = res.get("footprint") or {}
    if e:
        log(f"   Audit footprint: {footprint.fmt_wh(e['total_wh'])}, {e['gco2e']:.2f} g CO2e, "
            f"{e['llm_calls']} model call(s); {e['findings_without_llm']}/{e['findings_total']} findings found without the model")
    try:
        report.write_index(out_dir.parent)
    except OSError:
        pass
    return 0


def deadline_ts(hhmm: str) -> float:
    """Timestamp of today's HH:MM (local time)."""
    m = re.fullmatch(r"(\d{1,2})[:hH](\d{2})", hhmm.strip())
    if not m:
        sys.exit(f"--deadline: expected HH:MM, got {hhmm!r}")
    now = datetime.now()
    ts = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0).timestamp()
    if ts <= now.timestamp():
        sys.exit(f"--deadline {hhmm} is already past.")
    return ts


def write(found, meta, out_dir, llm, t0, stage, gpu, cfg):
    meta = dict(meta)
    meta["step"] = stage
    meta["duration_s"] = round(time.time() - t0, 1)
    if llm.enabled():
        meta["llm"] = llm.stats()
        meta["engine"] = llm.label
        if getattr(llm, "switch", None):
            meta["switch"] = llm.switch
    kept = [f for f in found if f.status == "kept"]
    meta["footprint"] = footprint.compute(
        duration_s=time.time() - t0, llm_stats=meta.get("llm"), backend=llm.name if llm.enabled() else "none",
        gpu=gpu, cfg=cfg.get("footprint", {}), n_total=len(kept),
        n_tools=sum(1 for f in kept if not f.source.startswith("llm")))
    res = report.write_all(found, meta, out_dir)
    res["footprint"] = meta["footprint"]
    (out_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return res


if __name__ == "__main__":
    sys.exit(main())
