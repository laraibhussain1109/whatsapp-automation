"""Friendly project launcher.

Usage:
    1. Copy config.example.json to config.json.
    2. Edit config.json with your Excel file, image file, and message.
    3. Run: python run.py

You can also pass normal CLI options here, for example:
    python run.py --dry-run
    python run.py --config my-campaign.json
"""

from __future__ import annotations

import sys
from pathlib import Path

from whatsapp_automation.cli import main

DEFAULT_CONFIG = Path("config.json")
EXAMPLE_CONFIG = Path("config.example.json")


def _print_missing_config_help() -> int:
    print("WhatsApp Automation is installed in this folder, but config.json was not found.\n")
    print("Start it like this:")
    print("  1. Copy config.example.json to config.json")
    print("  2. Edit config.json with your Excel file path, image file path, and message")
    print("  3. Put your contacts in the Excel file")
    print("  4. Run: python run.py")
    print("\nYou can test without sending by setting dry_run to true in config.json, or by running:")
    print("  python run.py --dry-run")
    if EXAMPLE_CONFIG.exists():
        print(f"\nExample config file: {EXAMPLE_CONFIG.resolve()}")
    return 2


if __name__ == "__main__":
    if len(sys.argv) == 1:
        if not DEFAULT_CONFIG.exists():
            raise SystemExit(_print_missing_config_help())
        raise SystemExit(main(["--config", str(DEFAULT_CONFIG)]))

    if "--config" not in sys.argv and DEFAULT_CONFIG.exists():
        raise SystemExit(main(["--config", str(DEFAULT_CONFIG), *sys.argv[1:]]))

    raise SystemExit(main(sys.argv[1:]))
