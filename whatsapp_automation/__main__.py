"""Allow both supported module execution and accidental direct script execution.

Recommended commands from the project root:

    python run.py
    python -m whatsapp_automation --help

Some Windows users double-click or run this file directly from inside the
``whatsapp_automation`` folder. In that mode Python does not know this file is
part of a package, so the normal relative import would fail. The fallback below
adds the project root to ``sys.path`` and imports the package by name.
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__:
    from .cli import main
else:
    project_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project_root))
    from whatsapp_automation.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
