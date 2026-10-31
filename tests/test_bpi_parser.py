from expense_splitter.parsers import bpi

# Fabricated text in the shape Tesseract produces for BPI statements (this
# mimics OCR output, not real account data).
SAMPLE_OCR_TEXT = """
BPI Credit Cards Statement of Account
Statement of Account
Customer Number 000000-0-00-0000000

CUSTOMER NUMBER 000000-0-00-0000000
STATEMENT DATE JUNE 15, 2026
PAYMENT DUE DATE JULY 6, 2026

BPI SAMPLE REWARDS CARD

Transaction Post Date Description Amount
Date
May 29 May 29 Payment - Thank You -1,000.00
Finance Charge 0.00

000000-0-00-0000000 - SAMPLE CARDHOLDER
— May 17 May 18 Sample Hardware Store Quezon City 178.00
— May 15 May 18 Sample Rideshare Makati 462.00
— June 10 June 11 Sample Foreign Sub San Francisco US
— U.S. Dollar 22.40 1,409.82
June 13 June 15 Sample Language App Lake Oswego 74.19
"""


def test_parses_transaction_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_ocr_pages", lambda pdf_path, progress_cb=None: SAMPLE_OCR_TEXT)
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    descriptions = [t.description for t in txns]
    assert "Sample Hardware Store Quezon City" in descriptions
    assert "Sample Rideshare Makati" in descriptions
    assert "Sample Language App Lake Oswego" in descriptions


def test_skips_payment_line(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_ocr_pages", lambda pdf_path, progress_cb=None: SAMPLE_OCR_TEXT)
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    assert not any("Payment" in t.description for t in txns)


def test_foreign_currency_lookahead_amount(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_ocr_pages", lambda pdf_path, progress_cb=None: SAMPLE_OCR_TEXT)
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    fx_txn = next(t for t in txns if "Sample Foreign Sub" in t.description)
    assert fx_txn.amount == 1409.82


def test_statement_year_anchors_dates(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_ocr_pages", lambda pdf_path, progress_cb=None: SAMPLE_OCR_TEXT)
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    hardware_txn = next(t for t in txns if "Hardware" in t.description)
    assert hardware_txn.txn_date.isoformat() == "2026-05-18"


def test_bank_is_detected_when_page_one_is_a_cover_sheet(tmp_path, monkeypatch):
    """Statements that open with a near-empty cover page only name the bank
    further in, so detection must look past page 1."""
    from expense_splitter import parsers

    pages = (
        "Prepared for\nReference No. 000000-0\nSAMPLE CARDHOLDER\n"
        "\f\f"
        "CUSTOMER NUMBER 000000-0\nB P I GOLD REWARDS CARD\n"
    )
    monkeypatch.setattr(parsers, "_detection_text", lambda p: pages)
    monkeypatch.setattr(
        parsers.bpi, "parse", lambda p, label, progress_cb=None: ["routed to bpi"]
    )

    assert parsers.parse(tmp_path / "fake.pdf", "sample.pdf") == ["routed to bpi"]
