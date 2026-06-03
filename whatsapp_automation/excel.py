"""Excel parsing helpers for WhatsApp broadcast contacts.

The reader intentionally uses only Python's standard library so the contact list
can be validated even before Selenium/browser dependencies are installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree as ET
from zipfile import ZipFile

PHONE_COLUMNS = ("phone", "phone_number", "number", "mobile", "mobile_number", "whatsapp")
MESSAGE_COLUMNS = ("message", "text", "caption")
NAME_COLUMNS = ("name", "contact", "customer", "client")

COUNTRY_CODES = {
    "AE": "971",
    "AU": "61",
    "CA": "1",
    "GB": "44",
    "IN": "91",
    "SG": "65",
    "US": "1",
}

XML_NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


@dataclass(frozen=True)
class Contact:
    """A contact row normalized from the workbook."""

    row_number: int
    phone: str
    name: str | None = None
    message: str | None = None


def _normalize_header(value: object) -> str:
    return str(value or "").strip().lower().replace(" ", "_").replace("-", "_")


def _find_column(headers: dict[str, int], candidates: Iterable[str]) -> int | None:
    for candidate in candidates:
        if candidate in headers:
            return headers[candidate]
    return None


def _column_index(cell_reference: str) -> int:
    letters = "".join(ch for ch in cell_reference if ch.isalpha())
    index = 0
    for letter in letters:
        index = index * 26 + (ord(letter.upper()) - ord("A") + 1)
    return index - 1


def _shared_strings(archive: ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    strings: list[str] = []
    for item in root.findall("main:si", XML_NS):
        pieces = [text.text or "" for text in item.findall(".//main:t", XML_NS)]
        strings.append("".join(pieces))
    return strings


def _cell_value(cell: ET.Element, shared_strings: list[str]) -> object:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(text.text or "" for text in cell.findall(".//main:t", XML_NS))

    value = cell.find("main:v", XML_NS)
    if value is None or value.text is None:
        return ""

    raw = value.text
    if cell_type == "s":
        return shared_strings[int(raw)]
    return raw


def _read_first_sheet(path: Path) -> list[list[object]]:
    with ZipFile(path) as archive:
        shared_strings = _shared_strings(archive)
        sheet_name = "xl/worksheets/sheet1.xml"
        if sheet_name not in archive.namelist():
            raise ValueError("Excel workbook must contain a first worksheet")
        root = ET.fromstring(archive.read(sheet_name))

    rows: list[list[object]] = []
    for row in root.findall(".//main:sheetData/main:row", XML_NS):
        values: list[object] = []
        for cell in row.findall("main:c", XML_NS):
            ref = cell.attrib.get("r", "A1")
            index = _column_index(ref)
            while len(values) <= index:
                values.append("")
            values[index] = _cell_value(cell, shared_strings)
        rows.append(values)
    return rows


def normalize_phone(value: object, default_region: str = "IN") -> str:
    """Return a WhatsApp-compatible international phone number without '+'.

    Local numbers are prefixed using ``--default-region``. For example, with the
    default Indian region, ``9876543210`` becomes ``919876543210``. Numbers that
    already include the default country code, such as ``919876543210``, are not
    prefixed a second time.
    """

    raw = str(value or "").strip()
    if raw.endswith(".0"):
        raw = raw[:-2]
    raw = raw.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if not raw:
        raise ValueError("phone number is empty")

    if raw.startswith("+"):
        digits = raw[1:]
    elif raw.startswith("00"):
        digits = raw[2:]
    else:
        country_code = COUNTRY_CODES.get(default_region.upper())
        if country_code is None:
            raise ValueError(f"unsupported default region {default_region!r}; use an international +number instead")
        local_digits = raw.lstrip("0")
        if local_digits.startswith(country_code) and 8 <= len(local_digits) <= 15:
            digits = local_digits
        else:
            digits = f"{country_code}{local_digits}"

    if not digits.isdigit() or not 8 <= len(digits) <= 15:
        raise ValueError(f"invalid phone number {raw!r}")
    return digits


def render_message(template: str | None, contact: Contact) -> str:
    """Render a message template with contact values."""

    if not template:
        return contact.message or ""
    return template.format(name=contact.name or "", phone=contact.phone, row=contact.row_number)


def load_contacts(excel_path: str | Path, *, default_region: str = "IN") -> list[Contact]:
    """Load contacts from an Excel workbook.

    The first sheet must contain a header row with at least one phone-like column
    such as ``phone`` or ``mobile``. Optional ``name`` and ``message`` columns are
    used for personalization and per-contact captions.
    """

    path = Path(excel_path)
    if not path.exists():
        raise FileNotFoundError(f"Excel file not found: {path}")
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Please provide an .xlsx Excel file")

    rows = _read_first_sheet(path)
    if not rows:
        raise ValueError("Excel file is empty")

    header_row = rows[0]
    headers = {_normalize_header(value): index for index, value in enumerate(header_row) if value not in (None, "")}
    phone_index = _find_column(headers, PHONE_COLUMNS)
    if phone_index is None:
        raise ValueError(f"Excel file must include one of these columns: {', '.join(PHONE_COLUMNS)}")

    name_index = _find_column(headers, NAME_COLUMNS)
    message_index = _find_column(headers, MESSAGE_COLUMNS)

    contacts: list[Contact] = []
    errors: list[str] = []
    for row_offset, row in enumerate(rows[1:], start=2):
        phone_cell = row[phone_index] if phone_index < len(row) else None
        if phone_cell in (None, ""):
            continue
        try:
            phone = normalize_phone(phone_cell, default_region=default_region)
        except ValueError as exc:
            errors.append(f"row {row_offset}: {exc}")
            continue

        name = None
        if name_index is not None and name_index < len(row) and row[name_index] not in (None, ""):
            name = str(row[name_index]).strip()

        message = None
        if message_index is not None and message_index < len(row) and row[message_index] not in (None, ""):
            message = str(row[message_index]).strip()

        contacts.append(Contact(row_number=row_offset, phone=phone, name=name, message=message))

    if errors:
        joined = "\n".join(errors)
        raise ValueError(f"Found invalid phone numbers:\n{joined}")
    if not contacts:
        raise ValueError("No contacts found in the Excel file")
    return contacts
