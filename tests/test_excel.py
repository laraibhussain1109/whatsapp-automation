from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import pytest

from whatsapp_automation.excel import Contact, load_contacts, normalize_phone, render_message


def _column_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _workbook(path: Path, rows: list[list[object]]) -> None:
    row_xml = []
    for row_number, row in enumerate(rows, start=1):
        cells = []
        for column_index, value in enumerate(row):
            reference = f"{_column_name(column_index)}{row_number}"
            cells.append(f'<c r="{reference}" t="inlineStr"><is><t>{value}</t></is></c>')
        row_xml.append(f'<row r="{row_number}">{"".join(cells)}</row>')

    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", """
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>
""")
        archive.writestr("_rels/.rels", """
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>
""")
        archive.writestr("xl/workbook.xml", """
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets>
</workbook>
""")
        archive.writestr("xl/_rels/workbook.xml.rels", """
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>
""")
        archive.writestr("xl/worksheets/sheet1.xml", f"""
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>{''.join(row_xml)}</sheetData>
</worksheet>
""")


def test_normalize_phone_accepts_local_numbers_with_default_region() -> None:
    assert normalize_phone("9876543210", default_region="IN") == "919876543210"


def test_normalize_phone_does_not_double_prefix_existing_country_code() -> None:
    assert normalize_phone("919876543210", default_region="IN") == "919876543210"


def test_render_message_uses_template_fields() -> None:
    contact = Contact(row_number=3, phone="919876543210", name="Asha", message="fallback")
    assert render_message("Hello {name} from row {row}", contact) == "Hello Asha from row 3"


def test_render_message_falls_back_to_excel_message() -> None:
    contact = Contact(row_number=2, phone="919876543210", message="from workbook")
    assert render_message(None, contact) == "from workbook"


def test_load_contacts_reads_excel_columns(tmp_path: Path) -> None:
    excel_path = tmp_path / "contacts.xlsx"
    _workbook(
        excel_path,
        [
            ["mobile", "name", "message"],
            ["9876543210", "Asha", "Hi Asha"],
            ["+919876543211", "Rahul", "Hi Rahul"],
        ],
    )

    contacts = load_contacts(excel_path, default_region="IN")

    assert contacts == [
        Contact(row_number=2, phone="919876543210", name="Asha", message="Hi Asha"),
        Contact(row_number=3, phone="919876543211", name="Rahul", message="Hi Rahul"),
    ]


def test_load_contacts_reports_invalid_rows(tmp_path: Path) -> None:
    excel_path = tmp_path / "contacts.xlsx"
    _workbook(excel_path, [["phone"], ["not-a-number"]])

    with pytest.raises(ValueError, match="row 2"):
        load_contacts(excel_path, default_region="IN")
