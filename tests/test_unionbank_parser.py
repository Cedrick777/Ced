from expense_splitter.parsers import unionbank

# Fabricated statement text in the shape pdftotext -layout produces for
# UnionBank statements. No real account data.
SAMPLE_TEXT = """
                                CARD NO. 1234-56**-****-7890             Page 1 of 2

                                             PREVIOUS                      PURCHASES/                          PAYMENT/                           TOTAL
                                             BALANCE                          DEBITS                            CREDITS                         AMOUNT DUE
                                             P 500.00                     P 3,000.00                        P 500.00                        P 3,000.00

                                      TRANSACTION
                                          DATE              POST DATE                            TRANSACTION DESCRIPTION                                 AMOUNT

                                                                              PREVIOUS BALANCE                                                   P                 500.00
                                         01/05/26             01/06/26        SAMPLE STORE, QUEZON CITY                                          PHP             1,000.00
                                         01/10/26             01/11/26        SAMPLE CAFE, MAKATI                                                PHP               500.00
                                         01/12/26             01/13/26        BILLS PAYMENT -ONLINE                                              PHP              -500.00
                                         01/15/26             01/16/26        SAMPLE GAS STATION, PASIG                                          PHP             1,500.00
                                                                              SUBTOTAL                                                                           2,500.00

                                                                              TOTAL BALANCE                                                      P               3,000.00

                                                                  ************** END OF STATEMENT **************
"""


def test_parses_purchase_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(unionbank, "_extract_text", lambda pdf_path: SAMPLE_TEXT)
    txns = unionbank.parse(tmp_path / "fake.pdf", "sample.pdf")

    assert len(txns) == 3
    assert [t.description for t in txns] == [
        "SAMPLE STORE, QUEZON CITY",
        "SAMPLE CAFE, MAKATI",
        "SAMPLE GAS STATION, PASIG",
    ]
    assert sum(t.amount for t in txns) == 3000.0


def test_skips_negative_amounts(tmp_path, monkeypatch):
    monkeypatch.setattr(unionbank, "_extract_text", lambda pdf_path: SAMPLE_TEXT)
    txns = unionbank.parse(tmp_path / "fake.pdf", "sample.pdf")

    assert all(t.amount > 0 for t in txns)
    assert "BILLS PAYMENT" not in [t.description for t in txns]


def test_post_date_used_as_txn_date(tmp_path, monkeypatch):
    monkeypatch.setattr(unionbank, "_extract_text", lambda pdf_path: SAMPLE_TEXT)
    txns = unionbank.parse(tmp_path / "fake.pdf", "sample.pdf")

    assert txns[0].txn_date.isoformat() == "2026-01-06"
