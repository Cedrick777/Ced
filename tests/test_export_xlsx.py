from datetime import date

import openpyxl

from expense_tracker.export_xlsx import write_xlsx
from expense_tracker.models import Transaction


def test_export_structure_matches_template(tmp_path):
    txns = [
        Transaction(date(2026, 6, 27), "Sample Store", 1000.0, "test.pdf", {"Cy": 500.0, "Ced": 500.0}),
        Transaction(date(2026, 6, 30), "Sample Cafe", 300.0, "test.pdf", {"Cy": 300.0}),
    ]
    out_path = tmp_path / "out.xlsx"
    write_xlsx(txns, ["Cy", "Ced", "Erik", "Pondo"], out_path)

    wb = openpyxl.load_workbook(out_path)
    ws = wb.active

    assert [ws.cell(row=1, column=c).value for c in range(1, 8)] == [
        "Date", "Merchant", "Total", "Cy", "Ced", "Erik", "Pondo",
    ]
    # rows sorted by date
    assert ws["B2"].value == "Sample Store"
    assert ws["B3"].value == "Sample Cafe"
    # per-person split values
    assert ws["D2"].value == 500.0
    assert ws["E2"].value == 500.0
    assert ws["D3"].value == 300.0
    assert ws["E3"].value is None
    # SUM formulas reference the correct data range, not hardcoded totals
    assert ws["C5"].value == "=SUM(C2:C3)"
    assert ws["D5"].value == "=SUM(D2:D3)"
