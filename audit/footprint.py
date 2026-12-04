"""Footprint of the audit itself: an eco-design tool should measure what it uses.

MEASURED: duration, model calls, tokens (reported by Ollama or Claude Code), NVIDIA GPU power
(nvidia-smi, one sample per second) for the whole audit.
ESTIMATED (assumptions shown in the report, set in config.toml): power of the rest of the machine,
energy of a call to a remote model, carbon intensity of electricity.
"""
from __future__ import annotations

import shutil
import subprocess
import threading
import time

DEFAULTS = {
    # Average power of the rest of the PC (CPU, RAM, screen...) during the audit; the NVIDIA GPU is measured apart.
    "machine_watts": 35.0,
    # ADEME Base Empreinte, "Electricite 2025, mix moyen, consommation", 2022-2025 average, upstream included.
    "grid_gco2_kwh": 46.1,
    "grid_source": "ADEME Base Empreinte, France electricity 2025, average consumption mix",
    # No remote model provider publishes a per-call figure for its coding models.
    # Best public order of magnitude: median Gemini text prompt measured by Google (May 2025, published
    # 2025-08-21), idle machines, CPU/RAM and cooling included. Our calls are longer than the median,
    # so this is probably an underestimate.
    "cloud_wh_per_call": 0.24,
    "cloud_gco2_per_call": 0.03,
    "cloud_source": "median Gemini Apps prompt, Google, Aug 2025 (no figure published for Claude)",
}


class GpuSampler:
    """Samples NVIDIA GPU power in the background (when nvidia-smi is available)."""

    def __init__(self, period: float = 1.0):
        self.exe = shutil.which("nvidia-smi")
        self.period = period
        self.samples: list[float] = []
        self.name = ""
        self._stop = threading.Event()
        self._t: threading.Thread | None = None
        self._t0 = self._t1 = 0.0

    def _read(self) -> float | None:
        try:
            r = subprocess.run([self.exe, "--query-gpu=power.draw,name", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=5)
            first = r.stdout.strip().splitlines()[0]
            watts, name = [x.strip() for x in first.split(",", 1)]
            self.name = name
            return float(watts)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            return None

    def start(self) -> "GpuSampler":
        if not self.exe or self._read() is None:
            self.exe = None
            return self
        self._t0 = time.time()

        def loop():
            while not self._stop.wait(self.period):
                w = self._read()
                if w is not None:
                    self.samples.append(w)

        self._t = threading.Thread(target=loop, daemon=True)
        self._t.start()
        return self

    def stop(self) -> None:
        self._t1 = time.time()
        if self._t:
            self._stop.set()
            self._t.join(timeout=3)

    @property
    def available(self) -> bool:
        return bool(self.exe and self.samples)

    def wh(self) -> float:
        if not self.samples:
            return 0.0
        mean = sum(self.samples) / len(self.samples)
        return mean * max(0.0, (self._t1 or time.time()) - self._t0) / 3600


def compute(*, duration_s: float, llm_stats: dict | None, backend: str, gpu: GpuSampler, cfg: dict,
            n_total: int, n_tools: int) -> dict:
    c = {**DEFAULTS, **(cfg or {})}
    st = llm_stats or {}
    calls = int(st.get("calls", 0))
    local_cpu_wh = float(c["machine_watts"]) * duration_s / 3600
    gpu_wh = gpu.wh() if gpu.available else 0.0
    local_wh = local_cpu_wh + gpu_wh
    cloud_calls = int(st.get("remote_calls", calls if backend == "claude" else 0))
    cloud = cloud_calls > 0 or backend == "claude"
    cloud_wh = cloud_calls * float(c["cloud_wh_per_call"])
    total_wh = local_wh + cloud_wh
    gco2 = local_wh / 1000 * float(c["grid_gco2_kwh"]) + cloud_calls * float(c["cloud_gco2_per_call"])
    return {
        "duration_s": round(duration_s, 1),
        "llm_calls": calls,
        "calls_cached": int(st.get("cache", 0)),
        "tokens_in": int(st.get("tokens_in", 0)),
        "tokens_out": int(st.get("tokens_out", 0)),
        "tokens_cached": int(st.get("tokens_cached", 0)),
        "api_cost_usd": st.get("api_cost_usd", 0.0),
        "gpu": gpu.name if gpu.available else "",
        "gpu_samples": len(gpu.samples),
        "gpu_avg_watts": round(sum(gpu.samples) / len(gpu.samples), 1) if gpu.samples else None,
        "gpu_wh": round(gpu_wh, 3) if gpu.available else None,
        "machine_wh": round(local_cpu_wh, 3),
        "remote_wh": round(cloud_wh, 3) if cloud else None,
        "total_wh": round(total_wh, 3),
        "gco2e": round(gco2, 3),
        "led_10w_minutes": round(total_wh / 10 * 60, 1),
        "wh_per_finding": round(total_wh / n_total, 4) if n_total else None,
        "findings_without_llm": n_tools,
        "findings_total": n_total,
        "assumptions": {
            "machine_watts": c["machine_watts"],
            "grid_gco2_kwh": c["grid_gco2_kwh"], "grid_source": c["grid_source"],
            **({"remote_wh_per_call": c["cloud_wh_per_call"], "remote_gco2_per_call": c["cloud_gco2_per_call"],
                "remote_source": c["cloud_source"]} if cloud else {}),
        },
    }


def fmt_wh(wh: float) -> str:
    return f"{wh * 1000:.0f} mWh" if wh < 1 else f"{wh:.2f} Wh"


def markdown(e: dict) -> list[str]:
    """"Footprint of this audit" section of the report."""
    L = []
    w = L.append
    no_llm = e["findings_without_llm"]
    tot = e["findings_total"] or 1
    a = e["assumptions"]
    w(f"This audit used about **{fmt_wh(e['total_wh'])}** and **{e['gco2e']:.2f} g CO2e**, "
      f"the same as a 10 W LED bulb for {e['led_10w_minutes']:.1f} minutes. "
      f"**{no_llm} of {e['findings_total']} findings ({100 * no_llm / tot:.0f}%)** came from deterministic rules "
      "and tools without any model call; the model only handles what the rules cannot see.")
    w("")
    w("| Measure | Value | Note |")
    w("|---|---:|---|")
    w(f"| Duration | {e['duration_s']:.0f} s | measured |")
    w(f"| Model calls | {e['llm_calls']} | measured; {e['calls_cached']} served from the cache |")
    if e["tokens_in"] or e["tokens_out"]:
        w(f"| Tokens sent / generated | {e['tokens_in']:,} / {e['tokens_out']:,} | reported by the backend |")
    if e["tokens_cached"]:
        w(f"| Tokens saved by the cache | {e['tokens_cached']:,} | calls already made in a previous audit |")
    if e["gpu_wh"] is not None:
        w(f"| GPU energy ({e['gpu']}) | {fmt_wh(e['gpu_wh'])} | **measured** (nvidia-smi, "
          f"{e['gpu_samples']} samples, {e['gpu_avg_watts']} W average) |")
    else:
        w("| GPU energy | not measured | no nvidia-smi: included in the machine estimate |")
    w(f"| Rest of the machine | {fmt_wh(e['machine_wh'])} | estimated: {a['machine_watts']:.0f} W x duration |")
    if e["remote_wh"] is not None:
        w(f"| Model server side | {fmt_wh(e['remote_wh'])} | estimated: "
          f"{a['remote_wh_per_call']} Wh per call ({a['remote_source']}) |")
    if e.get("api_cost_usd"):
        w(f"| Equivalent API price | ${e['api_cost_usd']:.2f} | reported by Claude Code (covered here by the subscription) |")
    if e["wh_per_finding"]:
        w(f"| Energy per finding | {fmt_wh(e['wh_per_finding'])} | total / findings kept |")
    w(f"| Carbon | {e['gco2e']:.2f} g CO2e | {a['grid_gco2_kwh']} g/kWh ({a['grid_source']})"
      + (f"; {a['remote_gco2_per_call']} g per remote call" if e["remote_wh"] is not None else "")
      + " |")
    w("")
    w("How the agent keeps its own footprint down: deterministic tools first, one 150-line chunk per call instead "
      "of the whole repo (plus only the useful definitions from other files), short JSON answers, an answer cache, "
      "a time budget and a call cap, test code left to the rules, and an optional 4-billion-parameter local model "
      "(`--backend ollama`). Estimated figures are orders of magnitude; the assumptions live in `config.toml`, "
      "section `[footprint]`.")
    return L
