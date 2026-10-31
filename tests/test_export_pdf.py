from datetime import date

from expense_splitter.export_pdf import write_pdf
from expense_splitter.models import Transaction


def test_pdf_export_produces_valid_pdf(tmp_path):
    txns = [
        Transaction(date(2026, 6, 27), "Sample Store", 1000.0, "test.pdf", {"Cy": 500.0, "Ced": 500.0}),
        Transaction(date(2026, 6, 30), "Sample Cafe", 300.0, "test.pdf", {"Cy": 300.0}),
    ]
    out_path = tmp_path / "report.pdf"
    write_pdf(txns, ["Cy", "Ced"], out_path)

    data = out_path.read_bytes()
    assert data.startswith(b"%PDF")
    assert len(data) > 1000
