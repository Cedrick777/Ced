"""Write the split transactions out in the same shape as the user's manual
tracking sheet: Date | Merchant | Total | one column per person | SUM row,
plus a Charts sheet with per-person, per-merchant, and per-date breakdowns.
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.marker import DataPoint
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .models import Transaction

_BOLD = Font(bold=True)

# Categorical palette (validated for colorblind-safe adjacency, light mode).
# Each person keeps the same slot color across every chart.
_PERSON_COLORS = ["2A78D6", "EB6834", "1BAF7A", "EDA100", "E87BA4", "008300", "4A3AA7", "E34948"]
# Single sequential hue for magnitude-only charts (merchants, dates).
_MAGNITUDE_COLOR = "2A78D6"
# Brand-adjacent text colors for the Bank column (matches the GUI badges).
_BANK_COLORS = {"BPI": "A41D31", "UB": "F26522"}

_TOP_MERCHANTS = 10


def write_xlsx(transactions: list[Transaction], people: list[str], out_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Expenses"

    ws["A1"] = "Date"
    ws["B1"] = "Bank"
    ws["C1"] = "Merchant"
    ws["D1"] = "Total"
    for col_offset, name in enumerate(people):
        col = get_column_letter(5 + col_offset)
        ws[f"{col}1"] = name
    for cell in ws[1]:
        cell.font = _BOLD

    row = 2
    for txn in sorted(transactions, key=lambda t: t.txn_date):
        ws.cell(row=row, column=1, value=txn.txn_date).number_format = "mm-dd-yy"
        bank_cell = ws.cell(row=row, column=2, value=txn.bank)
        if txn.bank in _BANK_COLORS:
            bank_cell.font = Font(bold=True, color=_BANK_COLORS[txn.bank])
        ws.cell(row=row, column=3, value=txn.description)
        ws.cell(row=row, column=4, value=txn.amount).number_format = "#,##0.00"
        for col_offset, name in enumerate(people):
            amount = txn.split.get(name)
            if amount:
                cell = ws.cell(row=row, column=5 + col_offset, value=amount)
                cell.number_format = "#,##0.00"
        row += 1

    last_data_row = row - 1
    total_row = row + 1
    ws.cell(row=total_row, column=3, value="Total").font = _BOLD
    for col in range(4, 5 + len(people)):
        col_letter = get_column_letter(col)
        cell = ws.cell(
            row=total_row,
            column=col,
            value=f"=SUM({col_letter}2:{col_letter}{last_data_row})",
        )
        cell.number_format = "#,##0.00"
        cell.font = _BOLD

    for col in range(1, 5 + len(people)):
        ws.column_dimensions[get_column_letter(col)].width = 14
    ws.column_dimensions["B"].width = 7
    ws.column_dimensions["C"].width = 32

    _add_charts_sheet(wb, transactions, people, last_data_row, total_row)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


def _add_charts_sheet(wb, transactions, people, last_data_row, total_row):
    """Chart source cells are formulas over the Expenses sheet, so the charts
    stay correct if amounts or splits are edited in Excel afterward."""
    ws = wb.create_sheet("Charts")
    ws["A1"] = "These charts read from the Expenses sheet and update automatically when it changes."
    ws["A1"].font = Font(italic=True, color="898781")

    txn_range = f"Expenses!$C$2:$C${last_data_row}"
    amount_range = f"Expenses!$D$2:$D${last_data_row}"
    date_range = f"Expenses!$A$2:$A${last_data_row}"

    # --- block 1: total per person ------------------------------------------
    ws["A3"] = "Person"
    ws["B3"] = "Total"
    ws["A3"].font = ws["B3"].font = _BOLD
    for i, name in enumerate(people):
        r = 4 + i
        ws.cell(row=r, column=1, value=name)
        person_col = get_column_letter(5 + i)
        cell = ws.cell(row=r, column=2, value=f"=Expenses!{person_col}{total_row}")
        cell.number_format = "#,##0.00"
    person_last = 3 + len(people)

    chart = BarChart()
    chart.type = "col"
    chart.title = "Total per person"
    chart.legend = None
    chart.y_axis.title = "PHP"
    chart.gapWidth = 60
    data = Reference(ws, min_col=2, min_row=3, max_row=person_last)
    cats = Reference(ws, min_col=1, min_row=4, max_row=person_last)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    series = chart.series[0]
    series.dPt = [
        DataPoint(idx=i, spPr=GraphicalProperties(solidFill=_PERSON_COLORS[i % len(_PERSON_COLORS)]))
        for i in range(len(people))
    ]
    series.dLbls = DataLabelList()
    series.dLbls.showVal = True
    chart.height = 8
    chart.width = 14
    ws.add_chart(chart, "E3")

    # --- block 2: top merchants ---------------------------------------------
    merchant_totals: dict[str, float] = {}
    for t in transactions:
        merchant_totals[t.description] = merchant_totals.get(t.description, 0.0) + t.amount
    top = sorted(merchant_totals, key=merchant_totals.get, reverse=True)[:_TOP_MERCHANTS]

    start = person_last + 3
    ws.cell(row=start, column=1, value="Merchant").font = _BOLD
    ws.cell(row=start, column=2, value="Total").font = _BOLD
    # listed lowest-first so the horizontal bar chart renders biggest on top
    for i, merchant in enumerate(reversed(top)):
        r = start + 1 + i
        ws.cell(row=r, column=1, value=merchant)
        cell = ws.cell(row=r, column=2, value=f'=SUMIF({txn_range},A{r},{amount_range})')
        cell.number_format = "#,##0.00"
    merchant_last = start + len(top)

    chart = BarChart()
    chart.type = "bar"
    chart.title = "Where the money went (top merchants)"
    chart.legend = None
    chart.x_axis.title = "PHP"
    chart.gapWidth = 60
    data = Reference(ws, min_col=2, min_row=start, max_row=merchant_last)
    cats = Reference(ws, min_col=1, min_row=start + 1, max_row=merchant_last)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.series[0].graphicalProperties.solidFill = _MAGNITUDE_COLOR
    chart.height = 10
    chart.width = 14
    ws.add_chart(chart, f"E{start}")

    # --- block 3: spending by date ------------------------------------------
    dates = sorted({t.txn_date for t in transactions})
    start2 = merchant_last + 3
    ws.cell(row=start2, column=1, value="Date").font = _BOLD
    ws.cell(row=start2, column=2, value="Total").font = _BOLD
    for i, d in enumerate(dates):
        r = start2 + 1 + i
        ws.cell(row=r, column=1, value=d).number_format = "mm-dd-yy"
        cell = ws.cell(row=r, column=2, value=f'=SUMIF({date_range},A{r},{amount_range})')
        cell.number_format = "#,##0.00"
    date_last = start2 + len(dates)

    chart = BarChart()
    chart.type = "col"
    chart.title = "Spending by day"
    chart.legend = None
    chart.y_axis.title = "PHP"
    chart.gapWidth = 40
    data = Reference(ws, min_col=2, min_row=start2, max_row=date_last)
    cats = Reference(ws, min_col=1, min_row=start2 + 1, max_row=date_last)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.series[0].graphicalProperties.solidFill = _MAGNITUDE_COLOR
    chart.height = 8
    chart.width = 14
    ws.add_chart(chart, f"E{start2}")

    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 14
