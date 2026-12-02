"""Tests of file classification."""

import pytest

from auditor.explore.classifier import FileClassifier
from auditor.explore.models import FileKind


@pytest.fixture
def classifier():
    """Provide a classifier."""
    return FileClassifier()


@pytest.mark.parametrize(
    "path, kind, language",
    [
        ("index.html", FileKind.MARKUP, "html"),
        ("src/App.tsx", FileKind.MARKUP, "typescript"),
        ("src/components/Card.vue", FileKind.MARKUP, "vue"),
        ("styles/main.SCSS", FileKind.STYLE, "scss"),
        ("server.js", FileKind.SCRIPT, "javascript"),
        ("app/main.py", FileKind.SCRIPT, "python"),
        ("db/schema.sql", FileKind.SCRIPT, "sql"),
        ("config/settings.yml", FileKind.CONFIG, "yaml"),
        ("tsconfig.json", FileKind.CONFIG, "json"),
        ("webpack.config.js", FileKind.CONFIG, "javascript"),
        ("vite.config.ts", FileKind.CONFIG, "typescript"),
        ("Dockerfile", FileKind.CONFIG, ""),
        ("Dockerfile.prod", FileKind.CONFIG, ""),
        (".env", FileKind.CONFIG, "dotenv"),
        (".env.production", FileKind.CONFIG, "dotenv"),
        ("package.json", FileKind.MANIFEST, "json"),
        ("requirements.txt", FileKind.MANIFEST, "text"),
        ("requirements-dev.txt", FileKind.MANIFEST, "text"),
        ("pom.xml", FileKind.MANIFEST, "xml"),
        ("Gemfile", FileKind.MANIFEST, ""),
        ("package-lock.json", FileKind.LOCKFILE, "json"),
        ("yarn.lock", FileKind.LOCKFILE, ""),
        ("assets/logo.PNG", FileKind.IMAGE, "png"),
        ("assets/icon.svg", FileKind.IMAGE, "svg"),
        ("fonts/inter.woff2", FileKind.FONT, "woff2"),
        ("media/intro.mp4", FileKind.MEDIA, "mp4"),
        ("README.md", FileKind.DOC, "markdown"),
        ("release.zip", FileKind.BINARY, "zip"),
        ("LICENSE", FileKind.OTHER, ""),
    ],
)
def test_classify(classifier, path, kind, language):
    assert classifier.classify(path) == (kind, language)


def test_php_with_html_is_markup(classifier):
    head = b"<?php echo 1; ?>\n<div class='x'>"
    assert classifier.classify("views/cart.php", head) == (FileKind.MARKUP, "php")


def test_php_without_html_is_script(classifier):
    assert classifier.classify("api/orders.php", b"<?php\n$id = $_GET['id'];") == (FileKind.SCRIPT, "php")


def test_binary_extension(classifier):
    assert classifier.is_binary_extension("a/b/photo.JPG")
    assert classifier.is_binary_extension("lib.so")
    assert not classifier.is_binary_extension("icon.svg")  # SVG is text and may contain scripts
    assert not classifier.is_binary_extension("index.html")
