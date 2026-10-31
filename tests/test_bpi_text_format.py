"""The text-extractable BPI format (letters spaced apart, no OCR needed)."""
from expense_splitter.parsers import bpi
from expense_splitter.parsers.bpi import normalize_spaced_letters

# Fabricated text in the shape pdftotext -layout produces for the newer BPI
# statements: real text, but with letters of some words spaced apart.
SAMPLE_TEXT = """
                    CUSTOMER NUMBER                      000000-0-00-0000000
                    STATEMENT DATE                       A U G U S T 16, 2026
                    PAYMENT DUE DATE                     S E P T E M B E R 7, 2026

   BPI SAMPLE REWARDS CARD
   Transaction        Post Date          Description                          Amount
   Date
   July 31            July 31            Payment - Thank You              -20,596.33
                                         Finance Charge                         0.00
                                         Unbilled Installment A m o u n t  24,029.40
   August 14          August 14            Conversion 4 - Reg   : 09/60        471.43
   July 18            July 20            Kfc U p Town Sample     Taguig        180.00
   July 18            July 20            Sample Shop             Pasig       1,659.63
   August 10          August 11          Sample Foreign Sub    San Francisco     US
                                           U.S. Dollar            22.40      1,393.30
"""


def test_normalize_spaced_letters_joins_runs():
    assert normalize_spaced_letters("B P I Credit Card") == "BPI Credit Card"
    assert normalize_spaced_letters("Unbilled Installment A m o u n t") == (
        "Unbilled Installment Amount"
    )


def test_normalize_spaced_letters_leaves_normal_words_alone():
    assert normalize_spaced_letters("Sample Shop Pasig") == "Sample Shop Pasig"
    # column gaps (2+ spaces) must survive so the row parser can still split
    assert "   " in normalize_spaced_letters("July 18   July 20   Sample Shop   180.00")


def test_text_format_parses_without_ocr(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_extract_text", lambda p: SAMPLE_TEXT)

    def fail_ocr(*a, **k):
        raise AssertionError("OCR must not run when the text is readable")

    monkeypatch.setattr(bpi, "_ocr_pages", fail_ocr)

    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")
    descriptions = [t.description for t in txns]

    assert "Kfc Up Town Sample Taguig" in descriptions
    assert "Sample Shop Pasig" in descriptions
    assert all(t.bank == "BPI" for t in txns)
    # payments, fee lines and balances are not expenses
    assert not any("Payment - Thank You" in d for d in descriptions)
    assert not any("Unbilled" in d for d in descriptions)


def test_text_format_reads_foreign_currency_total(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_extract_text", lambda p: SAMPLE_TEXT)
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    fx = next(t for t in txns if "Sample Foreign Sub" in t.description)
    assert fx.amount == 1393.30


def test_statement_date_anchors_year_despite_spaced_letters(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_extract_text", lambda p: SAMPLE_TEXT)
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    july = next(t for t in txns if "Sample Shop" in t.description)
    assert july.txn_date.isoformat() == "2026-07-20"


def test_falls_back_to_ocr_when_text_is_garbled(tmp_path, monkeypatch):
    monkeypatch.setattr(bpi, "_extract_text", lambda p: "ÃÅÄÙÉÃÒ@ÑÖÈÕ ðòðñðð`ô")
    monkeypatch.setattr(
        bpi, "_ocr_pages",
        lambda p, progress_cb=None: "STATEMENT DATE JUNE 15, 2026\n"
                                   "May 17 May 18 Ocr Sample Store 178.00\n"
                                   "May 19 May 20 Ocr Other Store 200.00\n",
    )
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    assert [t.description for t in txns] == ["Ocr Sample Store", "Ocr Other Store"]


# A statement whose first page is a near-empty cover sheet: the bank is not
# named until the summary page further in.
COVER_PAGE_TEXT = """
                       Prepared for
                       Reference No. 000000-0
SOAALL_OCT1526 41123
                       SAMPLE CARDHOLDER
\f
\f
                    CUSTOMER NUMBER   000000-0-00-0000000
                    STATEMENT DATE    O C T O B E R 15, 2026
   B P I GOLD REWARDS CARD
   October 3          October 5          Payment - Thank You            -10,000.00
   October 5          October 5          Balance Conversion 1-Reg : (12 Mos.)   20,000.00
   October 15         October 15         Balance Conversion 1-Reg : 01/12        1,824.47
   September 19       September 21       Siklab Sample     Mandaluyong           3,485.71
   October 6          October 6          Balance Conversion Adjustment         -20,000.00
"""


def test_installment_setup_line_is_not_counted_as_spending(tmp_path, monkeypatch):
    """The conversion debit is cancelled by a credit we drop for being
    negative, so keeping it would invent 20,000 of spending."""
    monkeypatch.setattr(bpi, "_extract_text", lambda p: COVER_PAGE_TEXT)
    txns = bpi.parse(tmp_path / "fake.pdf", "sample.pdf")

    descriptions = [t.description for t in txns]
    assert not any("(12 Mos.)" in d for d in descriptions)
    # the monthly amortisation of that same plan is real money due, and stays
    assert "Balance Conversion 1-Reg : 01/12" in descriptions
    assert round(sum(t.amount for t in txns), 2) == 5310.18
