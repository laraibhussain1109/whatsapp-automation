# WhatsApp Excel Broadcast Automation

This is a small Windows-friendly Python app that reads phone numbers from an Excel workbook and sends each contact a WhatsApp image with a message caption through WhatsApp Web.

It is designed for systems where WhatsApp Web is already logged in. WhatsApp for Windows can stay installed, but this project automates the browser version because it is much more reliable and scriptable than the Windows desktop UI.

## The simplest way to start on Windows

Open **Command Prompt** or **PowerShell** in the main project folder, not inside the `whatsapp_automation` code folder.

The main project folder is the folder that contains `run.py`, `config.example.json`, `README.md`, and the `whatsapp_automation` folder.

```powershell
py -m venv .venv
.venv\Scripts\activate
py -m pip install -e .
copy config.example.json config.json
notepad config.json
py run.py
```

In `config.json`, change these values:

```json
{
  "excel": "contacts.xlsx",
  "image": "poster.jpg",
  "message": "Hello {name}, please see the attached image.",
  "timeout": 180,
  "dry_run": true
}
```

Keep `"dry_run": true` for your first test. It validates the Excel file and creates a report without opening WhatsApp or sending messages. When the preview looks correct, change it to `false` and run `py run.py` again.

When dry-run is enabled, the app now prints a large `DRY RUN MODE` warning and the final line says `No messages were broadcast`. A dry-run report row is also marked `DRY_RUN_NOT_SENT`.

You can also double-click `start_windows.bat`; it runs `py run.py` from the correct folder and keeps the error message visible if something is wrong.

## If you accidentally ran `python __main__.py`

Running this from inside the package folder used to fail because Python did not know the file belonged to a package:

```powershell
cd whatsapp_automation
python __main__.py
```

That direct command is now supported, but the recommended commands are still these from the main project folder:

```powershell
py run.py
py -m whatsapp_automation --help
```

## How it works

1. You create an `.xlsx` contact file with phone numbers.
2. You provide an image file such as `poster.jpg` or `poster.png`.
3. You write one message in `config.json` or pass it on the command line.
4. If `dry_run` is `true`, the app stops after validation and reporting; it does **not** open WhatsApp and does **not** send anything.
5. If `dry_run` is `false`, the app opens WhatsApp Web in Chrome or Edge using a reusable browser profile at `.whatsapp_profile`.
6. If WhatsApp asks for a QR code, scan it once. Future runs reuse the same profile.
7. For each row, the app opens the WhatsApp chat, attaches the image, adds the message as the caption, clicks send, waits for the configured delay, and writes `broadcast_report.csv`. Failed rows now include the exact missing WhatsApp control and a `whatsapp_debug_row_*.png` screenshot when possible.

## If rows fail with `controls were not found` or `upload input was not found`

That means WhatsApp Web opened, but the app could not find or click one of the buttons/fields needed for the current WhatsApp Web layout. Check the `detail` column in `broadcast_report.csv`; it will say which control was missing and may include a debug screenshot path such as `whatsapp_debug_row_2.png`. The sender now selects WhatsApp's photo/video file input, blocks `.webp` so broadcasts do not go as stickers, and sends Enter directly to the caption box first; button clicks are only fallback paths if Enter does not close the preview.

Try these steps:

1. Open the screenshot path from the report to see what WhatsApp was showing. If the image preview is visible with the black circular send button at bottom-right, rerun with this version; the sender now sends Enter directly to the caption box first, then uses selector/position fallbacks only if Enter fails.
2. If the screenshot shows the attachment menu with `Photos & videos`, rerun with this version; hidden photo/video file inputs in that menu are now accepted instead of being filtered out.
3. Make sure the image path in `config.json` points to a real `.jpg`, `.jpeg`, or `.png` file. Do not use `.webp`, because WhatsApp can treat WebP files as stickers.
4. Manually open the same contact in WhatsApp Web once; if WhatsApp shows an invalid-number popup, fix that Excel row.
5. Update Chrome/Edge and try again, or switch `"browser"` between `"chrome"` and `"edge"`.
6. Close automated browser windows, delete `.whatsapp_profile`, run again, and scan the QR code fresh if the profile appears stuck.

## If you see `Timed out waiting for WhatsApp Web to load`

That means the app opened the browser but WhatsApp Web did not become ready before the timeout. **No broadcast has started at that point, so no messages were sent.**

Try these steps:

1. Open `https://web.whatsapp.com` manually in the same browser and confirm it loads.
2. If WhatsApp shows a QR code, scan it from WhatsApp on your phone.
3. Keep the browser window open and visible while the script runs.
4. Increase `"timeout": 300` in `config.json` if your browser or internet is slow.
5. Try changing `"browser": "chrome"` to `"browser": "edge"`, or the other way around.
6. If the dedicated profile is stuck, close all automated browser windows and delete the `.whatsapp_profile` folder, then run again and scan the QR code.

## Important usage notes

- Only message people who have opted in to receive your messages.
- Sending too many messages too quickly can trigger WhatsApp spam limits. Keep the default delay or increase it for large campaigns.
- The first run opens a dedicated browser profile at `.whatsapp_profile`. If WhatsApp Web asks for a QR code, scan it once; later runs reuse that login.
- Keep the browser window visible during sending. Do not use `--headless` for the first login.

## Excel format

Create an `.xlsx` file with a header row. The phone column is required; name and message are optional.

| phone | name | message |
| --- | --- | --- |
| +919876543210 | Asha | Hello Asha, here is the poster. |
| 9876543211 | Rahul | Hello Rahul, here is the poster. |

Accepted phone column names include `phone`, `phone_number`, `number`, `mobile`, `mobile_number`, and `whatsapp`.

For India (`"default_region": "IN"`), both local numbers like `9876543210` and already-country-coded numbers like `919876543210` are accepted. Already-country-coded numbers are not prefixed with `91` again.

## Command-line usage

If you do not want to use `config.json`, you can pass everything on the command line.

### Dry run

Validate the workbook without sending anything:

```powershell
py -m whatsapp_automation ^
  --excel contacts.xlsx ^
  --image poster.jpg ^
  --message "Hello {name}, please see the attached image." ^
  --default-region IN ^
  --dry-run
```

### Send the broadcast

```powershell
py -m whatsapp_automation ^
  --excel contacts.xlsx ^
  --image poster.jpg ^
  --message "Hello {name}, please see the attached image." ^
  --default-region IN ^
  --browser chrome ^
  --delay 8
```

If you prefer Microsoft Edge, set `"browser": "edge"` in `config.json` or pass `--browser edge`.

## Message personalization

The `message` value supports these placeholders:

- `{name}` from the Excel `name` column
- `{phone}` normalized to international digits
- `{row}` Excel row number

If `message` is not provided, the tool uses the Excel `message`, `text`, or `caption` column for each contact.

## Output report

Every run writes `broadcast_report.csv` by default with the row number, normalized phone number, mode, success status, and any error details. Use `"report": "my_report.csv"` in `config.json` or `--report my_report.csv` to choose another path. If the `mode` column says `DRY_RUN_NOT_SENT`, those rows were validated only and were not broadcast. If it says `LIVE_SEND`, the app attempted a real send; check `success` and `detail` for each row.
