"""Command line interface for WhatsApp Excel broadcasts."""

from __future__ import annotations

import argparse
import csv
import logging
from datetime import datetime
from pathlib import Path

from .excel import Contact, load_contacts, render_message
from .sender import BroadcastResult, WhatsAppWebSender


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Send a WhatsApp image broadcast to phone numbers stored in an Excel file.",
    )
    parser.add_argument("--excel", required=True, help="Path to .xlsx file with phone/mobile column.")
    parser.add_argument("--image", required=True, help="Path to image that will be attached to every WhatsApp message.")
    parser.add_argument(
        "--message",
        help="Caption/message template. Supports {name}, {phone}, and {row}. If omitted, the Excel message column is used.",
    )
    parser.add_argument(
        "--default-region",
        default="IN",
        help="Region used for local phone numbers without a country code (default: IN). Use US, GB, AE, etc. as needed.",
    )
    parser.add_argument("--browser", choices=("chrome", "edge"), default="chrome", help="Browser to automate.")
    parser.add_argument(
        "--profile-dir",
        default=".whatsapp_profile",
        help="Dedicated browser profile directory. Scan the QR code once and it will be reused.",
    )
    parser.add_argument("--driver-path", help="Optional explicit path to chromedriver/msedgedriver.")
    parser.add_argument("--timeout", type=int, default=60, help="Seconds to wait for WhatsApp Web elements.")
    parser.add_argument("--delay", type=float, default=5, help="Seconds to wait between contacts.")
    parser.add_argument("--dry-run", action="store_true", help="Validate contacts and print what would be sent without opening WhatsApp.")
    parser.add_argument("--headless", action="store_true", help="Run browser headless. Not recommended for first login.")
    parser.add_argument("--report", default="broadcast_report.csv", help="CSV report path.")
    parser.add_argument("--verbose", action="store_true", help="Enable detailed logging.")
    return parser


def _write_report(results: list[BroadcastResult], report_path: str | Path) -> None:
    path = Path(report_path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=("timestamp", "row", "phone", "name", "success", "detail"))
        writer.writeheader()
        timestamp = datetime.now().isoformat(timespec="seconds")
        for result in results:
            writer.writerow(
                {
                    "timestamp": timestamp,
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
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s: %(message)s")

    contacts = load_contacts(args.excel, default_region=args.default_region)
    _print_preview(contacts, args.message)

    if args.dry_run:
        results = [
            BroadcastResult(contact, True, f"dry run message: {render_message(args.message, contact)!r}")
            for contact in contacts
        ]
    else:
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

    _write_report(results, args.report)
    successes = sum(1 for result in results if result.success)
    failures = len(results) - successes
    print(f"Finished. Success: {successes}, Failed: {failures}. Report: {args.report}")
    return 0 if failures == 0 else 1
