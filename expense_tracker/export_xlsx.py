"""Write the split transactions out in the same shape as the user's manual
tracking sheet: Date | Merchant | Total | one column per person | SUM row.
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .models import Transaction

_BOLD = Font(bold=True)


def write_xlsx(transactions: list[Transaction], people: list[str], out_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Expenses"

    ws["A1"] = "Date"
    ws["B1"] = "Merchant"
    ws["C1"] = "Total"
    for col_offset, name in enumerate(people):
        col = get_column_letter(4 + col_offset)
        ws[f"{col}1"] = name
    for cell in ws[1]:
        cell.font = _BOLD

    last_col = get_column_letter(3 + len(people))
    row = 2
    for txn in sorted(transactions, key=lambda t: t.txn_date):
        ws.cell(row=row, column=1, value=txn.txn_date).number_format = "mm-dd-yy"
        ws.cell(row=row, column=2, value=txn.description)
        ws.cell(row=row, column=3, value=txn.amount).number_format = "#,##0.00"
        for col_offset, name in enumerate(people):
            amount = txn.split.get(name)
            if amount:
                cell = ws.cell(row=row, column=4 + col_offset, value=amount)
                cell.number_format = "#,##0.00"
        row += 1

    last_data_row = row - 1
    total_row = row + 1
    ws.cell(row=total_row, column=2, value="Total").font = _BOLD
    for col in range(3, 4 + len(people)):
        col_letter = get_column_letter(col)
        cell = ws.cell(
            row=total_row,
            column=col,
            value=f"=SUM({col_letter}2:{col_letter}{last_data_row})",
        )
        cell.number_format = "#,##0.00"
        cell.font = _BOLD

    for col in range(1, 4 + len(people)):
        ws.column_dimensions[get_column_letter(col)].width = 14
    ws.column_dimensions["B"].width = 32

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
