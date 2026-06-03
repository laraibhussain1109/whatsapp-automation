"""Command line interface for WhatsApp Excel broadcasts."""

from __future__ import annotations

import argparse
import csv
import json
import logging
from argparse import Namespace
from datetime import datetime
from pathlib import Path
from typing import Any

from .excel import Contact, load_contacts, render_message
from .sender import BroadcastResult, WhatsAppAutomationError, WhatsAppWebSender

DEFAULTS = {
    "default_region": "IN",
    "browser": "chrome",
    "profile_dir": ".whatsapp_profile",
    "timeout": 180,
    "delay": 5,
    "dry_run": False,
    "headless": False,
    "report": "broadcast_report.csv",
    "verbose": False,
}

CONFIG_KEYS = {
    "excel",
    "image",
    "message",
    "default_region",
    "browser",
    "profile_dir",
    "driver_path",
    "timeout",
    "delay",
    "dry_run",
    "headless",
    "report",
    "verbose",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Send a WhatsApp image broadcast to phone numbers stored in an Excel file.",
        epilog=(
            "Quick start: copy config.example.json to config.json, edit the file paths, "
            "then run `python run.py` from the project folder."
        ),
    )
    parser.add_argument("--config", help="Path to a JSON config file. Default when using run.py: config.json.")
    parser.add_argument("--excel", help="Path to .xlsx file with phone/mobile column.")
    parser.add_argument("--image", help="Path to image that will be attached to every WhatsApp message.")
    parser.add_argument(
        "--message",
        help="Caption/message template. Supports {name}, {phone}, and {row}. If omitted, the Excel message column is used.",
    )
    parser.add_argument(
        "--default-region",
        help="Region used for local phone numbers without a country code (default: IN). Use US, GB, AE, etc. as needed.",
    )
    parser.add_argument("--browser", choices=("chrome", "edge"), help="Browser to automate.")
    parser.add_argument(
        "--profile-dir",
        help="Dedicated browser profile directory. Scan the QR code once and it will be reused.",
    )
    parser.add_argument("--driver-path", help="Optional explicit path to chromedriver/msedgedriver.")
    parser.add_argument("--timeout", type=int, help="Seconds to wait for WhatsApp Web login/page elements (default: 180).")
    parser.add_argument("--delay", type=float, help="Seconds to wait between contacts.")
    parser.add_argument("--dry-run", action="store_true", default=None, help="Validate contacts and print what would be sent without opening WhatsApp.")
    parser.add_argument("--headless", action="store_true", default=None, help="Run browser headless. Not recommended for first login.")
    parser.add_argument("--report", help="CSV report path.")
    parser.add_argument("--verbose", action="store_true", default=None, help="Enable detailed logging.")
    return parser


def _load_config(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Config file not found: {path}. Copy config.example.json to config.json and edit it, "
            "or pass --excel and --image on the command line."
        )
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Config file must contain a JSON object")

    unknown_keys = sorted(set(data) - CONFIG_KEYS)
    if unknown_keys:
        raise ValueError(f"Unknown config key(s): {', '.join(unknown_keys)}")
    return data


def _merge_config(args: Namespace, config: dict[str, Any]) -> Namespace:
    for key, value in DEFAULTS.items():
        if getattr(args, key) is None:
            setattr(args, key, config.get(key, value))

    for key, value in config.items():
        if key not in DEFAULTS and getattr(args, key) is None:
            setattr(args, key, value)

    args.dry_run = bool(args.dry_run)
    args.headless = bool(args.headless)
    args.verbose = bool(args.verbose)
    return args


def _validate_args(parser: argparse.ArgumentParser, args: Namespace) -> None:
    missing = [name for name in ("excel", "image") if not getattr(args, name)]
    if missing:
        parser.error(
            f"missing required setting(s): {', '.join('--' + name for name in missing)}. "
            "Either pass them on the command line or put them in config.json."
        )


def _write_report(results: list[BroadcastResult], report_path: str | Path, *, dry_run: bool) -> None:
    path = Path(report_path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=("timestamp", "mode", "row", "phone", "name", "success", "detail"))
        writer.writeheader()
        timestamp = datetime.now().isoformat(timespec="seconds")
        for result in results:
            writer.writerow(
                {
                    "timestamp": timestamp,
                    "mode": "DRY_RUN_NOT_SENT" if dry_run else "LIVE_SEND",
                    "row": result.contact.row_number,
                    "phone": result.contact.phone,
                    "name": result.contact.name or "",
                    "success": result.success,
                    "detail": result.detail,
                }
            )


def _print_preview(contacts: list[Contact], message_template: str | None) -> None:
    print(f"Loaded {len(contacts)} contacts:")
    for contact in contacts[:5]:
        print(f"  row {contact.row_number}: {contact.phone} {contact.name or ''} -> {render_message(message_template, contact)!r}")
    if len(contacts) > 5:
        print(f"  ... and {len(contacts) - 5} more")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = _load_config(args.config) if args.config else {}
    args = _merge_config(args, config)
    _validate_args(parser, args)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s: %(message)s")

    contacts = load_contacts(args.excel, default_region=args.default_region)
    _print_preview(contacts, args.message)

    if args.dry_run:
        print("\n" + "=" * 72)
        print("DRY RUN MODE: no WhatsApp browser will open and no messages will be sent.")
        print("Set dry_run to false in config.json, or remove --dry-run, to actually broadcast.")
        print("=" * 72 + "\n")
        results = [
            BroadcastResult(contact, True, f"DRY RUN ONLY - not sent; message: {render_message(args.message, contact)!r}")
            for contact in contacts
        ]
    else:
        print("\nLIVE SEND MODE: WhatsApp Web will open and messages will be broadcast.")
        print("Close the browser window or press Ctrl+C immediately if this is not intended.\n")
        try:
            with WhatsAppWebSender(
                browser=args.browser,
                profile_dir=args.profile_dir,
                driver_path=args.driver_path,
                timeout=args.timeout,
                headless=args.headless,
            ) as sender:
                results = sender.broadcast(
                    contacts,
                    image_path=args.image,
                    message_template=args.message,
                    delay_seconds=args.delay,
                )
        except WhatsAppAutomationError as exc:
            print("\nERROR: WhatsApp did not start, so no messages were sent.")
            print(str(exc))
            print("\nTry this:")
            print("  1. Open https://web.whatsapp.com manually in the same browser and confirm it loads.")
            print("  2. If you see a QR code, scan it from WhatsApp on your phone.")
            print("  3. Increase `timeout` in config.json to 300 if your internet/browser is slow.")
            print("  4. Try changing `browser` in config.json to `edge` or `chrome`.")
            return 2

    _write_report(results, args.report, dry_run=args.dry_run)
    successes = sum(1 for result in results if result.success)
    failures = len(results) - successes
    if args.dry_run:
        print(f"Dry run complete. Would send: {successes}, Invalid/failed: {failures}. No messages were broadcast. Report: {args.report}")
    else:
        print(f"Broadcast finished. Successful sends: {successes}, Failed: {failures}. Report: {args.report}")
    return 0 if failures == 0 else 1
