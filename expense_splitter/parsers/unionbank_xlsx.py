"""Parser for UnionBank's spreadsheet statements.

UnionBank now offers the statement as a password-protected .xlsx as well as
a PDF. The sheet holds a summary block (account name, statement date,
totals) followed by a transaction table:

    DATE        DESCRIPTION                        CURRENCY   AMOUNT
    11/17/2026  Interest Charges                   PHP          589.56
    11/04/2026  BPI BILLS PAYMENT -EONLINE         PHP        -1000.00
    10/26/2026  STARBUCKS 493 ARCOVIA, PASIG, PH   PHP          410.00

The table is located by its header row rather than a fixed cell, so a
summary block that grows or shrinks doesn't break the parse.
"""
from datetime import date, datetime
from pathlib import Path

from ..models import Transaction

_HEADERS = ("date", "description", "amount")
_DATE_FORMATS = ("%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%b %d, %Y")


class UnreadableWorkbookError(RuntimeError):
    """Raised when a spreadsheet can't be opened at all."""


def looks_like_unionbank(rows: list[list]) -> bool:
    return _header_row(rows) is not None


def parse(xlsx_path: Path, source_label: str, progress_cb=None):
    rows = read_rows(xlsx_path)
    header_index = _header_row(rows)
    if header_index is None:
        return []

    columns = _column_map(rows[header_index])
    transactions = []
    skipped_credits = 0

    for row in rows[header_index + 1:]:
        txn_date = _parse_date(_cell(row, columns["date"]))
        description = _text(_cell(row, columns["description"]))
        amount = _parse_amount(_cell(row, columns["amount"]))
        if txn_date is None or amount is None or not description:
            continue
        if amount <= 0:
            # Payments and credits aren't expenses.
            skipped_credits += 1
            continue
        transactions.append(
            Transaction(
                txn_date=txn_date,
                description=description,
                amount=amount,
                source_file=source_label,
                bank="UB",
            )
        )

    if skipped_credits:
        print(f"  [{source_label}] skipped {skipped_credits} payment/credit line(s) (not expenses)")
    return transactions


def read_rows(xlsx_path: Path) -> list[list]:
    """Every cell value of the first sheet, as a list of rows."""
    import warnings

    import openpyxl

    with warnings.catch_warnings():
        # Bank exports routinely omit the default style; openpyxl warns and
        # then carries on perfectly well.
        warnings.simplefilter("ignore")
        # Not read_only: that mode trusts the sheet's declared dimensions,
        # and these exports declare them wrong, which yields a single empty
        # row. Statement workbooks are a few KB, so reading the grid is cheap.
        try:
            workbook = openpyxl.load_workbook(xlsx_path, data_only=True)
        except Exception as exc:
            # "File is not a zip file" means a still-encrypted workbook got
            # this far; say so rather than leaking openpyxl's wording.
            if "zip" in str(exc).lower():
                raise UnreadableWorkbookError(
                    f"{xlsx_path.name} could not be read. If it is "
                    "password-protected, enter the passcode shown when you "
                    "downloaded it."
                ) from exc
            raise
        try:
            sheet = workbook[workbook.sheetnames[0]]
            return [list(row) for row in sheet.iter_rows(values_only=True)]
        finally:
            workbook.close()


def _header_row(rows: list[list]) -> int | None:
    for index, row in enumerate(rows):
        labels = {_text(cell).lower() for cell in row if cell is not None}
        if all(header in labels for header in _HEADERS):
            return index
    return None


def _column_map(header: list) -> dict:
    positions = {}
    for index, cell in enumerate(header):
        label = _text(cell).lower()
        if label in _HEADERS and label not in positions:
            positions[label] = index
    return positions


def _cell(row: list, index: int):
    return row[index] if index < len(row) else None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _text(value)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(value):
    if isinstance(value, (int, float)):
        return float(value)
    text = _text(value).replace(",", "").replace("PHP", "").strip()
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return float(text)
    except ValueError:
        return None
