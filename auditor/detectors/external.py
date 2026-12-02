"""Optional external tools (gitleaks), run as non-blocking subprocesses when installed."""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from auditor.detectors.base import make_finding, mask_secret
from auditor.models import Axis, Finding, Severity, Source


def parse_gitleaks_report(data: Any, root: Path) -> list[Finding]:
    """Convert a gitleaks JSON report into masked ``SEC-SECRET`` findings.

    Args:
        data: Decoded JSON report (a list of leaks).
        root: Scanned repository, used to make paths relative.

    Returns:
        One finding per leak.
    """
    findings = []
    for leak in data if isinstance(data, list) else []:
        if not isinstance(leak, dict):
            continue
        path = Path(str(leak.get("File", "")))
        try:
            relative = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            relative = path.as_posix()
        secret = str(leak.get("Secret") or "")
        match = str(leak.get("Match") or secret)
        line = leak.get("StartLine")
        findings.append(make_finding(
            axis=Axis.SECURITY,
            rule_id="SEC-SECRET",
            severity=Severity.CRITICAL,
            file=relative,
            line=line if isinstance(line, int) and line >= 1 else None,
            title=f"Secret en clair : {leak.get('Description') or leak.get('RuleID') or 'gitleaks'}",
            evidence=match.replace(secret, mask_secret(secret)) if secret else match,
            recommendation="Retirer le secret du dépôt, le révoquer et le charger depuis une variable "
                           "d'environnement ou un coffre de secrets (OWASP A02/A07).",
            confidence=0.9,
            source=Source.EXTERNAL,
        ))
    return findings


class ExternalToolRunner:
    """Run optional external scanners; missing tools are silently skipped.

    Args:
        timeout_s: Maximum run time of each tool.
    """

    def __init__(self, timeout_s: float = 120.0) -> None:
        """Store the timeout."""
        self.timeout_s = timeout_s
        self.errors: list[str] = []

    @staticmethod
    def available() -> list[str]:
        """Return the names of the installed tools."""
        return [name for name in ("gitleaks",) if shutil.which(name)]

    async def run(self, root: str | Path) -> list[Finding]:
        """Run every installed tool on ``root``.

        Args:
            root: Repository directory.

        Returns:
            Findings of all tools; failures are recorded in :attr:`errors`.
        """
        if "gitleaks" not in self.available():
            return []
        return await self._gitleaks(Path(root))

    async def _gitleaks(self, root: Path) -> list[Finding]:
        """Run ``gitleaks detect --no-git`` and parse its JSON report."""
        executable = shutil.which("gitleaks") or "gitleaks"
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "gitleaks.json"
            try:
                process = await asyncio.create_subprocess_exec(
                    executable, "detect", "--no-git", "--source", str(root), "--report-format", "json",
                    "--report-path", str(report), "--no-banner", "--exit-code", "0",
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
                )
            except OSError as exc:
                self.errors.append(f"gitleaks : lancement impossible ({exc})")
                return []
            try:
                _, stderr = await asyncio.wait_for(process.communicate(), timeout=self.timeout_s)
            except TimeoutError:
                process.kill()
                await process.wait()
                self.errors.append(f"gitleaks : arrêté après {self.timeout_s:.0f} s")
                return []
            if process.returncode not in (0, 1) or not report.is_file():
                detail = (stderr or b"").decode("utf-8", "replace").strip()[:200]
                self.errors.append(f"gitleaks : échec (code {process.returncode}) {detail}".strip())
                return []
            try:
                data = json.loads(report.read_text(encoding="utf-8") or "[]")
            except ValueError as exc:
                self.errors.append(f"gitleaks : rapport illisible ({exc})")
                return []
        return parse_gitleaks_report(data, root)
