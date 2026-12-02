"""Security detectors (OWASP Top 10): secrets, injections, XSS sinks, permissive configuration."""

from __future__ import annotations

import re

from auditor.detectors.base import (
    CODE_KINDS,
    CONFIDENT,
    LIKELY,
    POSSIBLE,
    TEXT_KINDS,
    Detector,
    LineIndex,
    mask_secret,
    shannon_entropy,
)
from auditor.explore.models import FileKind, SourceFile
from auditor.models import Axis, Finding, Severity

# --------------------------------------------------------------------------- secrets

_KNOWN_SECRETS: list[tuple[str, re.Pattern[str]]] = [
    ("clé d'accès AWS", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("clé privée", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
    ("jeton GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("jeton Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("clé API Google", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("clé Stripe", re.compile(r"\b[rs]k_live_[0-9a-zA-Z]{20,}\b")),
    ("clé API", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("jeton JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]
_CONNECTION_STRING_RE = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:/@'\"]+:([^\s:/@'\"]{3,})@")

_SECRET_NAME = (
    r"[\w.-]*(?:password|passwd|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key"
    r"|client[_-]?secret|auth[_-]?key)[\w.-]*"
)
_QUOTED_ASSIGNMENT_RE = re.compile(
    rf"""(?i)\b({_SECRET_NAME})['"]?\s*(?:=|:|=>)\s*(['"])([^'"\s]{{4,}})\2"""
)
_PLAIN_ASSIGNMENT_RE = re.compile(
    rf"""(?im)^[ \t]*(?:export[ \t]+)?({_SECRET_NAME})[ \t]*[=:][ \t]*['"]?([^'"\s#]{{4,}})"""
)
_PLACEHOLDER_RE = re.compile(
    r"""(?ix)^(?:
        \*+|x{3,}|\.{3,}|changeme|change[_-]?me|password|passwd|secret|token|example|dummy|sample
        |test|todo|tbd|null|none|nil|undefined|true|false|bearer|basic|required|optional
        |<[^>]*>|\$\{[^}]*\}|\{\{[^}]*\}\}|%\([^)]*\)s|your[_-].*|.*[_-]here|\$\w+
    )$"""
)
_ENV_REFERENCE_RE = re.compile(r"process\.env|os\.environ|getenv|import\.meta\.env|ENV\[")
_EXAMPLE_FILE_RE = re.compile(r"(?i)(example|sample|template|dist|defaults?)")
_CONFIG_LANGUAGES = frozenset({"dotenv", "yaml", "ini", "toml", "properties", "conf"})


def _is_placeholder(value: str) -> bool:
    """Return whether an assigned value looks like a placeholder (or an already masked value)."""
    return (
        "****" in value
        or bool(_PLACEHOLDER_RE.match(value))
        or bool(_ENV_REFERENCE_RE.search(value))
    )


def find_secret_values(text: str) -> list[str]:
    """Return every secret value found in ``text`` (known formats, URLs, secret-looking assignments).

    Args:
        text: Any text: source code, LLM output, rendered report.

    Returns:
        Distinct secret values, longest first.
    """
    values = {m.group() for _, pattern in _KNOWN_SECRETS for m in pattern.finditer(text)}
    values |= {m.group(1) for m in _CONNECTION_STRING_RE.finditer(text) if not _is_placeholder(m.group(1))}
    values |= {m.group(3) for m in _QUOTED_ASSIGNMENT_RE.finditer(text) if not _is_placeholder(m.group(3))}
    values |= {m.group(2) for m in _PLAIN_ASSIGNMENT_RE.finditer(text) if not _is_placeholder(m.group(2))}
    return sorted(values, key=len, reverse=True)


def mask_values(text: str, values: list[str]) -> str:
    """Return ``text`` with each of ``values`` masked, wherever it appears (even out of context).

    Args:
        text: Text to clean.
        values: Secret values, typically from :func:`find_secret_values` on another text; longest
            first so that a value containing another one is masked whole.
    """
    for value in values:
        text = text.replace(value, mask_secret(value))
    return text


def mask_secrets(text: str) -> str:
    """Return ``text`` with every secret value found by :func:`find_secret_values` masked."""
    return mask_values(text, find_secret_values(text))


class SecretDetector(Detector):
    """Hard-coded secrets: known token formats, connection strings and secret-looking assignments."""

    rule_id = "SEC-SECRET"
    axis = Axis.SECURITY
    default_severity = Severity.CRITICAL
    kinds = TEXT_KINDS
    scan_minified = True
    title = "Secret en clair dans le dépôt"
    recommendation = (
        "Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis "
        "une variable d'environnement ou un coffre de secrets (OWASP A02/A07)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report at most one secret per line, with the secret value masked in the evidence."""
        content = file.content or ""
        index = LineIndex(content)
        found: dict[int, Finding] = {}

        def report(offset: int, secret: str, label: str, confidence: float) -> None:
            """Record a masked finding unless the line already has one."""
            line = index.line_of(offset)
            if line in found:
                return
            evidence = index.line_text(line).replace(secret, mask_secret(secret))
            found[line] = self.finding(file, line, evidence, confidence=confidence,
                                       title=f"Secret en clair : {label}")

        for label, pattern in _KNOWN_SECRETS:
            for match in pattern.finditer(content):
                report(match.start(), match.group(), label, 0.95)
        for match in _CONNECTION_STRING_RE.finditer(content):
            if not _is_placeholder(match.group(1)):
                report(match.start(1), match.group(1), "mot de passe dans une URL de connexion", CONFIDENT)

        if _EXAMPLE_FILE_RE.search(file.name):
            return sorted(found.values(), key=lambda f: f.location.line or 0)

        for match in _QUOTED_ASSIGNMENT_RE.finditer(content):
            value = match.group(3)
            if not _is_placeholder(value):
                confidence = LIKELY + 0.1 if shannon_entropy(value) >= 3.0 else POSSIBLE
                report(match.start(3), value, f"valeur affectée à « {match.group(1)} »", confidence)
        if file.language in _CONFIG_LANGUAGES:
            for match in _PLAIN_ASSIGNMENT_RE.finditer(content):
                value = match.group(2)
                if not _is_placeholder(value):
                    report(match.start(2), value, f"valeur de « {match.group(1)} »", CONFIDENT)
        return sorted(found.values(), key=lambda f: f.location.line or 0)


# --------------------------------------------------------------------------- injections

_SQL_STRING_RE = re.compile(
    r"""(?i)(?:['"`]|\bf['"])\s*(?:select\s.+?\sfrom\s|insert\s+into\s|update\s+[\w`."]+\s+set\s"""
    r"""|delete\s+from\s)"""
)
_DYNAMIC_SQL_RE = re.compile(
    r"""['"`]\s*\+|\+\s*['"`]|\$\{|['"]\s*\.\s*\$|\$\w+\s*\.\s*['"]|\bf['"]|\.format\s*\(|['"]\s*%\s*[\w(]"""
)


class SqlInjectionDetector(Detector):
    """SQL query built by concatenation or interpolation instead of bound parameters."""

    rule_id = "SEC-SQL-INJECTION"
    axis = Axis.SECURITY
    default_severity = Severity.CRITICAL
    kinds = CODE_KINDS
    title = "Requête SQL construite par concaténation"
    recommendation = (
        "Utiliser des requêtes paramétrées (placeholders ? ou $1, requêtes préparées) au lieu de "
        "concaténer des valeurs dans le SQL (OWASP A03)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report lines holding a SQL string literal combined with dynamic values."""
        findings = []
        for number, line in enumerate((file.content or "").split("\n"), start=1):
            if _SQL_STRING_RE.search(line) and _DYNAMIC_SQL_RE.search(line):
                findings.append(self.finding(file, number, line, confidence=0.85))
        return findings


_PLAIN_LITERAL_ARG_RE = re.compile(r"""^\s*(['"])[^'"$`]*\1\s*[,)]""")
_JS_EXEC_RE = re.compile(r"(?:child_process\.|\b(?:cp|childProcess)\.|(?<![.\w]))(exec|execSync)\s*\((.*)")
_PY_SYSTEM_RE = re.compile(r"\bos\.(?:system|popen)\s*\((.*)")
_PY_SHELL_RE = re.compile(r"\bsubprocess\.\w+\s*\((.*)shell\s*=\s*True")
_PHP_EXEC_RE = re.compile(r"(?<![\w>:$])(system|exec|shell_exec|passthru|popen|proc_open)\s*\((.*)")


class CommandInjectionDetector(Detector):
    """Shell command built from dynamic values."""

    rule_id = "SEC-CMD-INJECTION"
    axis = Axis.SECURITY
    default_severity = Severity.CRITICAL
    kinds = CODE_KINDS
    title = "Commande système construite à partir de données dynamiques"
    recommendation = (
        "Éviter le shell : passer les arguments sous forme de liste (execFile, subprocess.run([...])), "
        "valider les entrées par liste blanche (OWASP A03)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report shell executions whose command is not a plain string literal."""
        content = file.content or ""
        findings = []
        for number, line in enumerate(content.split("\n"), start=1):
            confidence = self._confidence(file, content, line)
            if confidence:
                findings.append(self.finding(file, number, line, confidence=confidence))
        return findings

    @staticmethod
    def _confidence(file: SourceFile, content: str, line: str) -> float:
        """Return the confidence of a command injection on ``line``, 0 when there is none."""
        if file.language in {"javascript", "typescript"}:
            match = _JS_EXEC_RE.search(line)
            if match and "child_process" in content and not _PLAIN_LITERAL_ARG_RE.match(match.group(2)):
                return 0.8
        elif file.language == "python":
            if (match := _PY_SYSTEM_RE.search(line)) and not _PLAIN_LITERAL_ARG_RE.match(match.group(1)):
                return 0.8
            if match := _PY_SHELL_RE.search(line):
                return LIKELY if not _PLAIN_LITERAL_ARG_RE.match(match.group(1)) else 0.4
        elif file.language == "php":
            if (match := _PHP_EXEC_RE.search(line)) and "$" in match.group(2):
                return 0.85
        return 0.0


# --------------------------------------------------------------------------- XSS

_XSS_SINKS: list[tuple[re.Pattern[str], str, float]] = [
    (re.compile(r"\.(?:innerHTML|outerHTML)\s*\+?=(?!=)\s*(.*)"), "innerHTML", 0.8),
    (re.compile(r"\binsertAdjacentHTML\s*\((.*)"), "insertAdjacentHTML", 0.75),
    (re.compile(r"\bdocument\.write(?:ln)?\s*\((.*)"), "document.write", 0.75),
    (re.compile(r"dangerouslySetInnerHTML()"), "dangerouslySetInnerHTML", LIKELY),
    (re.compile(r"\bv-html\s*=()"), "v-html", LIKELY),
    (re.compile(r"(?<![.\w])eval\s*\((.*)"), "eval", LIKELY),
    (re.compile(r"\bnew\s+Function\s*\((.*)"), "new Function", POSSIBLE),
]
_LITERAL_RHS_RE = re.compile(r"""^\s*(['"`])[^'"`$+]*\1\s*[;)]?\s*$""")
_PHP_ECHO_RE = re.compile(r"(?:\becho\s+|\bprint\s+|<\?=\s*)(.*)")
_PHP_ESCAPE_RE = re.compile(r"htmlspecialchars|htmlentities|esc_html|esc_attr|strip_tags|intval|json_encode")
_PHP_SUPERGLOBAL_RE = re.compile(r"\$_(GET|POST|REQUEST|COOKIE|SERVER)\b")


class XssSinkDetector(Detector):
    """Untrusted data written into the page without escaping."""

    rule_id = "SEC-XSS"
    axis = Axis.SECURITY
    default_severity = Severity.MAJOR
    kinds = CODE_KINDS
    title = "Injection de HTML non échappé (XSS)"
    recommendation = (
        "Insérer du texte avec textContent, échapper les sorties (htmlspecialchars en PHP) ou assainir "
        "le HTML (DOMPurify) ; éviter eval (OWASP A03)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report dangerous DOM sinks with dynamic values and unescaped PHP output."""
        findings = []
        for number, line in enumerate((file.content or "").split("\n"), start=1):
            confidence = self._confidence(file, line)
            if confidence:
                findings.append(self.finding(file, number, line, confidence=confidence))
        return findings

    @staticmethod
    def _confidence(file: SourceFile, line: str) -> float:
        """Return the confidence of an XSS sink on ``line``, 0 when there is none."""
        for pattern, _label, confidence in _XSS_SINKS:
            match = pattern.search(line)
            if match and not (match.group(1) and _LITERAL_RHS_RE.match(match.group(1))):
                return confidence
        if file.language == "php" and (match := _PHP_ECHO_RE.search(line)):
            output = match.group(1)
            if "$" in output and not _PHP_ESCAPE_RE.search(output):
                return 0.85 if _PHP_SUPERGLOBAL_RE.search(output) else 0.55
        return 0.0


# --------------------------------------------------------------------------- configuration

_OPEN_CORS = "CORS ouvert à toutes les origines"
_PERMISSIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"""(?i)access-control-allow-origin['"]?\s*[:,]\s*['"]?\s*\*"""), _OPEN_CORS),
    (re.compile(r"\bcors\(\s*\)"), f"{_OPEN_CORS} (cors() sans options)"),
    (re.compile(r"""\borigin\s*:\s*['"]\*['"]"""), _OPEN_CORS),
    (re.compile(r"^\s*DEBUG\s*=\s*True\b"), "mode debug activé"),
    (re.compile(r"\.run\([^)]*debug\s*=\s*True"), "serveur lancé en mode debug"),
    (re.compile(r"\bverify\s*=\s*False\b"), "vérification TLS désactivée"),
    (re.compile(r"\brejectUnauthorized\s*:\s*false\b"), "vérification TLS désactivée"),
    (re.compile(r"NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*['\"]?0"), "vérification TLS désactivée"),
    (re.compile(r"""(?i)display_errors['"]?\s*[,=]\s*['"]?(?:1|on|true)\b"""),
     "affichage des erreurs PHP activé"),
]


class PermissiveConfigDetector(Detector):
    """Open CORS, debug mode, disabled TLS verification."""

    rule_id = "SEC-PERMISSIVE-CONFIG"
    axis = Axis.SECURITY
    default_severity = Severity.MAJOR
    kinds = CODE_KINDS | {FileKind.CONFIG}
    title = "Configuration trop permissive"
    recommendation = (
        "Restreindre CORS aux origines connues, désactiver le mode debug en production et ne jamais "
        "désactiver la vérification des certificats TLS (OWASP A05)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report one finding per line matching a permissive setting."""
        findings = []
        for number, line in enumerate((file.content or "").split("\n"), start=1):
            for pattern, label in _PERMISSIVE_PATTERNS:
                if pattern.search(line):
                    findings.append(self.finding(file, number, line, confidence=0.8,
                                                 title=f"Configuration trop permissive : {label}"))
                    break
        return findings


_HTTP_URL_RE = re.compile(r"""(?<=['"(=\s])http://([^\s'"/:)<>]+)""")
_SAFE_HTTP_HOSTS = re.compile(
    r"(?i)^(localhost|127\.\d+\.\d+\.\d+|0\.0\.0\.0|\[::1\]|[\w.-]*example\.(com|org|net)|www\.w3\.org"
    r"|schemas\.[\w.-]+|json-schema\.org|purl\.org|ns\.adobe\.com)$"
)


class InsecureHttpDetector(Detector):
    """Plain ``http://`` URL to a remote host."""

    rule_id = "SEC-INSECURE-HTTP"
    axis = Axis.SECURITY
    default_severity = Severity.MINOR
    kinds = CODE_KINDS | {FileKind.CONFIG, FileKind.STYLE}
    title = "Communication non chiffrée (http://)"
    recommendation = "Utiliser https:// pour toute ressource ou API distante (OWASP A02)."

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report remote ``http://`` URLs, ignoring local hosts and XML namespaces."""
        findings = []
        for number, line in enumerate((file.content or "").split("\n"), start=1):
            if "xmlns" in line:
                continue
            for match in _HTTP_URL_RE.finditer(line):
                if not _SAFE_HTTP_HOSTS.match(match.group(1)):
                    findings.append(self.finding(file, number, line, confidence=POSSIBLE))
                    break
        return findings
