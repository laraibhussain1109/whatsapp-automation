import json
from pathlib import Path

import pytest

from whatsapp_automation.cli import _load_config, _merge_config, build_parser


def test_load_config_rejects_unknown_keys(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"excel": "contacts.xlsx", "bad": True}), encoding="utf-8")

    with pytest.raises(ValueError, match="Unknown config key"):
        _load_config(config_path)


def test_config_values_are_used_when_cli_does_not_override() -> None:
    parser = build_parser()
    args = parser.parse_args([])

    merged = _merge_config(
        args,
        {
            "excel": "from-config.xlsx",
            "image": "from-config.jpg",
            "browser": "edge",
            "delay": 12,
            "dry_run": True,
        },
    )

    assert merged.excel == "from-config.xlsx"
    assert merged.image == "from-config.jpg"
    assert merged.browser == "edge"
    assert merged.delay == 12
    assert merged.dry_run is True


def test_cli_values_override_config_values() -> None:
    parser = build_parser()
    args = parser.parse_args(["--excel", "from-cli.xlsx", "--image", "from-cli.jpg", "--browser", "chrome"])

    merged = _merge_config(args, {"excel": "from-config.xlsx", "image": "from-config.jpg", "browser": "edge"})

    assert merged.excel == "from-cli.xlsx"
    assert merged.image == "from-cli.jpg"
    assert merged.browser == "chrome"


def test_dry_run_report_marks_rows_as_not_sent(tmp_path: Path) -> None:
    from whatsapp_automation.cli import _write_report
    from whatsapp_automation.excel import Contact
    from whatsapp_automation.sender import BroadcastResult

    report_path = tmp_path / "report.csv"
    _write_report(
        [BroadcastResult(Contact(row_number=2, phone="919876543210"), True, "DRY RUN ONLY - not sent")],
        report_path,
        dry_run=True,
    )

    report = report_path.read_text(encoding="utf-8")
    assert "DRY_RUN_NOT_SENT" in report
    assert "DRY RUN ONLY - not sent" in report


def test_default_timeout_gives_whatsapp_web_more_time() -> None:
    parser = build_parser()
    args = parser.parse_args([])

    merged = _merge_config(args, {})

    assert merged.timeout == 180


def test_whatsapp_start_failure_returns_friendly_message(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from whatsapp_automation import cli
    from whatsapp_automation.excel import Contact
    from whatsapp_automation.sender import WhatsAppLoginTimeoutError

    class FailingSender:
        def __init__(self, **_: object) -> None:
            pass

        def __enter__(self) -> "FailingSender":
            raise WhatsAppLoginTimeoutError("Timed out waiting for WhatsApp Web to load")

        def __exit__(self, *_: object) -> None:
            pass

    monkeypatch.setattr(cli, "load_contacts", lambda *_args, **_kwargs: [Contact(row_number=2, phone="919876543210")])
    monkeypatch.setattr(cli, "WhatsAppWebSender", FailingSender)

    result = cli.main(
        [
            "--excel",
            str(tmp_path / "contacts.xlsx"),
            "--image",
            str(tmp_path / "poster.jpg"),
            "--message",
            "Hello",
        ]
    )

    output = capsys.readouterr().out
    assert result == 2
    assert "no messages were sent" in output
    assert "Timed out waiting for WhatsApp Web to load" in output


def test_live_report_marks_rows_as_live_send(tmp_path: Path) -> None:
    from whatsapp_automation.cli import _write_report
    from whatsapp_automation.excel import Contact
    from whatsapp_automation.sender import BroadcastResult

    report_path = tmp_path / "report.csv"
    _write_report(
        [BroadcastResult(Contact(row_number=2, phone="919876543210"), False, "media send button was not found")],
        report_path,
        dry_run=False,
    )

    report = report_path.read_text(encoding="utf-8")
    assert "LIVE_SEND" in report
    assert "media send button was not found" in report
