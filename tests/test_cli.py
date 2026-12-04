"""Command line: config reader, deadline, and a full tools-only audit of the fixture site."""
import json
import os
import subprocess
import sys
import time

import pytest

from audit.__main__ import ROOT, _mini_toml, deadline_ts

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None


@pytest.mark.skipif(tomllib is None, reason="needs Python 3.11+ to compare with tomllib")
def test_mini_toml_reads_config_like_tomllib():
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    assert _mini_toml(text) == tomllib.loads(text)


def test_mini_toml_nested_and_inline():
    cfg = _mini_toml('[providers.meta]   # comment\nmodel = "m"\nextra_body = { reasoning_effort = "low", n = 2 }\n')
    assert cfg == {"providers": {"meta": {"model": "m", "extra_body": {"reasoning_effort": "low", "n": 2}}}}


def test_deadline_ts():
    t = time.localtime(time.time() + 3600)
    if t.tm_mday != time.localtime().tm_mday:
        pytest.skip("one hour from now is tomorrow")
    ts = deadline_ts(f"{t.tm_hour:02d}:{t.tm_min:02d}")
    assert 3500 < ts - time.time() <= 3600
    with pytest.raises(SystemExit):
        deadline_ts("25h")


def test_tools_only_audit_end_to_end(tmp_path, site_dir):
    site = site_dir
    r = subprocess.run([sys.executable, "-m", "audit", str(site), "--backend", "none", "--name", "fixture",
                        "--out", str(tmp_path)], cwd=ROOT, capture_output=True, text=True, timeout=300,
                       env={**os.environ, "PRISME_RUNS_DIR": str(tmp_path / "runs")})  # keep runs/ clean
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    out = tmp_path / "fixture"
    data = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    rules = {f["rule"] for f in data["findings"]}
    assert {"a11y.contrast", "sec.dependency", "green.polling"} <= rules
    assert (out / "REPORT.md").read_text(encoding="utf-8").startswith("# Audit report: fixture")
    json.loads((out / "findings.sarif").read_text(encoding="utf-8"))
