"""مولد گزارشات سازگار با موبایل."""

import html
from datetime import datetime
from pathlib import Path
from core.export import get_export_dir


def build_pdf_report(title: str, subtitle: str, kpis: list[tuple[str, str]], headers: list[str], rows: list[list]) -> str:
    target_dir = get_export_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = target_dir / f"report_{timestamp}.html"

    kpi_cards_html = ""
    for label, val in kpis:
        kpi_cards_html += f"""
        <div style="flex: 1; min-width: 140px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; margin: 4px; text-align: center;">
            <div style="font-size: 12px; color: #64748b;">{html.escape(str(label))}</div>
            <div style="font-size: 20px; font-weight: bold; color: #1e293b; margin-top: 4px;">{html.escape(str(val))}</div>
        </div>
        """

    header_html = "".join(f"<th style='padding: 8px; border-bottom: 2px solid #cbd5e1; background: #f1f5f9; font-size: 13px;'>{html.escape(str(h))}</th>" for h in headers)

    rows_html = ""
    for row in rows:
        cells = "".join(f"<td style='padding: 8px; border-bottom: 1px solid #e2e8f0; font-size: 13px;'>{html.escape(str(c if c is not None else ''))}</td>" for c in row)
        rows_html += f"<tr>{cells}</tr>"

    html_content = f"""<!DOCTYPE html>
<html dir="rtl" lang="fa">
<head>
    <meta charset="UTF-8">
    <title>{html.escape(title)}</title>
    <style>
        body {{ font-family: tahoma, sans-serif; margin: 20px; color: #1e293b; background: #fff; }}
        .header {{ text-align: center; margin-bottom: 24px; border-bottom: 2px solid #0284c7; padding-bottom: 12px; }}
        .header h1 {{ margin: 0; color: #0284c7; font-size: 22px; }}
        .header p {{ margin: 4px 0 0; color: #64748b; font-size: 13px; }}
        .kpi-container {{ display: flex; flex-wrap: wrap; margin-bottom: 24px; }}
        table {{ width: 100%; border-collapse: collapse; text-align: right; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>{html.escape(title)}</h1>
        <p>{html.escape(subtitle)} — {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
    </div>
    <div class="kpi-container">
        {kpi_cards_html}
    </div>
    <table>
        <thead><tr>{header_html}</tr></thead>
        <tbody>{rows_html}</tbody>
    </table>
</body>
</html>
"""
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(html_content)

    return str(filepath)
