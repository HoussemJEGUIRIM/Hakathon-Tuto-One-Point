"""Eco-design rules (RWEB 115 best practices, RGESN 2024, creedengo)."""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

from ..findings import Finding
from ..inventory import FileInfo, Inventory
from ..util import closing_paren, line_of
from . import infra, mk, server
from .markup import scan_tags, script_blocks

KB = 1024
IMG_HEAVY = 200 * KB
IMG_VERY_HEAVY = 500 * KB     # above this: major
MEDIA_HEAVY = 1024 * KB

HEAVY_DEPS = {
    "moment": "dayjs (2 KB) or native Intl.DateTimeFormat",
    "moment-timezone": "Intl.DateTimeFormat with timeZone",
    "lodash": "native ES2020 functions or per-function imports (lodash-es, lodash/xxx)",
    "underscore": "native ES2020 functions",
    "jquery": "native DOM APIs (querySelector, fetch, classList)",
    "request": "native fetch (Node 18+); request is deprecated",
    "axios": "native fetch if only simple requests are made",
    "core-js": "target recent browsers (browserslist) to ship fewer polyfills",
    "bootstrap": "import only the CSS/JS modules in use",
    "font-awesome": "inline SVG for the icons actually used",
    "@fortawesome/fontawesome-free": "inline SVG for the icons actually used",
    "rxjs": "keep it for complex streams",
    "bluebird": "native Promise",
    "node-fetch": "native fetch (Node 18+)",
    "left-pad": "String.prototype.padStart",
    "is-odd": "n % 2 !== 0",
    "is-even": "n % 2 === 0",
    "chart.js": "check whether a static SVG chart is enough",
    "three": "keep it for real 3D needs",
}
ANALYTICS = re.compile(r"(google-analytics\.com|googletagmanager\.com|gtag\(|\bga\(\s*['\"]create|static\.hotjar\.com|hotjar|matomo|piwik|segment\.(com|io)|analytics\.js|mixpanel|connect\.facebook\.net/[^'\"]*fbevents|fbq\(|clarity\.ms|plausible\.io|amplitude|heap(analytics)?\.)", re.I)
SOCIAL = re.compile(r"(platform\.twitter\.com/widgets\.js|connect\.facebook\.net/[^'\"]*sdk\.js|platform\.linkedin\.com|addthis\.com|sharethis\.com|assets\.pinterest\.com/js)", re.I)
LOOP_START = re.compile(r"\b(for\s*\(|while\s*\(|\.forEach\s*\(|\.map\s*\(|for\s+\w+\s+(in|of)\b|do\s*\{)")
NET_CALL = re.compile(r"\b(fetch\s*\(|axios(\.\w+)?\s*\(|\$\.(ajax|get|post|getJSON)\s*\(|XMLHttpRequest|http\.get\s*\(|https\.get\s*\(|got\s*\(|superagent)")
SQL_CALL = re.compile(r"(\.(query|execute|exec|raw|findOne|findById|find|findAll|get)\s*\(\s*[^)]*\b(SELECT|INSERT|UPDATE|DELETE)\b|\.(query|execute)\s*\(|\b(findOne|findById|findByPk|objects\.get|objects\.filter)\s*\()", re.I)
PY_NET = re.compile(r"\b(requests\.(get|post|put|delete|request)|urlopen|httpx\.(get|post)|session\.(get|post))\s*\(")
PY_SQL = re.compile(r"\b(cursor\.execute|\.execute\s*\(|session\.query|objects\.(get|filter)|\.fetchone\s*\()")


# ------------------------------------------------------------------ images
def image_size(p: Path):
    """(width, height) for PNG, GIF, JPEG and WebP, otherwise None."""
    try:
        with open(p, "rb") as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    try:
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", head[16:24])
        if head[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", head[6:10])
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            if head[12:16] == b"VP8X":
                w = int.from_bytes(head[24:27], "little") + 1
                h = int.from_bytes(head[27:30], "little") + 1
                return w, h
            if head[12:16] == b"VP8 ":
                return struct.unpack("<HH", head[26:30])
        if head[:2] == b"\xff\xd8":
            i = 2
            while i < len(head) - 9:
                if head[i] != 0xFF:
                    i += 1
                    continue
                marker = head[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", head[i + 5:i + 9])
                    return w, h
                seg = struct.unpack(">H", head[i + 2:i + 4])[0]
                i += 2 + seg
    except struct.error:
        return None
    return None


def is_animated_gif(p: Path) -> bool:
    try:
        data = p.read_bytes()[: 2 * 1024 * 1024]
    except OSError:
        return False
    return data[:3] == b"GIF" and (b"NETSCAPE2.0" in data or data.count(b"\x21\xf9\x04") > 1)


def webp_size(p: Path, quality: int = 80) -> int | None:
    """Size of the image re-encoded as WebP, measured with Pillow if it is installed (optional dependency)."""
    try:
        from PIL import Image
    except ImportError:
        return None
    import io
    try:
        with Image.open(p) as im:
            if getattr(im, "is_animated", False):
                return None
            im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
            buf = io.BytesIO()
            im.save(buf, "WEBP", quality=quality, method=4)
            return buf.tell()
    except Exception:  # unreadable, truncated or exotic image: keep the estimate
        return None


def _saving(fi, gain: float, measure: bool) -> str:
    if fi.ext in (".webp", ".avif"):
        return "Already in a modern format: resize it to the size it is displayed at, or lower its quality."
    w = webp_size(fi.abs) if measure else None
    if w is not None and w < fi.size:
        return (f"Measured: WebP at quality 80 weighs {w / KB:.0f} KB, {100 - w * 100 // fi.size}% less "
                f"({(fi.size - w) / KB:.0f} KB saved).")
    if w is not None:
        return "Measured: WebP at quality 80 would not be smaller; resize it to the size it is displayed at."
    return f"Rough saving with WebP/AVIF: ~{fi.size * gain / KB:.0f} KB ({int(gain * 100)}%)."


def _images(inv: Inventory) -> list[Finding]:
    out = []
    for fi in inv.by_kind("image"):
        if fi.ext == ".svg":
            continue
        dims = image_size(fi.abs)
        dim_txt = f" ({dims[0]}x{dims[1]} px)" if dims else ""
        if fi.size >= IMG_HEAVY:
            gain = 0.7 if fi.ext in (".png", ".bmp", ".tif", ".tiff", ".gif") else 0.3 if fi.ext in (".jpg", ".jpeg") else 0.15
            out.append(mk("green.image-heavy", fi, None,
                          f"{fi.size / KB:.0f} KB{dim_txt}. " + _saving(fi, gain, True),
                          snippet=f"(image file {fi.path}, {fi.size / KB:.0f} KB)",
                          severity="major" if fi.size >= IMG_VERY_HEAVY else "minor"))
        elif fi.ext in (".bmp", ".tif", ".tiff") or (fi.ext == ".png" and fi.size >= 100 * KB):
            out.append(mk("green.image-format", fi, None, f"{fi.ext}, {fi.size / KB:.0f} KB{dim_txt}. "
                          + _saving(fi, 0.7, True),
                          snippet=f"(image file {fi.path})"))
        if fi.ext == ".gif" and is_animated_gif(fi.abs):
            out.append(mk("green.gif", fi, None, f"Animated GIF, {fi.size / KB:.0f} KB.", snippet=f"(file {fi.path})"))
    return out


def _resolve(inv: Inventory, page: FileInfo, src: str) -> FileInfo | None:
    if not src or src.startswith(("http:", "https:", "data:", "//", "{", "$")):
        return None
    src = src.split("?")[0].split("#")[0]
    base = Path(page.path).parent
    cands = [(base / src).as_posix(), src.lstrip("/")]
    for prefix in ("public/", "static/", "src/", "assets/", "www/"):
        cands.append(prefix + src.lstrip("/"))
    for c in cands:
        c = str(Path(c).as_posix()).replace("/./", "/")
        parts = []
        for seg in c.split("/"):
            if seg == "..":
                if parts:
                    parts.pop()
            elif seg and seg != ".":
                parts.append(seg)
        hit = inv.get("/".join(parts))
        if hit:
            return hit
    return None


def _css_widths(inv: Inventory) -> dict[str, int]:
    """Display widths in px set in CSS for a class or an id (".logo { width: 120px }"), cached per inventory."""
    cached = getattr(inv, "_css_widths", None)
    if cached is not None:
        return cached
    from . import css as csslib
    from .markup import style_blocks
    texts = [f.text() for f in inv.by_kind("style") if not f.minified and f.text()]
    for f in inv.by_kind("markup"):
        if not f.minified and f.text():
            texts += [c for _, c in style_blocks(f.text())]
    widths: dict[str, int] = {}
    for css in texts:
        for sel, body, _ in csslib.rules(css):
            d = csslib.decls(body)
            m = re.fullmatch(r"(\d+(?:\.\d+)?)px", (d.get("width") or d.get("max-width") or "").strip())
            if not m:
                continue
            for part in sel.split(","):
                last = part.strip().split()[-1] if part.strip() else ""
                k = re.fullmatch(r"(?:img)?([.#][\w-]+)", last)
                if k:
                    widths[k.group(1)] = int(float(m.group(1)))
    inv._css_widths = widths
    return widths


def _markup(inv: Inventory, fi: FileInfo) -> list[Finding]:
    out = []
    text = fi.text()
    tags = scan_tags(text)
    imgs = [t for t in tags if t.name == "img" and not t.closing]
    for i, t in enumerate(imgs):
        src = t.get("src").lower().split("?")[0]
        if i >= 1 and "loading" not in t.attrs and not src.endswith((".svg", ".ico")) and not src.startswith("data:"):
            out.append(mk("green.lazy", fi, t.line, "Below-the-fold image loaded eagerly."))
        target = _resolve(inv, fi, t.get("src"))
        if target:
            dims = image_size(target.abs)
            try:
                w_disp = int(re.sub(r"\D", "", t.get("width")) or 0)
            except ValueError:
                w_disp = 0
            how = ""
            if not w_disp:
                cw = _css_widths(inv)
                keys = ["." + c for c in t.get("class").split()] + (["#" + t.get("id")] if t.get("id") else [])
                w_disp = next((cw[k] for k in keys if k in cw), 0)
                how = f" (width set in CSS on {next(k for k in keys if k in cw)})" if w_disp else ""
            if dims and w_disp and dims[0] > 2 * w_disp:
                out.append(mk("green.image-oversized", fi, t.line,
                              f"{target.path} is {dims[0]} px wide but displayed at {w_disp} px{how} "
                              f"(x{dims[0] / w_disp:.1f}; x2 at most is enough for high-density screens)."))
    for t in tags:
        if t.closing:
            continue
        if t.name in ("video", "audio") and "autoplay" in t.attrs:
            out.append(mk("green.autoplay", fi, t.line))
        if t.name == "iframe" and "loading" not in t.attrs:
            out.append(mk("green.lazy", fi, t.line, "Iframe loaded eagerly."))
    # fonts
    fams = set()
    for m in re.finditer(r"fonts\.googleapis\.com/css2?\?([^\"'\s>]+)", text):
        for fam in re.findall(r"family=([^&:]+)", m.group(1)):
            fams.update(x for x in fam.replace("+", " ").split("|") if x)
    if len(fams) > 2:
        m = re.search(r"fonts\.googleapis\.com", text)
        out.append(mk("green.fonts", fi, line_of(text, m.start()),
                      f"{len(fams)} Google Fonts families: {', '.join(sorted(fams))} (RWEB limit: 2)."))
    # third-party scripts
    an = [m for m in ANALYTICS.finditer(text)]
    kinds = {m.group(0).lower().split(".")[0].split("(")[0] for m in an}
    if len(kinds) > 1:
        out.append(mk("green.analytics", fi, line_of(text, an[0].start()),
                      f"{len(kinds)} analytics tools found (RWEB limit: 1)."))
    for m in SOCIAL.finditer(text):
        out.append(mk("green.third-party", fi, line_of(text, m.start()), f"Widget tiers : {m.group(0)}."))
    for off, js in script_blocks(text):
        out.extend(_js_text(fi, js, off, text))
    return out


# ------------------------------------------------------------------ JS / Python
def _loop_lines(lines: list[str]):
    """Yield (n, line, in_loop, loop_start_line) for brace-based code."""
    stack: list[tuple[int, int]] = []  # (depth when opened, line)
    depth = 0
    pending = None
    for n, line in enumerate(lines, 1):
        code = re.sub(r"//.*$", "", line)
        code = re.sub(r"(['\"`])(?:\\.|(?!\1).)*\1", "''", code)
        if LOOP_START.search(code):
            pending = n
        in_loop = bool(stack) or pending is not None and "{" not in code and ("=>" in code or code.rstrip().endswith(")"))
        yield n, line, bool(stack) or pending == n, stack[-1][1] if stack else pending
        for ch in code:
            if ch == "{":
                depth += 1
                if pending is not None:
                    stack.append((depth, pending))
                    pending = None
            elif ch == "}":
                if stack and stack[-1][0] == depth:
                    stack.pop()
                depth = max(0, depth - 1)
        if pending is not None and pending != n and code.strip().endswith(";"):
            pending = None
        _ = in_loop


# numeric constants of the repo's scripts (name -> value), to resolve setInterval(fn, CONFIG.refreshMs)
_CONSTANTS: dict[str, int] = {}


def _collect_constants(inv: Inventory) -> None:
    seen: dict[str, set] = {}
    for fi in inv.by_kind("script", "jsx", "markup"):
        if fi.minified or not fi.text():
            continue
        for m in re.finditer(r"\b([A-Za-z_$][\w$]*)['\"]?\s*[:=]\s*(\d{2,7})\s*[,;}\n]", fi.text()):
            seen.setdefault(m.group(1), set()).add(int(m.group(2)))
    _CONSTANTS.clear()
    _CONSTANTS.update({k: next(iter(v)) for k, v in seen.items() if len(v) == 1})  # ambiguous names are dropped


def _js_text(fi: FileInfo, js: str, base: int, full: str) -> list[Finding]:
    out = []
    lines = js.split("\n")
    first_line = line_of(full, base) if base else 1
    offset = first_line - 1
    reported = set()
    for n, line, in_loop, start in _loop_lines(lines):
        if in_loop and NET_CALL.search(line) and start not in reported:
            reported.add(start)
            out.append(mk("green.request-loop", fi, n + offset,
                          f"Network call on every iteration of the loop at line {start + offset}."))
        if in_loop and SQL_CALL.search(line) and NET_CALL.search(line) is None and ("sql" in line.lower() or "query" in line.lower() or "find" in line.lower()):
            out.append(mk("green.sql-loop", fi, n + offset, f"Query run inside the loop at line {start + offset}."))
    # interval written as a number, or as a constant defined elsewhere (CONFIG.refreshMs, REFRESH = 2000)
    intervals = [(m, int(m.group(1)), "") for m in re.finditer(r"setInterval\s*\((?:.|\n){0,400}?,\s*(\d+)\s*\)", js)]
    for m in re.finditer(r"setInterval\s*\((?:.|\n){0,400}?,\s*([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*\)\s*(?:;|$)",
                         js, re.M):
        name = m.group(1).split(".")[-1]
        if _CONSTANTS.get(name):
            intervals.append((m, _CONSTANTS[name], f" ({m.group(1)} = {_CONSTANTS[name]})"))
    for m, ms, how in intervals:
        body = m.group(0)
        if ms < 10000 and not NET_CALL.search(body):
            # setInterval(refresh, 1000): look for a network call in the named function
            fn = re.match(r"setInterval\s*\(\s*([A-Za-z_$][\w$]*)\s*,", body)
            d = re.search(r"(?:function\s+" + re.escape(fn.group(1)) + r"\s*\(|(?:const|let|var)\s+" + re.escape(fn.group(1))
                          + r"\s*=)", js) if fn else None
            if d and NET_CALL.search(js[d.start():d.start() + 800].split("\nfunction ")[0]):
                body = js[d.start():d.start() + 800]
        if ms < 10000 and NET_CALL.search(body):
            out.append(mk("green.polling", fi, line_of(js, m.start()) + offset,
                          f"Network request every {ms} ms{how}.", severity="major" if ms <= 5000 else None))
    for m in re.finditer(r"""import\s+(\*\s+as\s+\w+|\w+)\s+from\s+['"](lodash|underscore|moment|rxjs|date-fns|ramda)['"]|require\(\s*['"](lodash|underscore|jquery)['"]\s*\)""", js):
        out.append(mk("green.import-all", fi, line_of(js, m.start()) + offset,
                      "The whole library ends up in the bundle."))
    ids = {}
    for m in re.finditer(r"""document\.(getElementById|querySelector)\(\s*(['"][^'"]+['"])\s*\)""", js):
        ids.setdefault(m.group(2), []).append(m.start())
    for sel, offs in ids.items():
        if len(offs) >= 3:
            out.append(mk("green.dom-access", fi, line_of(js, offs[0]) + offset,
                          f"{sel} is looked up {len(offs)} times in the DOM."))
    for m in re.finditer(r"""\bSELECT\s+\*\s+FROM\b""", js, re.I):
        out.append(mk("green.select-star", fi, line_of(js, m.start()) + offset))
    for m in re.finditer(r"""express\.static\s*\(""", js):
        call = js[m.start():closing_paren(js, m.end() - 1)]
        if not re.search(r"maxAge|setHeaders|immutable", call):
            out.append(mk("green.cache", fi, line_of(js, m.start()) + offset,
                          "express.static without maxAge: no browser caching."))
    return out


def _python(fi: FileInfo) -> list[Finding]:
    out = []
    lines = fi.lines()
    loops: list[tuple[int, int]] = []  # (indentation, line)
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.strip().startswith("#"):
            continue
        ind = len(line) - len(line.lstrip())
        while loops and ind <= loops[-1][0]:
            loops.pop()
        if loops:
            if PY_NET.search(line):
                out.append(mk("green.request-loop", fi, n, f"HTTP request on every iteration (loop at line {loops[-1][1]})."))
            elif PY_SQL.search(line):
                out.append(mk("green.sql-loop", fi, n, f"Database query on every iteration (loop at line {loops[-1][1]})."))
        if re.match(r"\s*(async\s+)?(for|while)\b.*:\s*(#.*)?$", line):
            loops.append((ind, n))
        if re.search(r"""\bSELECT\s+\*\s+FROM\b""", line, re.I):
            out.append(mk("green.select-star", fi, n))
    return out


def _css(fi: FileInfo) -> list[Finding]:
    out = []
    text = fi.text()
    faces = re.findall(r"@font-face\s*\{[^}]*font-family\s*:\s*['\"]?([^;'\"]+)", text)
    imports = re.findall(r"fonts\.googleapis\.com/css2?\?family=([^\"')&]+)", text)
    fams = {f.strip().lower() for f in faces} | {f.split(":")[0].replace("+", " ").lower() for f in imports}
    if len(fams) > 2:
        m = re.search(r"@font-face|fonts\.googleapis", text)
        out.append(mk("green.fonts", fi, line_of(text, m.start()) if m else 1,
                      f"{len(fams)} font families downloaded: {', '.join(sorted(fams))} (RWEB limit: 2)."))
    inf = [m for m in re.finditer(r"animation(-iteration-count)?\s*:[^;]*\binfinite\b", text)]
    keyframes = re.findall(r"@(-webkit-)?keyframes\s+[\w-]+", text)
    if inf or len(keyframes) > 2:
        pos = inf[0].start() if inf else text.find("@keyframes")
        out.append(mk("green.animation", fi, line_of(text, pos),
                      f"{len(keyframes)} animations (@keyframes), {len(inf)} of them infinite (RWEB limit: 2 per page)."))
    return out


def _deps(inv: Inventory) -> list[Finding]:
    out = []
    for fi in inv.manifests():
        if Path(fi.path).name != "package.json":
            continue
        try:
            data = json.loads(fi.text() or "{}")
        except json.JSONDecodeError:
            continue
        lines = fi.lines()
        for dep in (data.get("dependencies") or {}):
            if dep in HEAVY_DEPS:
                ln = next((i for i, l in enumerate(lines, 1) if f'"{dep}"' in l), None)
                out.append(mk("green.heavy-dep", fi, ln, f"{dep}: lighter option: {HEAVY_DEPS[dep]}."))
    return out


def _served_assets(inv: Inventory) -> list[Finding]:
    out = []
    for fi in inv.by_kind("script", "style"):
        served = re.search(r"(^|/)(public|static|assets|www|wwwroot|htdocs)/", fi.path)
        if served and not fi.minified and fi.size > 30 * KB:
            out.append(mk("green.minify", fi, None, f"{fi.size / KB:.0f} KB served unminified.",
                          snippet=f"(file {fi.path})"))
    for fi in inv.by_kind("media"):
        if fi.size >= MEDIA_HEAVY:
            out.append(mk("green.media-heavy", fi, None, f"{fi.size / KB / KB:.1f} MB.", snippet=f"(file {fi.path})"))
    return out


def run(inv: Inventory) -> list[Finding]:
    out: list[Finding] = []
    out.extend(_images(inv))
    out.extend(_deps(inv))
    out.extend(_served_assets(inv))
    out.extend(server.run(inv, "green"))
    out.extend(infra.run(inv, "green"))
    _collect_constants(inv)
    for fi in inv.files:
        if fi.minified or not fi.is_text or not fi.text():
            continue
        if fi.kind in ("markup",):
            out.extend(_markup(inv, fi))
        elif fi.kind in ("script", "jsx"):
            out.extend(_js_text(fi, fi.text(), 0, fi.text()))
            if fi.kind == "jsx":
                out.extend(f for f in _markup(inv, fi) if f.rule in ("green.lazy", "green.autoplay", "green.image-oversized"))
        elif fi.kind == "python":
            out.extend(_python(fi))
        elif fi.kind == "style":
            out.extend(_css(fi))
    return out
