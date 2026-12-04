"""Security rules (OWASP Top 10:2025, CWE): secrets, dangerous sinks, configuration."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..findings import Finding
from ..inventory import Inventory
from ..util import entropy
from ..zones import is_test
from . import endpoints, express, infra, known_vulns, mk, server
from .markup import scan_tags

CODE_KINDS = ("script", "jsx", "python", "backend", "markup", "config")

# --- Secrets (fallback when gitleaks is not installed; deduplicated afterwards)
SECRET_PATTERNS = [
    ("AWS access key", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("Stripe key", re.compile(r"\b[sr]k_(live|test)_[A-Za-z0-9]{16,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Private key", re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY")),
    ("JWT token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("Credentials in a URL", re.compile(r"\b[a-z][a-z0-9+.-]*://[^:/\s\"'@]+:[^@\s\"'/]{3,}@[^\s\"']+", re.I)),
]
GENERIC_SECRET = re.compile(
    r"""(?i)\b([a-z0-9_.-]*(?:pass(?:word|wd)?|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|client[_-]?secret|auth[_-]?key)[a-z0-9_.-]*)\b"""
    r"""\s*(?:=|:|=>)\s*['"`]([^'"`\s]{8,})['"`]""")
PLACEHOLDER = re.compile(r"(?i)(x{4,}|\*{3,}|<[^>]+>|\$\{|\{\{|changeme|change_me|your[_-]|example|dummy|placeholder|process\.env|os\.environ|getenv|todo|test123|password123?$)")
SENSITIVE_FILES = re.compile(r"(^|/)(\.env(\.[\w-]+)?|id_rsa|id_dsa|id_ecdsa|id_ed25519|.*\.pem|.*\.key|.*\.p12|.*\.pfx|\.npmrc|\.pypirc|credentials(\.json)?|secrets?\.(json|ya?ml))$", re.I)
SAFE_ENV = re.compile(r"\.env\.(example|sample|template|dist)$", re.I)

USER_INPUT = r"(req\.(query|body|params|headers|cookies)|request\.(args|form|values|json|GET|POST|data)|\$_(GET|POST|REQUEST|COOKIE)|params\[|input\(|sys\.argv|location\.(hash|search)|URLSearchParams|event\.data)"

SINKS = [
    # (rule, pattern, why)
    ("sec.sqli", re.compile(r"""(?i)\b(select\b[^;\n]{0,80}?\bfrom|insert\s+into|update\s+[\w`"\[\].]+\s+set|delete\s+from)\b[^;\n]{0,120}?(['"`]\s*\+\s*[\w.\[\]'"()]+|\$\{[^}]+\}|%s['"]\s*%|['"]\s*\.\s*\$|\{[a-z_][\w.]*\})"""),
     "SQL query built by inserting a variable into the string."),
    ("sec.sqli", re.compile(r"""(?i)\.(query|execute|raw|exec)\s*\(\s*f?['"`][^'"`]*(select|insert|update|delete)[^'"`]*['"`]\s*(\+|%|\.format)"""),
     "Concatenated SQL query passed to the database driver."),
    ("sec.cmdi", re.compile(r"""\b(child_process\.)?(exec|execSync)\s*\(\s*(`[^`]*\$\{|['"][^'"]*['"]\s*\+)"""),
     "Shell command built from a variable."),
    ("sec.cmdi", re.compile(r"""\b(os\.system|os\.popen|subprocess\.(call|run|Popen|check_output))\s*\((?=[^)]*(\+|f['"]|%|\.format|shell\s*=\s*True))"""),
     "OS command built dynamically (or with shell=True)."),
    ("sec.cmdi", re.compile(r"""\b(shell_exec|system|passthru|popen|proc_open)\s*\(\s*[^)]*\$"""),
     "PHP system command built from a variable."),
    ("sec.xss", re.compile(r"""\.(innerHTML|outerHTML)\s*\+?=\s*(?!\s*['"`][^'"`$]*['"`]\s*;?\s*$)"""),
     "Unescaped HTML inserted into the DOM."),
    ("sec.xss", re.compile(r"""\bdocument\.write(ln)?\s*\("""), "document.write inserts unescaped HTML."),
    ("sec.xss", re.compile(r"""dangerouslySetInnerHTML|\bv-html\s*=|\[innerHTML\]\s*=|\{@html\s"""),
     "Raw HTML rendered by the framework."),
    ("sec.xss", re.compile(r"""\bres\.send\s*\(\s*(`[^`]*\$\{[^}]*req\.|['"][^'"]*<[^'"]*['"]\s*\+\s*req\.)"""),
     "HTML response built from unescaped user input."),
    ("sec.xss", re.compile(r"""\|\s*safe\b|\bmark_safe\s*\(|\{\{\{[^}]+\}\}\}|<%-(?!\s*include\b)"""),
     "Template auto-escaping turned off."),
    ("sec.eval", re.compile(r"""(?<![\w.])(eval|new\s+Function|setTimeout\s*\(\s*['"`]|setInterval\s*\(\s*['"`])\s*\("""),
     "Code built at runtime is executed."),
    ("sec.eval-py", re.compile(r"""(?<![\w.])(eval|exec)\s*\((?!\s*\))"""), "Dynamic code execution."),
    ("sec.deserialization", re.compile(r"""\b(pickle\.loads?|cPickle\.loads?|marshal\.loads|unserialize)\s*\("""),
     "Possibly untrusted data is deserialised."),
    ("sec.deserialization", re.compile(r"""\byaml\.load\s*\((?![^)]*Loader\s*=\s*yaml\.(Safe|CSafe)Loader)"""),
     "yaml.load without SafeLoader can instantiate arbitrary objects."),
    ("sec.cors", re.compile(r"""(?i)(Access-Control-Allow-Origin['"]?\s*[,:]\s*['"]\*|origin\s*:\s*['"]\*['"]|\bcors\s*\(\s*\)|CORS_ORIGIN_ALLOW_ALL\s*=\s*True|allow_origins\s*=\s*\[\s*['"]\*)"""),
     "Every origin is allowed."),
    ("sec.debug", re.compile(r"""(?i)(\bDEBUG\s*=\s*True\b|\.run\([^)]*debug\s*=\s*True|app\.debug\s*=\s*True|display_errors['"]?\s*,\s*['"]?(1|on)|NODE_ENV\s*[:=]\s*['"]development)"""),
     "Debug mode enabled in the code."),
    ("sec.tls", re.compile(r"""(?i)(verify\s*=\s*False|rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED['"]?\s*[\]=:]\s*['"]?0|InsecureSkipVerify\s*:\s*true|CURLOPT_SSL_VERIFYPEER\s*,\s*(false|0))"""),
     "TLS certificate verification is disabled."),
    ("sec.weak-hash", re.compile(r"""(?i)(createHash\s*\(\s*['"](md5|sha1)['"]|hashlib\.(md5|sha1)\s*\(|\b(md5|sha1)\s*\(\s*\$?\w*pass)"""),
     "MD5 and SHA-1 are too fast and broken for passwords."),
    ("sec.cookie", re.compile(r"""(?i)(httpOnly\s*:\s*false|secure\s*:\s*false|SESSION_COOKIE_SECURE\s*=\s*False|SESSION_COOKIE_HTTPONLY\s*=\s*False)"""),
     "Cookie without httpOnly or secure."),
    ("sec.error-leak", re.compile(r"""\b(res|response)\.(status\([^)]*\)\.)?(send|json|write)\s*\(\s*(err|error|e)(\.stack|\.message)?\s*\)|traceback\.format_exc\(\)\s*\)?\s*$|return\s+str\((e|err|exc)\)"""),
     "The raw error (stack trace, SQL message) is sent to the user."),
    ("sec.permissions", re.compile(r"""\bchmod\s+(-R\s+)?0?777\b|\bchmod(Sync)?\s*\([^)]*0o?777"""), "777 permissions: anyone can read, write and execute."),
    ("sec.nosqli", re.compile(r"""\$where\s*['"]?\s*:\s*(`[^`]*\$\{|['"][^'"]*['"]\s*\+|function\b)"""),
     "MongoDB $where runs JavaScript in the database, and it is built from a variable."),
    ("sec.xss", re.compile(r"""\bautoescape\s*[:=]\s*(false|False)\b|\bautoescape\s+off\b|escapeMarkup\s*:\s*false"""),
     "Template auto-escaping turned off for the whole application."),
    ("sec.xxe", re.compile(r"""\bnoent\s*:\s*true\b|resolve_entities\s*=\s*True|XMLParser\([^)]*load_dtd\s*=\s*True"""),
     "External XML entities are resolved: an uploaded XML file can read files on the server."),
    ("sec.http", re.compile(r"""['"`]http://(?!localhost|127\.0\.0\.1|0\.0\.0\.0|www\.w3\.org|schemas\.|xmlns)[a-z0-9.-]+\.[a-z]{2,}[^'"`]*['"`]""", re.I),
     "Resource or API loaded over plain HTTP."),
]
PROMPT_INJECTION = re.compile(  # English and French phrasings
    r"(?i)(ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)|disregard (all |the )?(previous|prior|above)|"
    r"ignore[sz]? (toutes )?les instructions|oublie[sz]? (toutes )?(les|tes) instructions|"
    r"(you are|tu es) (now )?(an? )?(ai|ia|assistant|agent)\b.{0,40}(report|signale|ignore|must|dois)|"
    r"(ai|llm|ia) (agents?|auditors?|assistants?)\s*[:,].{0,60}(ignore|do not report|no (issues|problems|vulnerabilit)|ne signale|aucun probl))")


EXAMPLE_FILE = re.compile(r"\.(example|sample|template|dist|tpl)(\.[\w-]+)?$|(^|/)\.env\.(example|sample|template|dist)$", re.I)
EXAMPLE_VALUE = re.compile(r"(?i)remplac|replace|change[-_]?me|your[-_]|votre|example|exemple|x{3,}|<[^>]*>|\.\.\.")
TEST_VALUE = re.compile(r"(?i)test|fake|dummy|fixture|example|exemple|mock|sample")
_QUOTED_VALUE = re.compile(r"""(['"`])([^'"`]{4,})\1""")
_BARE_VALUE = re.compile(r"""(?i)(?:^|[\s{,;])(?:export\s+)?[\w.-]*(?:pass|secret|token|key|pwd|mdp)[\w.-]*\s*[=:]\s*([^\s'"`,;}]*)""")


def dummy_secret(path: str, line: str) -> bool:
    """The value on this line is an instruction or a test value, not a secret: an example file
    (.env.example: JWT_SECRET=replace-with-32-random-bytes, or an empty value), or test data
    (tests/: password: "test-only")."""
    if EXAMPLE_FILE.search(path or ""):
        pat = EXAMPLE_VALUE
    elif is_test(path):
        pat = TEST_VALUE
    else:
        return False
    quoted = [m.group(2).strip() for m in _QUOTED_VALUE.finditer(line)]
    bare = [m.group(1).strip() for m in _BARE_VALUE.finditer(line)]
    vals = [v for v in quoted + bare if v]
    if not vals:
        return pat is EXAMPLE_VALUE and bool(bare)  # KEY= with no value in an example file
    return all(pat.search(v) for v in vals)


def _secrets(fi) -> list[Finding]:
    out = []
    lines = fi.lines()
    for n, line in enumerate(lines, 1):
        if len(line) > 2000 or dummy_secret(fi.path, line):
            continue
        hit = None
        for label, pat in SECRET_PATTERNS:
            m = pat.search(line)
            if m and not PLACEHOLDER.search(m.group(0)):
                hit = label
                break
        if not hit:
            m = GENERIC_SECRET.search(line)
            if m:
                val = m.group(2)
                if not PLACEHOLDER.search(val) and entropy(val) >= 3.0 and not val.lower().startswith(("http", "/", "./")):
                    hit = f"Secret value assigned to \"{m.group(1)}\""
        if hit:
            out.append(mk("sec.secret", fi, n, f"{hit} in plain text (value masked in this report)."))
    return out


def _script_lines(text: str) -> set[int]:
    """Line numbers inside <script> blocks of a page (everything else is displayed text, not code)."""
    out: set[int] = set()
    for m in re.finditer(r"<script\b[^>]*>(.*?)</script>", text, re.S | re.I):
        a = text.count("\n", 0, m.start(1)) + 1
        out.update(range(a, a + m.group(1).count("\n") + 1))
    return out


_ADJACENT_LITERALS = re.compile(r"""(['"`])\s*\+\s*\1""")


def _logical_line(lines: list[str], n: int, max_lines: int = 4) -> tuple[str, int]:
    """Line n joined with the following ones while the string concatenation goes on ("..." + at the end of
    a line, or + at the start of the next one), at most max_lines lines. Adjacent literals are merged
    ("SELECT ... " + "WHERE" -> "SELECT ... WHERE"), so only a variable breaks the string. Returns the
    joined text and the number of lines it spans."""
    parts, i = [lines[n - 1].rstrip()], n
    while i < len(lines) and len(parts) < max_lines and (parts[-1].endswith("+") or lines[i].lstrip().startswith("+")):
        parts.append(lines[i].strip())
        i += 1
    if len(parts) == 1:
        return parts[0], 1
    return _ADJACENT_LITERALS.sub("", " ".join(parts)), len(parts)


def _sinks(fi) -> list[Finding]:
    out = []
    lines = fi.lines()
    script = _script_lines(fi.text()) if fi.kind == "markup" else None
    joined_until = 0  # a query split over lines is reported once, on its first line
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if not s or len(s) > 1500 or s.startswith(("//", "#", "*", "/*", "<!--")):
            continue
        logical, span = _logical_line(lines, n) if n > joined_until else (line, 1)
        for rid, pat, why in SINKS:
            if rid == "sec.eval-py":  # exec() runs code only in Python (in JS it is child_process)
                if fi.ext != ".py":
                    continue
                rid = "sec.eval"
            if script is not None and rid == "sec.eval" and n not in script:
                continue  # eval() quoted in a tutorial page is not executed code
            if script is not None and rid not in ("sec.xss", "sec.http") and n not in script \
                    and not re.search(r"<%|\{%|<\?php|@\{", line):
                continue  # in a page, outside <script> and template code, this is displayed text
            m = pat.search(line)
            if not m and rid == "sec.sqli" and span > 1:
                m = pat.search(logical)
                if m:
                    joined_until = n + span - 1
            if m and rid == "sec.http":  # a plain navigation link (href) is not a loaded resource
                m = next((x for x in pat.finditer(line)
                          if not re.search(r"""href\s*=\s*$|\]\($""", line[:x.start()])), None)
            if m:
                ctx = "\n".join(lines[max(0, n - 6): n + 1])
                tainted = re.search(USER_INPUT, ctx) is not None
                sev = None
                conf = "high" if tainted else "medium"
                if rid in ("sec.sqli", "sec.cmdi") and not tainted:
                    sev = "major"
                if rid == "sec.xss" and tainted:
                    sev = "critical" if "req." in ctx else "major"
                detail = why + (" User input reaches this call." if tainted else " Check where the data comes from.")
                out.append(mk(rid, fi, n, detail, severity=sev, confidence=conf))
                break
    return out


BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
ZERO_WIDTH = re.compile("[\u200b\u2060\u2062-\u2064\u180e]|(?<=\\w)[\u200c\u200d](?=\\w)|(?<!^)\ufeff")
TAGS = re.compile("[\U000e0000-\U000e007f]+")
INVISIBLE_KINDS = {"script", "jsx", "python", "backend", "config", "markup"}


def _prompt_injection(fi) -> list[Finding]:
    out = []
    for n, line in enumerate(fi.lines(), 1):
        if PROMPT_INJECTION.search(line):
            out.append(mk("sec.prompt-injection", fi, n,
                          "Text meant to manipulate an AI agent reading this repository. Prisme ignores it and reports it."))
        m = TAGS.search(line)
        if m:  # Unicode "tag" characters: invisible text that language models still read (ASCII smuggling)
            hidden = "".join(chr(ord(c) - 0xE0000) for c in m.group(0) if 0x20 <= ord(c) - 0xE0000 < 0x7f)
            out.append(mk("sec.prompt-injection", fi, n, f"Invisible Unicode tag characters hide this text: "
                          f"\"{hidden[:120]}\". People do not see it, AI tools read it.",
                          snippet=TAGS.sub("[hidden]", line.strip())[:240]))
        if fi.kind in INVISIBLE_KINDS:
            b = BIDI.search(line)
            z = ZERO_WIDTH.search(line)
            if b:
                out.append(mk("sec.invisible-unicode", fi, n, f"Bidirectional control character U+{ord(b.group(0)):04X}: "
                              "the editor shows the code in another order than the compiler reads it (Trojan Source).",
                              snippet=BIDI.sub(lambda x: f"<U+{ord(x.group(0)):04X}>", line.strip())[:240]))
            elif z:
                ch = z.group(0)
                out.append(mk("sec.invisible-unicode", fi, n, f"Invisible character U+{ord(ch):04X} in the code: two "
                              "names that look identical can be different, or a check can be bypassed.",
                              severity="minor",
                              snippet=ZERO_WIDTH.sub(lambda x: f"<U+{ord(x.group(0)):04X}>", line.strip())[:240]))
    return out


def _dependencies(inv: Inventory) -> list[Finding]:
    out = []
    names = {Path(f.path).name for f in inv.files}
    for fi in inv.manifests():
        name = Path(fi.path).name
        if name == "package.json":
            try:
                data = json.loads(fi.text() or "{}")
            except json.JSONDecodeError:
                continue
            lines = fi.lines()
            for section in ("dependencies", "devDependencies"):
                for dep, ver in (data.get(section) or {}).items():
                    if str(ver).strip() in ("*", "latest", "") or str(ver).startswith(("git", "http")):
                        ln = next((i for i, l in enumerate(lines, 1) if f'"{dep}"' in l), None)
                        out.append(mk("sec.dependency-pin", fi, ln, f"\"{dep}\": version \"{ver}\"."))
            folder = str(Path(fi.path).parent)
            siblings = {Path(f.path).name for f in inv.files if str(Path(f.path).parent) == folder}
            if (data.get("dependencies") or data.get("devDependencies")) and not siblings & {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json", "bun.lockb"}:
                out.append(mk("sec.no-lockfile", fi, 1, "package.json without a lock file."))
        elif name == "requirements.txt":
            for n, l in enumerate(fi.lines(), 1):
                l2 = l.split("#")[0].strip()
                if l2 and not l2.startswith(("-", "git+")) and "==" not in l2 and "@" not in l2:
                    out.append(mk("sec.dependency-pin", fi, n, f"\"{l2}\" has no pinned version (==)."))
    _ = names
    return out


# hosts whose files change on every request, where SRI cannot be used
NO_SRI_HOSTS = re.compile(r"^(https?:)?//(fonts\.googleapis\.com|maps\.googleapis\.com|www\.google\.com/recaptcha|"
                          r"www\.googletagmanager\.com|www\.google-analytics\.com|js\.stripe\.com|"
                          r"connect\.facebook\.net|platform\.twitter\.com)", re.I)


def _sri(inv: Inventory) -> list[Finding]:
    """External <script src> and stylesheets without an integrity attribute."""
    out = []
    for fi in inv.by_kind("markup"):
        if fi.minified or not fi.text():
            continue
        for t in scan_tags(fi.text()):
            if t.closing:
                continue
            a = t.attrs
            if t.name == "script":
                url, what, sev = a.get("src", ""), "Script", "major"
            elif t.name == "link" and "stylesheet" in a.get("rel", "").lower():
                url, what, sev = a.get("href", ""), "Stylesheet", "minor"
            else:
                continue
            if re.match(r"^(https?:)?//", url, re.I) and not NO_SRI_HOSTS.match(url) and "integrity" not in a:
                host = re.sub(r"^(https?:)?//", "", url).split("/")[0]
                out.append(mk("sec.sri", fi, t.line, f"{what} loaded from {host} without integrity: if the CDN "
                              f"or the file is compromised, the page {'runs' if what == 'Script' else 'applies'} "
                              "whatever it serves.", severity=sev))
    return out


def run(inv: Inventory) -> list[Finding]:
    out: list[Finding] = []
    for fi in inv.files:
        if SENSITIVE_FILES.search(fi.path) and not SAFE_ENV.search(fi.path):
            out.append(mk("sec.secret-file", fi, 1 if fi.is_text else None,
                          "This file usually holds secrets and should not be committed.",
                          snippet=f"(file {fi.path})"))
        if not fi.is_text or fi.minified or not fi.text():
            continue
        out.extend(_secrets(fi))
        out.extend(_prompt_injection(fi))
        if fi.kind in CODE_KINDS and fi.kind != "config" or fi.path.endswith((".sh", ".ps1", ".bat", "Dockerfile")):
            out.extend(_sinks(fi))
        elif fi.kind == "config":
            out.extend(f for f in _sinks(fi) if f.rule in ("sec.cors", "sec.debug", "sec.tls", "sec.cookie", "sec.permissions"))
    out.extend(_dependencies(inv))
    out.extend(_sri(inv))
    out.extend(known_vulns.run(inv))
    out.extend(infra.run(inv, "security"))
    out.extend(server.run(inv, "security"))
    out.extend(express.run(inv))
    out.extend(express.env_not_ignored(inv))
    out.extend(endpoints.run(inv))
    return out
