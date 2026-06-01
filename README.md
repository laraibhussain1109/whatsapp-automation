# WhatsApp Excel Broadcast Automation

This tool reads phone numbers from an Excel workbook and sends each contact a WhatsApp image with a message caption through WhatsApp Web.

It is designed for systems where WhatsApp Web is already logged in. WhatsApp for Windows can stay installed, but this project automates the browser version because it is much more reliable and scriptable than the Windows desktop UI.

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

## Setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\\Scripts\\Activate.ps1
pip install -e .
```

Selenium Manager will automatically download a compatible ChromeDriver or EdgeDriver when possible. If your environment blocks downloads, install the matching driver manually and pass `--driver-path`.

## Dry run

Validate the workbook without sending anything:

```bash
whatsapp-broadcast \
  --excel contacts.xlsx \
  --image poster.jpg \
  --message "Hello {name}, please see the attached image." \
  --default-region IN \
  --dry-run
```

## Send the broadcast

```bash
whatsapp-broadcast \
  --excel contacts.xlsx \
  --image poster.jpg \
  --message "Hello {name}, please see the attached image." \
  --default-region IN \
  --browser chrome \
  --delay 8
```

If you prefer Microsoft Edge:

```bash
whatsapp-broadcast \
  --excel contacts.xlsx \
  --image poster.jpg \
  --message "Hello {name}, please see the attached image." \
  --browser edge
```

## Message personalization

The `--message` value supports these placeholders:

- `{name}` from the Excel `name` column
- `{phone}` normalized to international digits
- `{row}` Excel row number

If `--message` is not provided, the tool uses the Excel `message`, `text`, or `caption` column for each contact.

## Output report

Every run writes `broadcast_report.csv` by default with the row number, normalized phone number, success status, and any error details. Use `--report my_report.csv` to choose another path.
