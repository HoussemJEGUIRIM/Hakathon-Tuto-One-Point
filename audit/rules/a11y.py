"""Accessibility rules (RGAA 4.1.2 / WCAG) for markup and CSS."""
from __future__ import annotations

import re

from ..findings import Finding
from ..inventory import FileInfo, Inventory
from . import css as csslib
from .cascade import Cascade
from . import mk
from .markup import inner_html, scan_tags, style_blocks, text_content

FIELD_TAGS = {"input", "select", "textarea"}
NO_LABEL_TYPES = {"hidden", "submit", "button", "reset", "image"}
INTERACTIVE = {"a", "button", "input", "select", "textarea", "summary", "details", "label", "option"}
CLICK_ATTRS = ("onclick", "onClick", "@click", "v-on:click", "(click)", "on:click")
GENERIC_LINKS = {"cliquez ici", "cliquer ici", "ici", "en savoir plus", "lire la suite", "plus", "suite",  # French sites too
                 "voir plus", "click here", "here", "read more", "more", "learn more", "lien", "link"}
# alt texts that are wrong in every context (RGAA 1.3): generic words and file names
GENERIC_ALTS = {"image", "img", "photo", "picture", "pic", "icon", "icone", "icône", "logo", "illustration",
                "visuel", "banner", "bannière", "banniere", "graphic", "untitled", "sans titre", "alt", "null"}
IMG_FILE = re.compile(r"^[\w.-]+\.(png|jpe?g|gif|svg|webp|avif|bmp|ico|tiff?)$", re.I)
CAMERA_NAME = re.compile(r"^(img|dsc|dscn|dcim|pxl|screenshot|capture)[ _-]?\d+", re.I)


def meaningless_alt(alt: str, src: str) -> str:
    """Return why an alt is meaningless whatever the context, or "" if it may be fine."""
    v = " ".join(alt.split()).strip(" .").lower()
    if not v or "{" in v or "$" in v:  # empty alt is valid for decorative images; skip templates
        return ""
    name = src.split("?")[0].split("#")[0].rsplit("/", 1)[-1].lower()
    stem = name.rsplit(".", 1)[0]
    # a bare stem can be a real word (alt="Contact" on contact.svg is fine): only flag stems that look like files
    if name and (v == name or (v == stem and re.search(r"[_\d]|-\w+-", stem))):
        return "it repeats the file name"
    if IMG_FILE.match(v) or CAMERA_NAME.match(v):
        return "it is a file name"
    if v in GENERIC_ALTS:
        return "it is a generic word"
    return ""


def _labels_for(tags) -> set[str]:
    return {t.get("for") or t.get("htmlfor") for t in tags if t.name == "label" and not t.closing} - {""}


def _inside(tag, tags, parent: str) -> bool:
    depth = 0
    for t in tags:
        if t.start >= tag.start:
            break
        if t.name == parent:
            depth += -1 if t.closing else (0 if t.selfclosing else 1)
    return depth > 0


# UI library components that already handle the keyboard (Angular Material, Ionic, Vuetify, PrimeNG...)
LIB_COMPONENTS = ("mat-", "ion-", "v-btn", "v-list-item", "v-chip", "el-button", "a-button", "p-button", "md-", "sl-", "fluent-")
INCLUDES = re.compile(r"<%[-=]?\s*include\b|\{%-?\s*(include|extends)\b|\{\{>|@include\b|@extends\b|th:(replace|insert)"
                      r"|<\?php\s+(include|require)|\{\{\s*template\b|<jsp:include|\{\{\s*partial\b")


def check_markup(fi: FileInfo, cascade=None) -> list[Finding]:
    text = fi.text()
    if not text:
        return []
    tags = scan_tags(text)
    out: list[Finding] = []
    label_ids = _labels_for(tags)
    is_document = any(t.name == "html" and not t.closing for t in tags)
    # templates that include a header partial may get <title> and <h1> from it
    has_includes = bool(INCLUDES.search(text))

    if is_document:
        html = next(t for t in tags if t.name == "html" and not t.closing)
        if not html.has("lang", "xml:lang"):
            out.append(mk("a11y.lang", fi, html.line))
        if not any(t.name == "title" and not t.closing for t in tags) and not has_includes:
            head = next((t for t in tags if t.name == "head" and not t.closing), html)
            out.append(mk("a11y.title", fi, head.line))

    headings = [t for t in tags if re.fullmatch(r"h[1-6]", t.name) and not t.closing]
    prev = 0
    for h in headings:
        lvl = int(h.name[1])
        if prev and lvl > prev + 1:
            out.append(mk("a11y.heading-order", fi, h.line,
                          f"Jumps from h{prev} to h{lvl}: level h{prev + 1} is skipped."))
        prev = lvl
    if is_document and headings and not has_includes and not any(h.name == "h1" for h in headings):
        out.append(mk("a11y.heading-h1", fi, headings[0].line))

    for t in tags:
        if t.closing:
            continue
        a = t.attrs
        hidden = a.get("aria-hidden") == "true" or a.get("role") in ("presentation", "none")
        if t.name == "input" and a.get("type", "").lower() == "password":
            onpaste = (a.get("onpaste", "") + a.get("onPaste", "")).replace(" ", "").lower()
            if "returnfalse" in onpaste or "preventdefault" in onpaste:
                out.append(mk("a11y.paste-blocked", fi, t.line,
                              "Paste is blocked: people using a password manager, or who cannot remember "
                              "the password, are locked out (WCAG 2.2, accessible authentication)."))
        if t.name == "img" and "alt" not in a and ":alt" not in a and not hidden:
            out.append(mk("a11y.img-alt", fi, t.line, f"Image \"{a.get('src', a.get(':src', '?'))[:80]}\" has no alt attribute."))
        elif t.name == "img" and "alt" in a and not hidden and (why := meaningless_alt(a["alt"], a.get("src", ""))):
            out.append(mk("a11y.img-alt-meaningless", fi, t.line,
                          f"alt=\"{a['alt'][:60]}\" on \"{a.get('src', '?')[:80]}\": {why}."))
        elif t.name == "area" and "alt" not in a:
            out.append(mk("a11y.img-alt", fi, t.line, "Image map area without alt."))
        elif t.name in FIELD_TAGS:
            typ = a.get("type", "text").lower()
            if typ in NO_LABEL_TYPES:
                continue
            labelled = (a.get("id") and a.get("id") in label_ids) or t.has(
                "aria-label", "aria-labelledby", "title", ":aria-label", "[attr.aria-label]", "[aria-label]",
                "[attr.aria-labelledby]", "v-bind:aria-label") or _inside(t, tags, "label") \
                or _inside(t, tags, "mat-form-field")  # Angular Material: mat-label or floating placeholder
            if not labelled:
                det = "A placeholder is not a label." if "placeholder" in a else ""
                out.append(mk("a11y.input-label", fi, t.line, det))
        elif t.name == "a" and not t.selfclosing:
            inner = inner_html(text, t, tags)
            txt = text_content(inner)
            alts = " ".join(m.group(1) for m in re.finditer(r"alt\s*=\s*[\"']([^\"']*)[\"']", inner))
            name = (txt + " " + alts).strip()
            if not name and not t.has("aria-label", "aria-labelledby", "title"):
                out.append(mk("a11y.link-name", fi, t.line))
            elif txt.lower().strip(" .…!→>") in GENERIC_LINKS and not t.has("aria-label", "title"):
                out.append(mk("a11y.link-generic", fi, t.line, f"Link text: \"{txt}\"."))
        elif t.name == "button" and not t.selfclosing:
            inner = inner_html(text, t, tags)
            alts = re.findall(r"alt\s*=\s*[\"']([^\"']+)[\"']", inner)
            if not text_content(inner) and not alts and not t.has("aria-label", "aria-labelledby", "title"):
                out.append(mk("a11y.button-name", fi, t.line))
        elif t.name == "iframe" and not t.has("title", "aria-label"):
            out.append(mk("a11y.iframe-title", fi, t.line))
        elif t.name in ("video", "audio") and "autoplay" in a and "controls" not in a:
            out.append(mk("a11y.autoplay", fi, t.line))
        elif t.name in ("marquee", "blink"):
            out.append(mk("a11y.obsolete", fi, t.line))
        elif t.name == "meta" and a.get("name", "").lower() == "viewport":
            c = a.get("content", "").replace(" ", "").lower()
            if "user-scalable=no" in c or "user-scalable=0" in c or re.search(r"maximum-scale=1(\.0)?(,|$)", c):
                out.append(mk("a11y.zoom", fi, t.line))

        if t.name not in INTERACTIVE and not t.name.startswith(LIB_COMPONENTS) and any(k in a for k in CLICK_ATTRS):
            keyh = any(k.lower().startswith(("onkey", "@key", "v-on:key", "(key")) for k in a)
            role_ok = a.get("role") in ("button", "link", "checkbox", "tab", "menuitem", "switch", "option")
            if not ("tabindex" in a and role_ok and keyh):
                missing = [m for m, ok in (("tabindex", "tabindex" in a), ("role", role_ok), ("key handler", keyh)) if not ok]
                out.append(mk("a11y.keyboard", fi, t.line,
                              f"<{t.name}> handles clicks but is not a native button or link "
                              f"(missing: {', '.join(missing)})."))
        ti = a.get("tabindex", "").strip("{} ")
        if ti.isdigit() and int(ti) > 0:
            out.append(mk("a11y.tabindex", fi, t.line))

        style = a.get("style", "")
        if style:
            out.extend(_inline_style(fi, t.line, style))

    for off, css in style_blocks(text):
        out.extend(check_css_text(fi, css, off, text, cascade))
    out.extend(_tables(fi, text, tags))
    out.extend(_autofill(fi, tags))
    return out


def _tables(fi, text, tags) -> list[Finding]:
    """RGAA 5.6: a data table (2 rows or more) needs header cells."""
    out = []
    for t in tags:
        if t.name != "table" or t.closing or t.get("role") in ("presentation", "none"):
            continue
        inner = inner_html(text, t, tags)
        if len(re.findall(r"<tr\b", inner, re.I)) >= 2 and not re.search(r"<th\b|role=[\"']?(columnheader|rowheader)",
                                                                          inner, re.I):
            out.append(mk("a11y.table-headers", fi, t.line,
                          "The table has no <th>: screen readers cannot tell which column a cell belongs to."))
    return out


# RGAA 11.13 / WCAG 1.3.5: personal data fields (English and French names) and the autocomplete value they need
AUTOFILL = [
    (re.compile(r"e-?mail|courriel", re.I), "email"),
    (re.compile(r"\b(tel|phone|telephone|téléphone|mobile|portable)\b|^tel", re.I), "tel"),
    (re.compile(r"first.?name|given|pr[eé]nom", re.I), "given-name"),
    (re.compile(r"last.?name|family|surname|nom.?de.?famille|^nom$|^name$|full.?name|nom.?complet", re.I), "name"),
    (re.compile(r"street|address|adresse|^rue$", re.I), "street-address"),
    (re.compile(r"postal|zip|^cp$|code.?postal", re.I), "postal-code"),
    (re.compile(r"^(city|ville|town)$", re.I), "address-level2"),
    (re.compile(r"birth|naissance|bday|^dob$", re.I), "bday"),
    (re.compile(r"^(country|pays)$", re.I), "country-name"),
]
NO_AUTOFILL_TYPES = {"hidden", "password", "submit", "button", "reset", "checkbox", "radio", "file", "image",
                     "range", "color", "search"}


def _autofill(fi, tags) -> list[Finding]:
    """One finding per form: the personal data fields that have no (or an 'off') autocomplete value."""
    out, form_line, missing = [], None, []

    def flush():
        # one ambiguous field alone ("name" of a product, "address" of a server) is not enough: report the form
        # when it has two personal fields, or a field typed email/tel
        if len(missing) >= 2 or any(typed for *_, typed in missing):
            if any(v == "given-name" for _, _, v, _ in missing):  # "nom" next to "prénom" is the family name
                missing[:] = [(l, k, "family-name" if v == "name" else v, ty) for l, k, v, ty in missing]
            out.append(mk("a11y.autocomplete", fi, missing[0][0],
                          "Fields without autocomplete: " + ", ".join(f"{n} ({v})" for _, n, v, _ in missing[:8]) + "."))
        missing.clear()

    for t in tags:
        if t.name == "form":
            flush()
            form_line = None if t.closing else t.line
            continue
        if t.closing or t.name not in ("input", "select", "textarea"):
            continue
        typ = t.get("type", "text").lower()
        if typ in NO_AUTOFILL_TYPES or t.get("autocomplete", "off").lower() not in ("off", ""):
            continue
        key = t.get("name") or t.get("id") or ""
        need = "email" if typ == "email" else "tel" if typ == "tel" else next(
            (v for rx, v in AUTOFILL if key and rx.search(key)), None)
        if need:
            missing.append((t.line, key or typ, need, typ in ("email", "tel")))
    _ = form_line
    flush()
    return out


def _inline_style(fi, line, style):
    d = csslib.decls(style)
    fg, bg = csslib.parse_color(d.get("color", "")), csslib.parse_color(d.get("background-color", "") or d.get("background", ""))
    if fg and bg:
        r = csslib.contrast(fg, bg)
        threshold = 3.0 if csslib.is_large_text(d) else 4.5
        if r < threshold:
            return [mk("a11y.contrast", fi, line, f"Ratio {r:.2f}:1 (minimum {threshold}:1), inline style.")]
    return []


_INTERACTIVE_SEL = re.compile(r"(^|[\s,>+~])(a|button|input|select|summary)\b|\[role=[\"']?(button|link|checkbox|tab)|"
                             r"\.(btn|button|icon-btn|close|toggle|menu-btn|burger|pagination|page-link|chip)\b", re.I)


def check_css_text(fi: FileInfo, css: str, base: int, full: str, cascade=None) -> list[Finding]:
    out = []
    for line, sel, ratio, threshold, fg, bg, where in csslib.low_contrast_rules(css, base, full, cascade):
        sev = "major" if ratio < 3 else "minor"
        out.append(mk("a11y.contrast", fi, line,
                      f"\"{sel[:60]}\": text rgb{fg} on rgb{bg}{f' ({where})' if where else ''}, "
                      f"ratio {ratio:.2f}:1 (minimum {threshold}:1).",
                      severity=sev, confidence="medium" if where else "high"))
    # WCAG 2.2 2.5.8: targets of at least 24 x 24 px (only explicit px sizes are checked)
    for sel, body, off in csslib.rules(css):
        if not _INTERACTIVE_SEL.search(sel):
            continue
        d = csslib.decls(body)
        small = []
        for prop in ("width", "height"):
            v = d.get(f"min-{prop}") or d.get(prop) or ""
            m = re.fullmatch(r"(\d+(?:\.\d+)?)px", v.replace("!important", "").strip())
            if m and float(m.group(1)) < 24:
                small.append(f"{prop} {m.group(1)} px")
        if small and not any(k.startswith("padding") for k in d):
            from ..util import line_of
            out.append(mk("a11y.target-size", fi, line_of(full, base + off),
                          f"\"{sel[:60]}\": {', '.join(small)}, below 24 x 24 px.", confidence="medium"))
    has_focus_style = re.search(
        r":focus(-visible|-within)?[^{]*\{[^}]*(outline\s*:(?!\s*(none|0)\b)[^;]+|box-shadow\s*:|border[\w-]*\s*:)", css)
    for m in re.finditer(r"outline\s*:\s*(none|0)\b", css):
        if not has_focus_style:
            from ..util import line_of
            out.append(mk("a11y.focus-visible", fi, line_of(full, base + m.start())))
    return out


def page_background(inv: Inventory):
    """Background declared on html/body in the repo's CSS (stylesheets first, then style blocks)."""
    for fi in inv.by_kind("style"):
        if not fi.minified and fi.text():
            bg = csslib.page_background(fi.text())
            if bg:
                return bg
    for fi in inv.by_kind("markup"):
        if not fi.minified and fi.text():
            for _, css in style_blocks(fi.text()):
                bg = csslib.page_background(css)
                if bg:
                    return bg
    return None


def run(inv: Inventory) -> list[Finding]:
    out: list[Finding] = []
    cascade = Cascade(inv, page_background(inv))
    for fi in inv.by_kind("markup", "jsx"):
        if fi.minified:
            continue
        out.extend(check_markup(fi, cascade))
    for fi in inv.by_kind("style"):
        if fi.minified or not fi.text():
            continue
        out.extend(check_css_text(fi, fi.text(), 0, fi.text(), cascade))
    return out
