import builtins
import importlib.util
import zipfile
from pathlib import Path
from xml.etree import ElementTree


EXPORT_MODULE = Path(__file__).resolve().parents[1] / "core" / "export.py"
SPEC = importlib.util.spec_from_file_location(
    "mobile_export_under_test", EXPORT_MODULE
)
mobile_export = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mobile_export)


def test_excel_export_is_a_valid_workbook_and_preserves_values(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(mobile_export, "get_export_dir", lambda: tmp_path)

    path = Path(
        mobile_export.export_to_excel(
            ["نام", "تعداد", "فعال"],
            [["سیم", 3, True]],
            filename_prefix="../گزارش",
            sheet_name="اقلام / انبار",
        )
    )

    assert path.suffix == ".xlsx"
    assert path.parent == tmp_path
    with zipfile.ZipFile(path) as workbook:
        assert workbook.testzip() is None
        sheet = ElementTree.fromstring(
            workbook.read("xl/worksheets/sheet1.xml")
        )
        workbook_xml = workbook.read("xl/workbook.xml").decode("utf-8")

    assert "سیم" in "".join(sheet.itertext())
    assert "3" in "".join(sheet.itertext())
    assert 'name="اقلام _ انبار"' in workbook_xml


def test_pdf_export_reports_missing_dependency_instead_of_returning_html(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(mobile_export, "get_export_dir", lambda: tmp_path)
    original_import = builtins.__import__

    def without_reportlab(name, *args, **kwargs):
        if name.startswith("reportlab"):
            raise ImportError("reportlab unavailable")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_reportlab)

    try:
        mobile_export.export_to_pdf("گزارش", ["نام"], [["سیم"]])
    except RuntimeError as exc:
        assert "ReportLab" in str(exc)
    else:
        raise AssertionError("PDF export must not silently return another format.")
