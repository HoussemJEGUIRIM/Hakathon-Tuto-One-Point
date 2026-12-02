"""File classification by name, extension and, for ambiguous cases, first bytes."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from auditor.explore.models import FileKind

MANIFEST_NAMES = frozenset({
    "package.json", "pyproject.toml", "composer.json", "pom.xml", "gemfile", "go.mod",
    "build.gradle", "build.gradle.kts", "pipfile", "setup.py", "setup.cfg",
})
_REQUIREMENTS_RE = re.compile(r"^requirements([-_.][\w.-]+)?\.txt$")

LOCKFILE_NAMES = frozenset({
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb",
    "poetry.lock", "pipfile.lock", "uv.lock", "pdm.lock", "composer.lock", "gemfile.lock", "go.sum",
})

CONFIG_NAMES = frozenset({
    "dockerfile", "docker-compose.yml", "docker-compose.yaml", ".htaccess", "nginx.conf",
    "makefile", "procfile", ".npmrc", ".babelrc", ".eslintrc", ".prettierrc", ".browserslistrc",
})
_TOOL_CONFIG_RE = re.compile(r"\.config\.(js|cjs|mjs|ts|mts|cts)$")

_EXTENSIONS: dict[str, tuple[FileKind, str]] = {
    # markup and templates
    ".html": (FileKind.MARKUP, "html"), ".htm": (FileKind.MARKUP, "html"),
    ".xhtml": (FileKind.MARKUP, "html"), ".jsx": (FileKind.MARKUP, "javascript"),
    ".tsx": (FileKind.MARKUP, "typescript"), ".vue": (FileKind.MARKUP, "vue"),
    ".svelte": (FileKind.MARKUP, "svelte"), ".twig": (FileKind.MARKUP, "twig"),
    ".hbs": (FileKind.MARKUP, "handlebars"), ".handlebars": (FileKind.MARKUP, "handlebars"),
    ".ejs": (FileKind.MARKUP, "ejs"), ".erb": (FileKind.MARKUP, "erb"),
    ".jinja": (FileKind.MARKUP, "jinja"), ".j2": (FileKind.MARKUP, "jinja"),
    # styles
    ".css": (FileKind.STYLE, "css"), ".scss": (FileKind.STYLE, "scss"),
    ".sass": (FileKind.STYLE, "sass"), ".less": (FileKind.STYLE, "less"),
    ".styl": (FileKind.STYLE, "stylus"),
    # scripts and source code
    ".js": (FileKind.SCRIPT, "javascript"), ".mjs": (FileKind.SCRIPT, "javascript"),
    ".cjs": (FileKind.SCRIPT, "javascript"), ".ts": (FileKind.SCRIPT, "typescript"),
    ".mts": (FileKind.SCRIPT, "typescript"), ".cts": (FileKind.SCRIPT, "typescript"),
    ".py": (FileKind.SCRIPT, "python"), ".java": (FileKind.SCRIPT, "java"),
    ".kt": (FileKind.SCRIPT, "kotlin"), ".rb": (FileKind.SCRIPT, "ruby"),
    ".go": (FileKind.SCRIPT, "go"), ".cs": (FileKind.SCRIPT, "csharp"),
    ".rs": (FileKind.SCRIPT, "rust"), ".c": (FileKind.SCRIPT, "c"), ".h": (FileKind.SCRIPT, "c"),
    ".cpp": (FileKind.SCRIPT, "cpp"), ".hpp": (FileKind.SCRIPT, "cpp"),
    ".swift": (FileKind.SCRIPT, "swift"), ".sh": (FileKind.SCRIPT, "shell"),
    ".bash": (FileKind.SCRIPT, "shell"), ".ps1": (FileKind.SCRIPT, "powershell"),
    ".sql": (FileKind.SCRIPT, "sql"),
    # configuration
    ".yml": (FileKind.CONFIG, "yaml"), ".yaml": (FileKind.CONFIG, "yaml"),
    ".json": (FileKind.CONFIG, "json"), ".toml": (FileKind.CONFIG, "toml"),
    ".ini": (FileKind.CONFIG, "ini"), ".cfg": (FileKind.CONFIG, "ini"),
    ".conf": (FileKind.CONFIG, "conf"), ".properties": (FileKind.CONFIG, "properties"),
    ".xml": (FileKind.CONFIG, "xml"),
    # assets
    ".png": (FileKind.IMAGE, "png"), ".jpg": (FileKind.IMAGE, "jpeg"),
    ".jpeg": (FileKind.IMAGE, "jpeg"), ".gif": (FileKind.IMAGE, "gif"),
    ".bmp": (FileKind.IMAGE, "bmp"), ".tif": (FileKind.IMAGE, "tiff"),
    ".tiff": (FileKind.IMAGE, "tiff"), ".ico": (FileKind.IMAGE, "ico"),
    ".webp": (FileKind.IMAGE, "webp"), ".avif": (FileKind.IMAGE, "avif"),
    ".svg": (FileKind.IMAGE, "svg"),
    ".woff": (FileKind.FONT, "woff"), ".woff2": (FileKind.FONT, "woff2"),
    ".ttf": (FileKind.FONT, "ttf"), ".otf": (FileKind.FONT, "otf"), ".eot": (FileKind.FONT, "eot"),
    ".mp4": (FileKind.MEDIA, "mp4"), ".webm": (FileKind.MEDIA, "webm"),
    ".mov": (FileKind.MEDIA, "mov"), ".avi": (FileKind.MEDIA, "avi"),
    ".mp3": (FileKind.MEDIA, "mp3"), ".wav": (FileKind.MEDIA, "wav"),
    ".ogg": (FileKind.MEDIA, "ogg"),
    # documentation
    ".md": (FileKind.DOC, "markdown"), ".rst": (FileKind.DOC, "rst"),
    ".txt": (FileKind.DOC, "text"), ".adoc": (FileKind.DOC, "asciidoc"),
}

BINARY_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".ico", ".webp", ".avif",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp4", ".webm", ".mov", ".avi", ".mp3", ".wav", ".ogg",
    ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".jar", ".war",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".class", ".pyc", ".o", ".a",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".psd", ".sqlite", ".db",
})

_HTML_TAG_RE = re.compile(rb"<\s*(html|head|body|div|span|form|input|img|a|p|ul|table|section)\b", re.I)


class FileClassifier:
    """Classify files by name and extension; PHP is split into markup or script by its content."""

    def classify(self, path: str, head: bytes = b"") -> tuple[FileKind, str]:
        """Return the kind and language of a file.

        Args:
            path: POSIX path of the file.
            head: First bytes of the file, used for ambiguous extensions (``.php``).

        Returns:
            The file kind and its language (``""`` when unknown).
        """
        posix = PurePosixPath(path)
        name = posix.name.lower()
        ext = posix.suffix.lower()

        if name in LOCKFILE_NAMES:
            return FileKind.LOCKFILE, _EXTENSIONS.get(ext, (FileKind.OTHER, ""))[1]
        if name in MANIFEST_NAMES or _REQUIREMENTS_RE.match(name):
            return FileKind.MANIFEST, _EXTENSIONS.get(ext, (FileKind.OTHER, ""))[1]
        if name == ".env" or name.startswith(".env."):
            return FileKind.CONFIG, "dotenv"
        if name in CONFIG_NAMES or name.startswith("dockerfile"):
            return FileKind.CONFIG, _EXTENSIONS.get(ext, (FileKind.OTHER, ""))[1]
        if _TOOL_CONFIG_RE.search(name):
            return FileKind.CONFIG, "typescript" if ext in {".ts", ".mts", ".cts"} else "javascript"
        if ext == ".php":
            return (FileKind.MARKUP if _HTML_TAG_RE.search(head) else FileKind.SCRIPT), "php"
        if ext in _EXTENSIONS:
            return _EXTENSIONS[ext]
        if ext in BINARY_EXTENSIONS:
            return FileKind.BINARY, ext.lstrip(".")
        return FileKind.OTHER, ""

    @staticmethod
    def is_binary_extension(path: str) -> bool:
        """Return whether the extension is a known binary format, so the file need not be read."""
        return PurePosixPath(path).suffix.lower() in BINARY_EXTENSIONS
