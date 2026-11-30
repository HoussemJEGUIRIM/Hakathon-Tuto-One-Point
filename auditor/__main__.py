"""Entry point for ``python -m auditor``."""

from auditor.cli import main

# Required on Windows: `spawn` worker processes (step 03) re-import this module.
if __name__ == "__main__":
    raise SystemExit(main())
