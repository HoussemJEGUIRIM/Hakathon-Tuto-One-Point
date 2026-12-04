"""Repository inventory: files, kinds, sizes, dependency manifests."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

IGNORED_DIRS = {
    ".git", "node_modules", "bower_components", "vendor", "dist", "build", "out", ".next", ".nuxt",
    "coverage", "__pycache__", ".idea", ".vscode", ".cache", "target",
    ".pytest_cache", ".mypy_cache", ".tox", ".gradle", ".terraform", ".opencode",
}

KINDS = {
    "markup": {".html", ".htm", ".xhtml", ".php", ".ejs", ".hbs", ".handlebars", ".njk", ".twig",
               ".jinja", ".jinja2", ".j2", ".erb", ".cshtml", ".razor", ".vue", ".svelte", ".astro", ".jsp"},
    "jsx": {".jsx", ".tsx"},
    "script": {".js", ".mjs", ".cjs", ".ts", ".mts", ".cts"},
    "style": {".css", ".scss", ".sass", ".less"},
    "python": {".py"},
    "backend": {".rb", ".java", ".go", ".cs", ".kt", ".rs", ".scala", ".pl", ".lua"},
    "config": {".json", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".env", ".properties", ".xml",
               ".tf", ".htaccess", ".sql", ".sh", ".bash", ".ps1", ".bat"},
    "image": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".tif", ".tiff", ".svg", ".ico"},
    "font": {".woff", ".woff2", ".ttf", ".otf", ".eot"},
    "media": {".mp4", ".webm", ".mov", ".avi", ".mkv", ".mp3", ".wav", ".ogg", ".flac", ".pdf"},
    "doc": {".md", ".txt", ".rst", ".adoc"},
}
SPECIAL_NAMES = {"dockerfile": "config", "makefile": "config", "procfile": "config", ".env": "config",
                 "nginx.conf": "config", ".htaccess": "config"}
MANIFESTS = {"package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "requirements.txt",
             "pyproject.toml", "poetry.lock", "Pipfile", "Pipfile.lock", "composer.json", "composer.lock",
             "Gemfile", "Gemfile.lock", "go.mod", "go.sum", "pom.xml", "build.gradle", "Cargo.toml", "Cargo.lock"}
TEXT_KINDS = {"markup", "jsx", "script", "style", "python", "backend", "config", "doc"}
MAX_TEXT_BYTES = 1_500_000


@dataclass
class FileInfo:
    path: str            # relatif, style POSIX
    abs: Path
    kind: str
    size: int
    ext: str
    minified: bool = False
    _text: str | None = field(default=None, repr=False)

    @property
    def is_text(self) -> bool:
        return self.kind in TEXT_KINDS or (self.kind == "image" and self.ext == ".svg")

    def text(self) -> str:
        if self._text is None:
            if self.size > MAX_TEXT_BYTES:
                self._text = ""
            else:
                try:
                    self._text = self.abs.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    self._text = ""
        return self._text

    def lines(self) -> list[str]:
        return self.text().split("\n")


@dataclass
class Inventory:
    root: Path
    files: list[FileInfo]
    ignored: list[str] = field(default_factory=list)   # skipped directories, listed in the coverage section
    _index: dict | None = field(default=None, repr=False)

    def by_kind(self, *kinds: str) -> list[FileInfo]:
        return [f for f in self.files if f.kind in kinds]

    def get(self, rel: str) -> FileInfo | None:
        if self._index is None:
            self._index = {f.path: f for f in self.files}
        return self._index.get(rel)

    def manifests(self) -> list[FileInfo]:
        return [f for f in self.files if Path(f.path).name in MANIFESTS]

    def summary(self) -> dict:
        kinds: dict[str, dict] = {}
        for f in self.files:
            k = kinds.setdefault(f.kind, {"files": 0, "bytes": 0})
            k["files"] += 1
            k["bytes"] += f.size
        return {
            "files": len(self.files),
            "bytes": sum(f.size for f in self.files),
            "by_kind": kinds,
            "manifests": [f.path for f in self.manifests()],
        }

    def tree(self, max_entries: int = 150) -> str:
        paths = sorted(f.path for f in self.files)
        out = paths[:max_entries]
        if len(paths) > max_entries:
            out.append(f"... ({len(paths) - max_entries} more files)")
        return "\n".join(out)


def classify(name: str, ext: str) -> str:
    low = name.lower()
    if low in SPECIAL_NAMES:
        return SPECIAL_NAMES[low]
    if low.startswith(".env"):
        return "config"
    for kind, exts in KINDS.items():
        if ext in exts:
            return kind
    return "other"


def looks_minified(fi: FileInfo) -> bool:
    if ".min." in fi.path or fi.path.endswith((".bundle.js", ".chunk.js")):
        return True
    if fi.kind not in ("script", "style") or fi.size < 5000:
        return False
    t = fi.text()
    lines = t.count("\n") + 1
    return len(t) / lines > 400


VENV_NAMES = {".venv", "venv", "env", ".env"}
VENV_MARKERS = ("pyvenv.cfg", "bin/activate", "Scripts/activate")


def build_inventory(root: Path, extra_ignores: list[str] | None = None) -> Inventory:
    root = root.resolve()
    ignores = IGNORED_DIRS | set(extra_ignores or [])
    files: list[FileInfo] = []
    ignored: list[str] = []
    def skip(dirpath: str, d: str) -> bool:
        # "env" and "venv" are only skipped when they are Python virtualenvs (NodeGoat keeps config in config/env)
        return d in ignores or (d in VENV_NAMES and any((Path(dirpath) / d / m).exists() for m in VENV_MARKERS))

    for dirpath, dirnames, filenames in os.walk(root):
        for d in dirnames:
            if skip(dirpath, d) and d != ".git":
                ignored.append((Path(dirpath) / d).relative_to(root).as_posix())
        dirnames[:] = sorted(d for d in dirnames if not skip(dirpath, d))
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.is_symlink():
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            ext = p.suffix.lower()
            rel = p.relative_to(root).as_posix()
            fi = FileInfo(path=rel, abs=p, kind=classify(name, ext), size=size, ext=ext)
            fi.minified = looks_minified(fi)
            files.append(fi)
    return Inventory(root=root, files=files, ignored=ignored)
