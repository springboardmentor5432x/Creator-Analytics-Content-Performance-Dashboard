"""Report exporters (CSV, XLSX, and styled multi-page A4 PDF via ReportLab)."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime, timezone
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

BRAND_VIOLET = colors.HexColor("#6D28D9")
BRAND_VIOLET_SOFT = colors.HexColor("#F5F3FF")
BRAND_VIOLET_BORDER = colors.HexColor("#DDD6FE")
BRAND_TEAL = colors.HexColor("#0F766E")
BRAND_BLUE = colors.HexColor("#2563EB")
BRAND_AMBER = colors.HexColor("#B45309")
SLATE_900 = colors.HexColor("#0F172A")
SLATE_800 = colors.HexColor("#1E293B")
SLATE_600 = colors.HexColor("#475569")
SLATE_500 = colors.HexColor("#64748B")
SLATE_200 = colors.HexColor("#E2E8F0")
SLATE_100 = colors.HexColor("#F1F5F9")
SLATE_50 = colors.HexColor("#F8FAFC")


def _csv_safe(value: object) -> object:
    """Neutralize CSV formula injection when a row is opened in Excel."""
    if isinstance(value, str) and value.startswith(CSV_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def csv_bytes(rows: list[dict[str, object]]) -> bytes:
    """Serialize report rows to a UTF-8 CSV that opens cleanly in Excel."""
    fieldnames = list(rows[0]) if rows else ["message"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(
        {field: _csv_safe(record.get(field)) for field in fieldnames}
        if rows
        else [{"message": "No data in the selected period."}]
        for record in (rows or [])
    )
    return buffer.getvalue().encode("utf-8-sig")


def _xlsx_cell(value: object, column: int, row: int) -> str:
    reference = f"{_xlsx_column(column)}{row}"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{reference}"><v>{value}</v></c>'
    text = xml_escape(str(value if value is not None else ""))
    return f'<c r="{reference}" t="inlineStr"><is><t>{text}</t></is></c>'


def _xlsx_column(index: int) -> str:
    label = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        label = chr(65 + remainder) + label
    return label


def xlsx_bytes(rows: list[dict[str, object]], sheet_name: str = "CreatorIQ report") -> bytes:
    """Create a standards-compliant one-sheet XLSX without an extra dependency."""
    fieldnames = list(rows[0]) if rows else ["message"]
    all_rows = [dict(zip(fieldnames, fieldnames)), *(rows or [{"message": "No data in the selected period."}])]
    sheet_rows = []
    for row_index, record in enumerate(all_rows, start=1):
        cells = "".join(_xlsx_cell(record.get(field, ""), column, row_index) for column, field in enumerate(fieldnames, start=1))
        sheet_rows.append(f'<row r="{row_index}">{cells}</row>')
    title = xml_escape(sheet_name[:31] or "Report")
    worksheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
    )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as workbook:
        workbook.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        workbook.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        workbook.writestr("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{title}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        workbook.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        workbook.writestr("xl/worksheets/sheet1.xml", worksheet)
    return archive.getvalue()


def _fmt_num(val: Any) -> str:
    if val is None or val == "":
        return "N/A"
    if isinstance(val, str):
        return val
    if isinstance(val, float):
        return f"{val:,.2f}"
    try:
        return f"{int(val):,}"
    except (TypeError, ValueError):
        return str(val)


def _draw_creatoriq_logo(canv: pdf_canvas.Canvas, x: float, y: float, size: float = 24.0) -> None:
    """Draw the exact CreatorIQ rounded-violet Activity pulse mark + wordmark."""
    canv.saveState()
    canv.setFillColor(BRAND_VIOLET)
    canv.roundRect(x, y, size, size, radius=size * 0.28, stroke=0, fill=1)

    # White Activity pulse wave inside badge (matching Lucide Activity icon in App.jsx)
    canv.setStrokeColor(colors.white)
    canv.setLineWidth(size * 0.095)
    canv.setLineCap(1)
    canv.setLineJoin(1)
    p = canv.beginPath()
    p.moveTo(x + size * 0.18, y + size * 0.50)
    p.lineTo(x + size * 0.34, y + size * 0.50)
    p.lineTo(x + size * 0.44, y + size * 0.78)
    p.lineTo(x + size * 0.56, y + size * 0.22)
    p.lineTo(x + size * 0.67, y + size * 0.50)
    p.lineTo(x + size * 0.82, y + size * 0.50)
    canv.drawPath(p, stroke=1, fill=0)

    # Wordmark: creator (dark slate) + IQ (violet)
    text_x = x + size + 8
    text_y = y + size * 0.26
    canv.setFont("Helvetica-Bold", size * 0.72)
    canv.setFillColor(SLATE_900)
    canv.drawString(text_x, text_y, "creator")
    creator_w = canv.stringWidth("creator", "Helvetica-Bold", size * 0.72)
    canv.setFillColor(BRAND_VIOLET)
    canv.drawString(text_x + creator_w, text_y, "IQ")
    canv.restoreState()


class _ReportHeaderFlowable(Flowable):
    """Vector cover header with CreatorIQ logo, report metadata, and accent rule."""

    def __init__(self, width: float, meta: dict[str, Any]):
        super().__init__()
        self.width = width
        self.height = 104
        self.meta = meta

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        # Subtle card backdrop
        c.setFillColor(BRAND_VIOLET_SOFT)
        c.setStrokeColor(BRAND_VIOLET_BORDER)
        c.setLineWidth(0.8)
        c.roundRect(0, 0, self.width, self.height, radius=10, stroke=1, fill=1)

        # Left accent bar
        c.setFillColor(BRAND_VIOLET)
        c.roundRect(0, 0, 5, self.height, radius=2.5, stroke=0, fill=1)

        # Original CreatorIQ logo top-left
        _draw_creatoriq_logo(c, 16, self.height - 38, size=24)

        # Report badge top-right
        report_id = str(self.meta.get("report_code") or "RPT-LIVE")
        c.setFillColor(colors.white)
        c.setStrokeColor(BRAND_VIOLET_BORDER)
        badge_w = 88
        c.roundRect(self.width - badge_w - 14, self.height - 34, badge_w, 20, radius=5, stroke=1, fill=1)
        c.setFillColor(BRAND_VIOLET)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawCentredString(self.width - badge_w / 2 - 14, self.height - 27, report_id)

        # Report Title & Subtitle
        c.setFillColor(SLATE_900)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(16, self.height - 62, str(self.meta.get("title") or "Creator Performance Report"))

        # Metadata row
        c.setFillColor(SLATE_600)
        c.setFont("Helvetica", 8.8)
        creator_name = self.meta.get("account_name") or "Creator Workspace"
        platform_label = self.meta.get("platform_label") or "All connected platforms"
        period_label = self.meta.get("period_label") or "Last 30 days"
        generated_label = self.meta.get("generated_at") or date.today().isoformat()
        c.drawString(16, self.height - 80, f"Account: {creator_name}   |   Platforms: {platform_label}")
        c.drawString(16, self.height - 94, f"Reporting Period: {period_label}   |   Generated: {generated_label}")
        c.restoreState()


class _NumberedCanvas(pdf_canvas.Canvas):
    """Add consistent running header (pages 2+) and Page X of Y footer to A4 PDFs."""

    def __init__(self, *args, meta: dict[str, Any] | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._meta = meta or {}

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(num_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = A4
        self.saveState()
        # Running header on continuation pages
        if page_num > 1:
            _draw_creatoriq_logo(self, 36, height - 34, size=15)
            self.setFont("Helvetica", 8)
            self.setFillColor(SLATE_500)
            self.drawRightString(
                width - 36,
                height - 29,
                f"{self._meta.get('title', 'Creator Performance Report')} · {self._meta.get('period_label', '')}",
            )
            self.setStrokeColor(SLATE_200)
            self.setLineWidth(0.6)
            self.line(36, height - 42, width - 36, height - 42)

        # Running footer on every page
        self.setStrokeColor(SLATE_200)
        self.setLineWidth(0.6)
        self.line(36, 40, width - 36, 40)
        self.setFont("Helvetica", 7.8)
        self.setFillColor(SLATE_500)
        disclaimer = str(
            self._meta.get("disclaimer")
            or "CreatorIQ Analytics · Provider-reported metrics only; unavailable metrics shown as N/A."
        )
        self.drawString(36, 26, disclaimer[:95])
        self.setFont("Helvetica-Bold", 8)
        self.setFillColor(SLATE_600)
        self.drawRightString(width - 36, 26, f"Page {page_num} of {total_pages}")
        self.restoreState()


def _build_trend_drawing(daily_series: list[dict[str, Any]], width: float = 515) -> Drawing | None:
    valid = [(idx, d) for idx, d in enumerate(daily_series) if d.get("views") is not None]
    if len(valid) < 2:
        return None
    d = Drawing(width, 155)
    d.add(Rect(0, 0, width, 155, fillColor=SLATE_50, strokeColor=SLATE_200, strokeWidth=0.6, rx=8, ry=8))
    d.add(String(14, 136, "Views Performance Trend", fontName="Helvetica-Bold", fontSize=10, fillColor=SLATE_800))

    if len(valid) <= 16:
        chart = VerticalBarChart()
        chart.x = 46
        chart.y = 28
        chart.width = width - 66
        chart.height = 96
        chart.data = [[int(pt_item[1]["views"] or 0) for pt_item in valid]]
        chart.categoryAxis.categoryNames = [str(pt_item[1].get("label", "")) for pt_item in valid]
        chart.categoryAxis.labels.fontName = "Helvetica"
        chart.categoryAxis.labels.fontSize = 7
        chart.categoryAxis.labels.fillColor = SLATE_500
        chart.valueAxis.valueMin = 0
        chart.valueAxis.labels.fontName = "Helvetica"
        chart.valueAxis.labels.fontSize = 7.5
        chart.valueAxis.labels.fillColor = SLATE_500
        chart.bars[0].fillColor = BRAND_VIOLET
        chart.bars[0].strokeColor = BRAND_VIOLET
        chart.barWidth = max(6, min(22, (width - 90) / max(len(valid), 1) * 0.55))
        d.add(chart)
    else:
        lp = LinePlot()
        lp.x = 46
        lp.y = 28
        lp.width = width - 66
        lp.height = 96
        points = [(float(i), float(item[1]["views"] or 0)) for i, item in enumerate(valid)]
        lp.data = [points]
        lp.lines[0].strokeColor = BRAND_VIOLET
        lp.lines[0].strokeWidth = 2.0
        lp.xValueAxis.valueMin = 0
        lp.xValueAxis.valueMax = max(1, len(valid) - 1)
        lp.xValueAxis.labels.fontName = "Helvetica"
        lp.xValueAxis.labels.fontSize = 7
        lp.xValueAxis.labels.fillColor = SLATE_500
        step = max(1, len(valid) // 5)
        lp.xValueAxis.labelTextFormat = lambda x: str(valid[int(round(x))][1].get("label", "")) if 0 <= int(round(x)) < len(valid) and int(round(x)) % step == 0 else ""
        lp.yValueAxis.valueMin = 0
        lp.yValueAxis.labels.fontName = "Helvetica"
        lp.yValueAxis.labels.fontSize = 7.5
        lp.yValueAxis.labels.fillColor = SLATE_500
        d.add(lp)
    return d


def _build_bar_drawing(title: str, items: list[tuple[str, float]], fill_color: Any, width: float = 250) -> Drawing | None:
    if not items or not any(val > 0 for _, val in items):
        return None
    d = Drawing(width, 150)
    d.add(Rect(0, 0, width, 150, fillColor=SLATE_50, strokeColor=SLATE_200, strokeWidth=0.6, rx=8, ry=8))
    d.add(String(12, 132, title, fontName="Helvetica-Bold", fontSize=9.5, fillColor=SLATE_800))
    chart = VerticalBarChart()
    chart.x = 38
    chart.y = 26
    chart.width = width - 54
    chart.height = 94
    chart.data = [[float(val) for _, val in items]]
    chart.categoryAxis.categoryNames = [name[:11] for name, _ in items]
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.categoryAxis.labels.fontSize = 7.2
    chart.categoryAxis.labels.fillColor = SLATE_600
    chart.valueAxis.valueMin = 0
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.labels.fillColor = SLATE_500
    chart.bars[0].fillColor = fill_color
    chart.bars[0].strokeColor = fill_color
    chart.barWidth = max(10, min(26, (width - 70) / max(len(items), 1) * 0.55))
    d.add(chart)
    return d


def pdf_bytes(
    title: str,
    rows: list[dict[str, object]],
    context: dict[str, Any] | None = None,
) -> bytes:
    """Generate a professionally styled multi-page A4 CreatorIQ PDF report."""
    ctx = context or {}
    meta = {
        "title": ctx.get("meta", {}).get("title") or title or "Creator Performance Report",
        "account_name": ctx.get("meta", {}).get("account_name") or "CreatorIQ Workspace",
        "platform_label": ctx.get("meta", {}).get("platform_label") or "All connected platforms",
        "period_label": ctx.get("meta", {}).get("period_label") or "Selected period",
        "generated_at": ctx.get("meta", {}).get("generated_at") or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "report_code": ctx.get("meta", {}).get("report_code") or "CREATORIQ-PDF",
        "disclaimer": ctx.get("meta", {}).get("disclaimer") or "CreatorIQ Analytics · Provider-reported metrics only; unavailable metrics marked N/A.",
    }

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=52,
        bottomMargin=54,
        title=meta["title"],
        author="CreatorIQ Analytics",
    )
    content_width = A4[0] - 72  # ~523pt

    styles = getSampleStyleSheet()
    section_h = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        textColor=SLATE_900,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_p = ParagraphStyle(
        "BodyP",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=SLATE_600,
    )
    kpi_label_style = ParagraphStyle(
        "KpiLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.5,
        textColor=SLATE_500,
    )
    kpi_val_style = ParagraphStyle(
        "KpiVal",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        textColor=SLATE_900,
    )

    story: list[Any] = []
    story.append(_ReportHeaderFlowable(content_width, meta))
    story.append(Spacer(1, 12))

    # Executive Summary KPI Cards
    kpis = ctx.get("kpis") or []
    if kpis:
        story.append(Paragraph("Executive Summary", section_h))
        card_rows: list[list[Any]] = []
        for idx in range(0, len(kpis), 4):
            chunk = kpis[idx: idx + 4]
            row_cells = []
            for item in chunk:
                cell_content = [
                    Paragraph(xml_escape(str(item.get("label", "")).upper()), kpi_label_style),
                    Spacer(1, 3),
                    Paragraph(xml_escape(str(item.get("display_value", _fmt_num(item.get("value"))))), kpi_val_style),
                ]
                if item.get("note"):
                    cell_content.append(Paragraph(f'<font size="7.2" color="#64748B">{xml_escape(str(item["note"]))}</font>', body_p))
                row_cells.append(cell_content)
            while len(row_cells) < 4:
                row_cells.append("")
            card_rows.append(row_cells)

        col_w = (content_width - 12) / 4
        kpi_table = Table(card_rows, colWidths=[col_w] * 4, hAlign="LEFT")
        kpi_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.white),
            ("BOX", (0, 0), (-1, -1), 0.7, SLATE_200),
            ("INNERGRID", (0, 0), (-1, -1), 0.7, SLATE_200),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 9),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(kpi_table)
        story.append(Spacer(1, 10))

    # Analytics Visualizations
    daily_series = ctx.get("daily_series") or []
    eng_breakdown = ctx.get("engagement_breakdown") or []
    platform_comp = ctx.get("platform_comparison") or []
    follower_growth = ctx.get("follower_growth") or []

    trend_drawing = _build_trend_drawing(daily_series, width=content_width)
    eng_drawing = _build_bar_drawing(
        "Engagement Breakdown",
        [(str(i.get("label")), float(i.get("value") or 0)) for i in eng_breakdown],
        BRAND_TEAL,
        width=(content_width - 10) / 2,
    )
    plat_drawing = _build_bar_drawing(
        "Platform Performance Comparison (Views)",
        [(str(i.get("platform")), float(i.get("views") or 0)) for i in platform_comp],
        BRAND_BLUE,
        width=(content_width - 10) / 2,
    )
    growth_drawing = _build_bar_drawing(
        "Net Follower / Subscriber Growth",
        [(str(i.get("label")), float(i.get("net_change") or 0)) for i in follower_growth[-10:]],
        BRAND_AMBER,
        width=content_width,
    )

    if any((trend_drawing, eng_drawing, plat_drawing, growth_drawing)):
        story.append(Paragraph("Analytics Visualizations", section_h))
        if trend_drawing:
            story.append(KeepTogether([trend_drawing, Spacer(1, 10)]))
        elif daily_series is not None and ctx:
            story.append(Paragraph("Historical daily time-series data is unavailable for this reporting window; aggregate totals are shown above.", body_p))
            story.append(Spacer(1, 6))

        side_charts = [c for c in (eng_drawing, plat_drawing) if c is not None]
        if len(side_charts) == 2:
            pair_table = Table([side_charts], colWidths=[(content_width - 10) / 2, (content_width - 10) / 2])
            pair_table.setStyle(TableStyle([
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]))
            story.append(KeepTogether([pair_table, Spacer(1, 10)]))
        elif len(side_charts) == 1:
            story.append(KeepTogether([side_charts[0], Spacer(1, 10)]))

        if growth_drawing:
            story.append(KeepTogether([growth_drawing, Spacer(1, 10)]))

    # Detailed Performance Table
    comparison_rows = ctx.get("comparison_rows") or []
    story.append(Paragraph("Detailed Performance Metrics", section_h))
    if comparison_rows:
        headers = ["Metric", "Actual Value", "Previous Period", "Change", "Period"]
        table_data = [headers]
        for r in comparison_rows:
            table_data.append([
                str(r.get("metric", "")),
                str(r.get("display_value", _fmt_num(r.get("value")))),
                str(r.get("previous_display", _fmt_num(r.get("previous_value")))),
                str(r.get("change_display", "N/A")),
                str(r.get("period_label", "")),
            ])
        col_widths = [content_width * 0.28, content_width * 0.18, content_width * 0.18, content_width * 0.14, content_width * 0.22]
        styled_table = Table(table_data, colWidths=col_widths, repeatRows=1)
        styled_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), SLATE_800),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -1), 8.5),
            ("TEXTCOLOR", (0, 1), (-1, -1), SLATE_800),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SLATE_50]),
            ("GRID", (0, 0), (-1, -1), 0.5, SLATE_200),
            ("ALIGN", (1, 0), (3, -1), "RIGHT"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("ALIGN", (4, 0), (4, -1), "LEFT"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(styled_table)
    elif rows:
        headers = list(rows[0])
        table_data = [[str(h).replace("_", " ").title() for h in headers]]
        for row in rows:
            table_data.append([_fmt_num(row.get(h, "")) if isinstance(row.get(h), (int, float)) else str(row.get(h, "")) for h in headers])
        col_w = content_width / max(len(headers), 1)
        fallback_table = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
        fallback_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), SLATE_800),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.3),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SLATE_50]),
            ("GRID", (0, 0), (-1, -1), 0.5, SLATE_200),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(fallback_table)
    else:
        story.append(Paragraph("No metric rows recorded for the selected reporting period.", body_p))

    # Data-Driven Performance Insights
    insights = ctx.get("insights") or []
    if insights:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Performance Insights", section_h))
        insight_rows = []
        for ins in insights:
            text = f'<b>{xml_escape(str(ins.get("title", "Observation")))}:</b> {xml_escape(str(ins.get("detail", "")))}'
            insight_rows.append([Paragraph(text, body_p)])
        insight_table = Table(insight_rows, colWidths=[content_width])
        insight_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BRAND_VIOLET_SOFT),
            ("BOX", (0, 0), (-1, -1), 0.7, BRAND_VIOLET_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ]))
        story.append(KeepTogether([insight_table]))

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(*args, meta=meta, **kwargs),
    )
    return buffer.getvalue()
