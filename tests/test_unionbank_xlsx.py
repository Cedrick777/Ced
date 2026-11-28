"""UnionBank's spreadsheet statements (.xlsx), including the encrypted ones."""
from datetime import date

import openpyxl
import pytest

from expense_splitter import parsers
from expense_splitter.parsers import unionbank_xlsx
from expense_splitter.unlock import StatementUnlockError, is_encrypted, unlocked_statement

# Fabricated sheet in the shape UnionBank exports: a summary block, a blank
# gap, then the transaction table. No real account data.
SUMMARY_AND_TABLE = [
    [None, "ACCOUNT NAME", None, "SAMPLE CARDHOLDER"],
    [None, "CARD NUMBER", None, "0000000000000000"],
    [None, "STATEMENT DATE", None, "Nov 17, 2026"],
    [None, "PURCHASES & ADVANCES", "PHP", 1058.0],
    [None, None, None, None],
    ["DATE", "DESCRIPTION", "CURRENCY", "AMOUNT"],
    ["11/17/2026", "Interest Charges", "PHP", 58.0],
    ["11/04/2026", "SAMPLE BILLS PAYMENT", "PHP", -1000.0],
    ["10/26/2026", "SAMPLE COFFEE, PASIG, PH", "PHP", 410.0],
    ["10/19/2026", "SAMPLE VET, PASIG, PH", "PHP", 590.0],
]


def write_sheet(path, rows):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    return path


@pytest.fixture
def sample_xlsx(tmp_path):
    return write_sheet(tmp_path / "statement.xlsx", SUMMARY_AND_TABLE)


def test_reads_the_transaction_table_below_the_summary(sample_xlsx):
    txns = unionbank_xlsx.parse(sample_xlsx, "statement.xlsx")

    assert [t.description for t in txns] == [
        "Interest Charges",
        "SAMPLE COFFEE, PASIG, PH",
        "SAMPLE VET, PASIG, PH",
    ]
    assert all(t.bank == "UB" for t in txns)


def test_total_matches_the_sheets_own_purchases_figure(sample_xlsx):
    txns = unionbank_xlsx.parse(sample_xlsx, "statement.xlsx")

    assert round(sum(t.amount for t in txns), 2) == 1058.0


def test_payments_and_credits_are_not_expenses(sample_xlsx):
    txns = unionbank_xlsx.parse(sample_xlsx, "statement.xlsx")

    assert not any("BILLS PAYMENT" in t.description for t in txns)


def test_dates_are_parsed_from_the_sheet(sample_xlsx):
    txns = unionbank_xlsx.parse(sample_xlsx, "statement.xlsx")

    assert txns[0].txn_date == date(2026, 11, 17)
    assert txns[-1].txn_date == date(2026, 10, 19)


def test_table_is_found_wherever_the_summary_block_ends(tmp_path):
    """The header is located by its labels, not a fixed row, so a summary
    block of a different height doesn't break the parse."""
    shifted = [[None]] * 9 + SUMMARY_AND_TABLE[5:]
    path = write_sheet(tmp_path / "shifted.xlsx", shifted)

    txns = unionbank_xlsx.parse(path, "shifted.xlsx")

    assert len(txns) == 3


def test_dispatcher_routes_spreadsheets_to_the_xlsx_parser(sample_xlsx):
    txns = parsers.parse(sample_xlsx, "statement.xlsx")

    assert len(txns) == 3


def test_spreadsheet_without_a_transaction_table_is_rejected(tmp_path):
    path = write_sheet(tmp_path / "other.xlsx", [["Some", "unrelated", "sheet"]])

    with pytest.raises(parsers.UnknownBankFormatError, match="spreadsheet"):
        parsers.parse(path, "other.xlsx")


def test_plain_workbook_needs_no_password(sample_xlsx):
    assert is_encrypted(sample_xlsx) is False

    with unlocked_statement(sample_xlsx, "") as readable:
        assert readable == sample_xlsx


def test_encrypted_workbook_is_detected_and_opened(tmp_path, sample_xlsx):
    msoffcrypto = pytest.importorskip("msoffcrypto")
    locked = tmp_path / "locked.xlsx"
    with sample_xlsx.open("rb") as src, locked.open("wb") as dst:
        office = msoffcrypto.OfficeFile(src)
        office.load_key(password="secret")
        office.encrypt("secret", dst)

    assert is_encrypted(locked) is True

    with unlocked_statement(locked, "secret") as readable:
        assert unionbank_xlsx.parse(readable, "locked.xlsx")


def test_wrong_workbook_password_is_reported(tmp_path, sample_xlsx):
    msoffcrypto = pytest.importorskip("msoffcrypto")
    locked = tmp_path / "locked.xlsx"
    with sample_xlsx.open("rb") as src, locked.open("wb") as dst:
        office = msoffcrypto.OfficeFile(src)
        office.load_key(password="secret")
        office.encrypt("secret", dst)

    with pytest.raises(StatementUnlockError, match="wrong password"):
        with unlocked_statement(locked, "nope"):
            pass


def test_encryption_is_detected_without_the_decrypt_library(tmp_path, monkeypatch, sample_xlsx):
    """Detection must not depend on msoffcrypto: reporting "no password
    needed" for a locked file sends the user past the password prompt and
    into a cryptic zip error."""
    msoffcrypto = pytest.importorskip("msoffcrypto")
    locked = tmp_path / "locked.xlsx"
    with sample_xlsx.open("rb") as src, locked.open("wb") as dst:
        office = msoffcrypto.OfficeFile(src)
        office.load_key(password="secret")
        office.encrypt("secret", dst)

    import builtins

    real_import = builtins.__import__

    def without_msoffcrypto(name, *args, **kwargs):
        if name.startswith("msoffcrypto"):
            raise ModuleNotFoundError("No module named 'msoffcrypto'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_msoffcrypto)

    assert is_encrypted(locked) is True
    with pytest.raises(StatementUnlockError, match="msoffcrypto-tool"):
        with unlocked_statement(locked, "secret"):
            pass


def test_still_encrypted_workbook_gives_a_useful_message(tmp_path, sample_xlsx):
    """If a locked workbook reaches the parser, say so rather than letting
    openpyxl's "not a zip file" surface."""
    msoffcrypto = pytest.importorskip("msoffcrypto")
    locked = tmp_path / "locked.xlsx"
    with sample_xlsx.open("rb") as src, locked.open("wb") as dst:
        office = msoffcrypto.OfficeFile(src)
        office.load_key(password="secret")
        office.encrypt("secret", dst)

    with pytest.raises(unionbank_xlsx.UnreadableWorkbookError, match="password-protected"):
        unionbank_xlsx.read_rows(locked)
