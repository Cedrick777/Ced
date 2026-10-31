from datetime import date

import openpyxl

from expense_splitter.export_xlsx import write_xlsx
from expense_splitter.models import Transaction


def test_export_structure_matches_template(tmp_path):
    txns = [
        Transaction(date(2026, 6, 27), "Sample Store", 1000.0, "test.pdf", {"Cy": 500.0, "Ced": 500.0}, bank="BPI"),
        Transaction(date(2026, 6, 30), "Sample Cafe", 300.0, "test.pdf", {"Cy": 300.0}, bank="UB"),
    ]
    out_path = tmp_path / "out.xlsx"
    write_xlsx(txns, ["Cy", "Ced", "Erik", "Pondo"], out_path)

    wb = openpyxl.load_workbook(out_path)
    ws = wb.active

    assert [ws.cell(row=1, column=c).value for c in range(1, 9)] == [
        "Date", "Bank", "Merchant", "Total", "Cy", "Ced", "Erik", "Pondo",
    ]
    # rows sorted by date, each tagged with its source bank
    assert ws["B2"].value == "BPI"
    assert ws["C2"].value == "Sample Store"
    assert ws["B3"].value == "UB"
    assert ws["C3"].value == "Sample Cafe"
    # per-person split values
    assert ws["E2"].value == 500.0
    assert ws["F2"].value == 500.0
    assert ws["E3"].value == 300.0
    assert ws["F3"].value is None
    # SUM formulas reference the correct data range, not hardcoded totals
    assert ws["D5"].value == "=SUM(D2:D3)"
    assert ws["E5"].value == "=SUM(E2:E3)"


def test_charts_sheet_present_with_live_formulas(tmp_path):
    txns = [
        Transaction(date(2026, 6, 27), "Sample Store", 1000.0, "test.pdf", {"Cy": 500.0, "Ced": 500.0}),
        Transaction(date(2026, 6, 30), "Sample Cafe", 300.0, "test.pdf", {"Cy": 300.0}),
    ]
    out_path = tmp_path / "out.xlsx"
    write_xlsx(txns, ["Cy", "Ced"], out_path)

    wb = openpyxl.load_workbook(out_path)
    assert "Charts" in wb.sheetnames
    ws = wb["Charts"]
    assert len(ws._charts) == 3
    # per-person block references the Expenses totals row, not hardcoded values
    assert ws["B4"].value.startswith("=Expenses!")
    # merchant and date blocks aggregate live via SUMIF
    # (with 2 people the merchant block's first formula lands in B9)
    assert "SUMIF" in ws["B9"].value
