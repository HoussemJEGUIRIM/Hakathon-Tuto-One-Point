"""Sphinx configuration for the auditor documentation.

Build locally with ``sphinx-build -W -b html docs docs/_build/html``.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent
ROOT = DOCS_DIR.parent
sys.path.insert(0, str(ROOT))

# The architecture notes live in ``architecture/`` at the repository root (they are read on GitHub
# too). Sphinx only reads files under ``docs/``, so they are copied here on every build; the copy is
# ignored by git. Relative links between the notes keep working since they stay in one directory.
_ARCHITECTURE_SRC = ROOT / "architecture"
_ARCHITECTURE_DST = DOCS_DIR / "architecture"
shutil.rmtree(_ARCHITECTURE_DST, ignore_errors=True)
_ARCHITECTURE_DST.mkdir()
for note in sorted(_ARCHITECTURE_SRC.glob("*.md")):
    shutil.copy2(note, _ARCHITECTURE_DST / note.name)

# -- Project -------------------------------------------------------------------------------------

project = "auditor"
author = "Équipe auditor"
copyright = "2026, Équipe auditor"  # noqa: A001 - name required by Sphinx
release = "0.1.0"
language = "fr"

# -- General -------------------------------------------------------------------------------------

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "myst_parser",
    "sphinxcontrib.mermaid",
]

source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
exclude_patterns = ["_build"]

# -- API reference (autodoc + autosummary + napoleon) ---------------------------------------------

autosummary_generate = True
autosummary_imported_members = False
autodoc_default_options = {
    "members": True,
    "show-inheritance": True,
    "member-order": "bysource",
    # Packages re-export their classes through ``__all__``: document each object only in the module
    # that defines it, so that cross-references have a single target.
    "ignore-module-all": True,
}
autodoc_typehints = "description"
autodoc_typehints_description_target = "documented_params"
autodoc_class_signature = "separated"

napoleon_google_docstring = True
napoleon_numpy_docstring = False
napoleon_use_ivar = True  # "Attributes:" as :ivar: fields, so they never clash with autodoc entries
napoleon_attr_annotations = True

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

# Type aliases and third-party types that intersphinx cannot resolve are not worth a warning.
nitpicky = False

# -- Markdown (MyST) and diagrams ----------------------------------------------------------------

myst_enable_extensions = ["colon_fence", "deflist"]
myst_heading_anchors = 3
myst_fence_as_directive = ["mermaid"]
mermaid_version = "11.4.1"

# -- HTML ----------------------------------------------------------------------------------------

html_theme = "furo"
html_title = "auditor — documentation"
html_static_path: list[str] = []
html_show_sourcelink = False
