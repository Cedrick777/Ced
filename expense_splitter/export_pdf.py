"""PDF report export: summary, charts, and the full split table.

Uses reportlab only (no matplotlib) so the dependency footprint stays small.
Chart colors match the Excel export's validated palette: each person keeps a
fixed identity color; magnitude-only charts use a single blue.
"""
from pathlib import Path

from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Transaction

_PERSON_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"]
_MAGNITUDE_COLOR = "#2a78d6"
_BANK_COLORS = {"BPI": "#a41d31", "UB": "#f26522"}
_INK = "#0b0b0b"
_MUTED = "#52514e"
_GRID = "#e1e0d9"

_TOP_MERCHANTS = 8


def write_pdf(transactions: list[Transaction], people: list[str], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="Expense Splitter report",
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontName="Helvetica-Bold",
                        fontSize=20, textColor=colors.HexColor(_INK), alignment=0, spaceAfter=2)
    sub = ParagraphStyle("sub", parent=styles["Normal"], fontSize=10,
                         textColor=colors.HexColor(_MUTED), spaceAfter=10)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="Helvetica-Bold",
                        fontSize=13, textColor=colors.HexColor(_INK), spaceBefore=14, spaceAfter=6)

    txns = sorted(transactions, key=lambda t: t.txn_date)
    grand_total = sum(t.amount for t in txns)
    totals = {p: sum(t.split.get(p, 0.0) for t in txns) for p in people}
    date_lo, date_hi = txns[0].txn_date, txns[-1].txn_date

    story = [
        Paragraph("Expense Splitter", h1),
        Paragraph(
            f"{date_lo.strftime('%b %d, %Y')} – {date_hi.strftime('%b %d, %Y')} · "
            f"{len(txns)} transactions · Grand total ₱{grand_total:,.2f}".replace("₱", "P"),
            sub,
        ),
    ]

    # --- per-person summary table -------------------------------------------
    story.append(Paragraph("Each person owes", h2))
    summary_rows = [["Person", "Share"]] + [[p, f"P{totals[p]:,.2f}"] for p in people]
    summary = Table(summary_rows, colWidths=[60 * mm, 40 * mm], hAlign="LEFT")
    summary.setStyle(_table_style(header_rows=1))
    story.append(summary)

    # --- full table (before the charts, per user preference) -----------------
    merchant_cell = ParagraphStyle(
        "merchant_cell", parent=styles["Normal"], fontName="Helvetica", fontSize=8,
        leading=9.5, textColor=colors.HexColor(_INK),
    )
    story.append(Paragraph("All transactions", h2))
    header = ["Date", "Bank", "Merchant", "Total"] + people
    rows = [header]
    for t in txns:
        rows.append(
            # Paragraph wraps long merchant names inside the column instead
            # of overflowing into the Total column.
            [t.txn_date.strftime("%m-%d-%y"), t.bank, Paragraph(t.description, merchant_cell), f"{t.amount:,.2f}"]
            + [f"{t.split[p]:,.2f}" if t.split.get(p) else "" for p in people]
        )
    rows.append(["", "", "Total", f"{grand_total:,.2f}"] + [f"{totals[p]:,.2f}" for p in people])

    merchant_w = 46 * mm
    bank_w = 11 * mm
    num_w = (174 * mm - 18 * mm - bank_w - merchant_w) / (1 + len(people))
    table = Table(
        rows, colWidths=[18 * mm, bank_w, merchant_w] + [num_w] * (1 + len(people)), repeatRows=1
    )
    style = _table_style(header_rows=1)
    style.add("FONTNAME", (0, len(rows) - 1), (-1, len(rows) - 1), "Helvetica-Bold")
    style.add("LINEABOVE", (0, len(rows) - 1), (-1, len(rows) - 1), 0.75, colors.HexColor(_MUTED))
    style.add("ALIGN", (3, 0), (-1, -1), "RIGHT")
    style.add("FONTSIZE", (0, 0), (-1, -1), 8)
    style.add("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    for i, t in enumerate(txns, start=1):
        if t.bank in _BANK_COLORS:
            style.add("TEXTCOLOR", (1, i), (1, i), colors.HexColor(_BANK_COLORS[t.bank]))
            style.add("FONTNAME", (1, i), (1, i), "Helvetica-Bold")
    table.setStyle(style)
    story.append(table)

    # --- charts --------------------------------------------------------------
    story.append(Paragraph("Total per person", h2))
    story.append(_person_chart(people, totals))

    merchant_totals: dict[str, float] = {}
    for t in txns:
        merchant_totals[t.description] = merchant_totals.get(t.description, 0.0) + t.amount
    top = sorted(merchant_totals, key=merchant_totals.get, reverse=True)[:_TOP_MERCHANTS]
    story.append(Paragraph("Where the money went (top merchants)", h2))
    story.append(_merchant_chart(top, merchant_totals))

    doc.build(story)


def _table_style(header_rows: int) -> TableStyle:
    return TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTNAME", (0, 0), (-1, header_rows - 1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor(_INK)),
            ("LINEBELOW", (0, 0), (-1, header_rows - 1), 0.75, colors.HexColor(_MUTED)),
            ("LINEBELOW", (0, header_rows), (-1, -2), 0.4, colors.HexColor(_GRID)),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
    )


def _person_chart(people, totals) -> Drawing:
    width, height = 160 * mm, 55 * mm
    d = Drawing(width, height)
    chart = VerticalBarChart()
    chart.x, chart.y = 14 * mm, 8 * mm
    chart.width, chart.height = width - 20 * mm, height - 14 * mm
    chart.data = [[totals[p] for p in people]]
    chart.categoryAxis.categoryNames = list(people)
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.categoryAxis.labels.fontSize = 8
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.valueMin = 0
    chart.valueAxis.strokeColor = colors.HexColor(_GRID)
    chart.categoryAxis.strokeColor = colors.HexColor(_GRID)
    chart.bars.strokeColor = None
    for i in range(len(people)):
        chart.bars[(0, i)].fillColor = colors.HexColor(_PERSON_COLORS[i % len(_PERSON_COLORS)])
    chart.barLabels.fontName = "Helvetica"
    chart.barLabels.fontSize = 8
    chart.barLabelFormat = lambda v: f"{v:,.2f}"
    chart.barLabels.nudge = 8
    d.add(chart)
    return d


def _merchant_chart(top, merchant_totals) -> Drawing:
    n = len(top)
    height = (12 + n * 9) * mm  # ~9mm per bar
    width = 160 * mm
    d = Drawing(width, height)
    chart = HorizontalBarChart()
    chart.x, chart.y = 46 * mm, 6 * mm
    chart.width, chart.height = width - 64 * mm, height - 10 * mm
    # lowest first so the biggest bar renders at the top
    ordered = list(reversed(top))
    chart.data = [[merchant_totals[m] for m in ordered]]
    chart.categoryAxis.categoryNames = [_truncate(m, 28) for m in ordered]
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.categoryAxis.labels.fontSize = 7
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.valueMin = 0
    chart.valueAxis.strokeColor = colors.HexColor(_GRID)
    chart.categoryAxis.strokeColor = colors.HexColor(_GRID)
    chart.bars.strokeColor = None
    chart.bars[0].fillColor = colors.HexColor(_MAGNITUDE_COLOR)
    chart.barLabels.fontName = "Helvetica"
    chart.barLabels.fontSize = 7
    chart.barLabelFormat = lambda v: f"{v:,.0f}"
    chart.barLabels.nudge = 10
    d.add(chart)
    return d


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"
