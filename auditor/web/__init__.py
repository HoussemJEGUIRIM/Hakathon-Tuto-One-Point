"""Local web interface: audit history, local folders and secure uploads (``python -m auditor serve``).

Needs the ``web`` extra: ``pip install -e .[web]``.
"""

from auditor.web.app import WebSettings, create_app

__all__ = ["WebSettings", "create_app"]
