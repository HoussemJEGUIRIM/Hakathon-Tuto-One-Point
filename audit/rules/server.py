"""Web server configuration rules (nginx): exposure, HTTPS, security headers, compression, caching.

The repo's nginx.conf is what production will run, so its settings are checked like code.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..findings import Finding
from ..inventory import FileInfo, Inventory
from . import mk

STATIC = re.compile(r"(img|images|static|assets|css|js|fonts|media)\b|\\\.\(?(png|jpe?g|gif|svg|webp|css|js)", re.I)
HEADERS = {
    "Content-Security-Policy": "content-security-policy",
    "X-Content-Type-Options": "x-content-type-options",
    "Referrer-Policy": "referrer-policy",
    "X-Frame-Options or frame-ancestors": ("x-frame-options", "frame-ancestors"),
}


def is_nginx(fi: FileInfo) -> bool:
    name = Path(fi.path).name.lower()
    if not fi.is_text or not fi.text():
        return False
    return (name.endswith(".conf") or "nginx" in name) and bool(re.search(r"^\s*(server|location|http)\b[^{;]*\{",
                                                                            fi.text(), re.M))


def _line(lines: list[str], pattern: str) -> int | None:
    rx = re.compile(pattern, re.I)
    return next((n for n, l in enumerate(lines, 1) if rx.search(l.split("#")[0])), None)


def _nginx(fi: FileInfo, axis: str) -> list[Finding]:
    lines = fi.lines()
    text = "\n".join(l.split("#")[0] for l in lines)
    low = text.lower()
    out = []
    if axis == "security":
        if (n := _line(lines, r"^\s*autoindex\s+on\b")):
            out.append(mk("sec.dir-listing", fi, n, "autoindex on: anyone can list the files of the folder."))
        if (n := _line(lines, r"^\s*server_tokens\s+on\b")):
            out.append(mk("sec.server-tokens", fi, n, "server_tokens on: the nginx version is sent in every response."))
        if (n := _line(lines, r"add_header\s+['\"]?Access-Control-Allow-Origin['\"]?\s+['\"]?\*")):
            out.append(mk("sec.cors", fi, n, "Access-Control-Allow-Origin * on every response: any website can "
                          "read what this server returns from a visitor's browser.", severity="minor", confidence="medium"))
        listens = re.findall(r"^\s*listen\s+([^;]+);", text, re.M)
        if listens and not any("443" in v or "ssl" in v or "quic" in v for v in listens) \
                and not re.search(r"return\s+30[18]\s+https://", low):
            out.append(mk("sec.no-https", fi, _line(lines, r"^\s*listen\s+"),
                          f"The server only listens on {', '.join(v.strip() for v in listens)}, without TLS "
                          "or a redirect to HTTPS."))
        if re.search(r"^\s*(server|location)\b", text, re.M):
            missing = [name for name, keys in HEADERS.items()
                       if not any(k in low for k in ((keys,) if isinstance(keys, str) else keys))]
            if missing:
                out.append(mk("sec.headers", fi, _line(lines, r"^\s*server\s*\{") or 1,
                              f"Not set in this configuration: {', '.join(missing)}."))
    else:
        if (n := _line(lines, r"^\s*gzip\s+off\b")):
            out.append(mk("green.compression", fi, n, "gzip off: HTML, CSS and JS travel uncompressed."))
        elif not re.search(r"^\s*(gzip|brotli)\s+on\b", text, re.M) and re.search(r"^\s*server\s*\{", text, re.M):
            out.append(mk("green.compression", fi, _line(lines, r"^\s*server\s*\{"),
                          "No gzip or brotli directive: nginx serves text uncompressed by default.", confidence="medium"))
        for m in re.finditer(r"location\s+([^{]+)\{([^}]*)\}", text):
            body = m.group(2).lower()
            if STATIC.search(m.group(1)) and re.search(r"no-store|no-cache|expires\s+(off|-1|0)\b|max-age=0\b", body):
                n = text[:m.start(2)].count("\n") + 1 + next(
                    (i for i, l in enumerate(m.group(2).split("\n")) if re.search(r"no-store|no-cache|expires|max-age", l, re.I)), 0)
                out.append(mk("green.cache", fi, n,
                              f"Static files under {m.group(1).strip()} are never cached: every visit downloads them again."))
    return out


def run(inv: Inventory, axis: str) -> list[Finding]:
    out: list[Finding] = []
    for fi in inv.files:
        if fi.kind in ("config", "other", "doc") and not fi.minified and is_nginx(fi):
            out.extend(_nginx(fi, axis))
    return out
