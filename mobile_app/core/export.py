"""صادرکننده داده‌ها به CSV/Excel/PDF برای نسخه موبایل."""

import csv
import math
import re
import zipfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr


def get_export_dir() -> Path:
    from kivy.app import App
    app = App.get_running_app()
    base = Path(app.user_data_dir) if app else Path(".")
    out_dir = base / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _safe_filename(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "export")).strip("._")
    return name[:80] or "export"


def _column_name(number: int) -> str:
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _xml_safe_text(value) -> str:
    text = str(value if value is not None else "")
    return "".join(
        character for character in text
        if character in "\t\n\r"
        or "\u0020" <= character <= "\ud7ff"
        or "\ue000" <= character <= "\ufffd"
    )


def export_to_csv(headers: list[str], rows: list[list], filename_prefix: str = "export") -> str:
    target_dir = get_export_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filepath = target_dir / f"{_safe_filename(filename_prefix)}_{timestamp}.csv"

    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)

    return str(filepath)


def export_to_excel(headers: list[str], rows: list[list], filename_prefix: str = "export", sheet_name: str = "داده‌ها") -> str:
    target_dir = get_export_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filepath = target_dir / f"{_safe_filename(filename_prefix)}_{timestamp}.xlsx"
    safe_sheet_name = re.sub(r"[\[\]:*?/\\]", "_", str(sheet_name or "داده‌ها"))[:31]
    safe_sheet_name = safe_sheet_name or "داده‌ها"
    all_rows = [headers, *rows]

    worksheet_rows = []
    for row_number, row in enumerate(all_rows, 1):
        cells = []
        for column_number, value in enumerate(row, 1):
            reference = "{}{}".format(_column_name(column_number), row_number)
            if isinstance(value, bool):
                cells.append(
                    '<c r={0} t="b"><v>{1}</v></c>'.format(
                        quoteattr(reference), int(value)
                    )
                )
            elif isinstance(value, (int, float)) and (
                not isinstance(value, float) or math.isfinite(value)
            ):
                cells.append(
                    '<c r={0}><v>{1}</v></c>'.format(
                        quoteattr(reference), value
                    )
                )
            else:
                text = escape(_xml_safe_text(value))
                cells.append(
                    '<c r={0} t="inlineStr"><is><t xml:space="preserve">{1}</t>'
                    '</is></c>'.format(quoteattr(reference), text)
                )
        worksheet_rows.append(
            '<row r="{}">{}</row>'.format(row_number, "".join(cells))
        )

    worksheet_xml = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>{}</sheetData></worksheet>'
    ).format("".join(worksheet_rows))
    workbook_xml = (
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name={} sheetId="1" r:id="rId1"/></sheets></workbook>'
    ).format(quoteattr(safe_sheet_name))
    content_types_xml = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    package_relationships = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook_relationships = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )

    with zipfile.ZipFile(filepath, "w", zipfile.ZIP_DEFLATED) as workbook:
        workbook.writestr("[Content_Types].xml", content_types_xml)
        workbook.writestr("_rels/.rels", package_relationships)
        workbook.writestr("xl/workbook.xml", workbook_xml)
        workbook.writestr("xl/_rels/workbook.xml.rels", workbook_relationships)
        workbook.writestr("xl/worksheets/sheet1.xml", worksheet_xml)
    return str(filepath)


def export_to_pdf(title: str, headers: list[str], rows: list[list], filename_prefix: str = "report") -> str:
    target_dir = get_export_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filepath = target_dir / f"{_safe_filename(filename_prefix)}_{timestamp}.pdf"
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib import colors
    except ImportError as exc:
        raise RuntimeError(
            "برای ساخت فایل PDF، کتابخانه ReportLab باید در نسخه اندروید بسته‌بندی شود."
        ) from exc

    doc = SimpleDocTemplate(str(filepath), pagesize=letter)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("<b>{}</b>".format(escape(_xml_safe_text(title))), styles["Title"]),
        Spacer(1, 12),
    ]
    data = [
        [_xml_safe_text(cell) for cell in headers],
        *[[_xml_safe_text(cell) for cell in row] for row in rows],
    ]
    table = Table(data)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0284c7")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    elements.append(table)
    doc.build(elements)
    return str(filepath)

