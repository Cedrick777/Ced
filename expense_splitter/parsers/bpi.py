"""Parser for BPI e-statements.

BPI issues two kinds of PDF, and both turn up in practice:

- Some embed a custom font with no ToUnicode mapping, so text extraction
  returns garbled characters. Those have to be rendered to images and OCR'd.
- Others carry real text, but with letters spaced apart ("A m o u n t"),
  an artifact of how the characters are positioned on the page.

We try text extraction first and fall back to OCR only when the text has no
readable transaction rows - text is both faster and more accurate, so OCR is
the last resort rather than the default.

Either way the rows have the same shape, so one line parser serves both:

    May 17   May 18   Ace Hardware Sm Megam Mandaluyong        178.00
    June 10  June 11  Anthropic* Claude Sub San Francisco US
      U.S. Dollar          22.40                              1,409.82

A foreign-currency purchase splits the PHP amount onto a continuation line -
the FX line - after the description; we pick that up as a look-ahead.
"""
import re
import subprocess
import tempfile
from datetime import date
from pathlib import Path

from ..models import Transaction
from ..tools import tool_path

_MONTH_RE = r"[A-Z][a-z]{2,8}\.?\s+\d{1,2}"
_ROW_RE = re.compile(
    rf"^[—\-\s]*({_MONTH_RE})\s+({_MONTH_RE})\s+(.+?)(?:\s+(-?[\d,]+\.\d{{2}}))?\s*$"
)
_TRAILING_AMOUNT_RE = re.compile(r"(-?[\d,]+\.\d{2})\s*$")
_STATEMENT_DATE_RE = re.compile(
    r"STATEMENT\s+DATE\s+([A-Za-z]+)\s+\d{1,2},?\s+(\d{4})", re.IGNORECASE
)

# Non-purchase lines that happen to also carry two "Mon DD"-shaped tokens
# after OCR noise, or that we simply never want counted as expenses.
_SKIP_DESCRIPTIONS = re.compile(
    r"^(payment\b|finance charge|previous balance|past due|ending balance|"
    r"unbilled installment amount)",
    re.IGNORECASE,
)

# Converting an existing balance into an installment plan posts the whole
# converted amount as a debit ("Balance Conversion 1-Reg : (12 Mos.)") and
# cancels it with a matching credit. The credit is dropped for being
# negative, so keeping the debit would invent spending that never happened -
# what's actually owed this month is the separate amortisation line
# ("... : 01/12"), which has no "(N Mos.)" term and is kept.
_INSTALMENT_SETUP = re.compile(r"\(\s*\d+\s*mos\.?\s*\)", re.IGNORECASE)


# Letters that the PDF spaces apart one by one ("A m o u n t", "B P I").
# Only runs joined by single spaces are collapsed, so the wide gaps that
# separate table columns are left intact.
_SPACED_LETTERS_RE = re.compile(r"(?<![A-Za-z])([A-Za-z](?: [A-Za-z]){1,})(?![A-Za-z])")


def normalize_spaced_letters(text: str) -> str:
    return _SPACED_LETTERS_RE.sub(lambda m: m.group(1).replace(" ", ""), text)


class OcrError(RuntimeError):
    """Raised when page rendering or OCR fails, with the tool's own message."""


def _extract_text(pdf_path: Path) -> str:
    result = subprocess.run(
        [tool_path("pdftotext"), "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout or ""


def _has_transaction_rows(text: str) -> bool:
    """True when the text holds at least two rows the line parser can read.

    Two rather than one, so a stray date-shaped line in an otherwise garbled
    extraction doesn't send a scanned statement down the text path.
    """
    matches = 0
    for line in text.splitlines():
        if _ROW_RE.match(line.strip()):
            matches += 1
            if matches >= 2:
                return True
    return False


def _ocr_pages(pdf_path: Path, progress_cb=None) -> str:
    with tempfile.TemporaryDirectory(prefix="bpi_ocr_") as tmp_dir:
        prefix = Path(tmp_dir) / "page"
        result = subprocess.run(
            [tool_path("pdftoppm"), "-r", "300", "-png", str(pdf_path), str(prefix)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0:
            raise OcrError(f"pdftoppm could not render the pages: {(result.stderr or '').strip()[:300]}")
        png_paths = sorted(Path(tmp_dir).glob("page-*.png"))
        if not png_paths:
            raise OcrError("pdftoppm produced no page images")
        pages_text = []
        for i, png_path in enumerate(png_paths, start=1):
            if progress_cb:
                progress_cb(i, len(png_paths))
            result = subprocess.run(
                [tool_path("tesseract"), str(png_path), "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if result.returncode != 0:
                raise OcrError(f"tesseract failed on page {i}: {(result.stderr or '').strip()[:300]}")
            pages_text.append(result.stdout or "")
        return "\n".join(pages_text)


def parse(pdf_path: Path, source_label: str, progress_cb=None):
    text = normalize_spaced_letters(_extract_text(pdf_path))
    if not _has_transaction_rows(text):
        # Garbled or image-only PDF - fall back to the slow OCR path.
        text = normalize_spaced_letters(_ocr_pages(pdf_path, progress_cb=progress_cb))
    lines = text.splitlines()
    transactions = []
    skipped_credits = 0
    statement_year, statement_month = _statement_year_month(text)

    i = 0
    while i < len(lines):
        match = _ROW_RE.match(lines[i].strip())
        if not match:
            i += 1
            continue
        month1, month2, description, amount_str = match.groups()
        # Text extraction pads columns with wide gaps; OCR gives single
        # spaces. Collapse both to one readable description.
        description = " ".join(description.split()).strip(" :")

        if not amount_str:
            # Amount is missing - likely a foreign-currency purchase whose
            # PHP total is on the next line. Look ahead one line for it.
            if i + 1 < len(lines):
                lookahead = _TRAILING_AMOUNT_RE.search(lines[i + 1].strip())
                if lookahead:
                    amount_str = lookahead.group(1)
                    i += 1
            if not amount_str:
                i += 1
                continue

        if _SKIP_DESCRIPTIONS.match(description) or _INSTALMENT_SETUP.search(description):
            i += 1
            continue

        amount = float(amount_str.replace(",", ""))
        if amount <= 0:
            skipped_credits += 1
            i += 1
            continue

        txn_date = _parse_month_day(month2, statement_year, statement_month)  # post date, matches UB's convention
        if txn_date is not None:
            transactions.append(
                Transaction(
                    txn_date=txn_date,
                    description=description,
                    amount=amount,
                    source_file=source_label,
                    bank="BPI",
                )
            )
        i += 1

    if skipped_credits:
        print(f"  [{source_label}] skipped {skipped_credits} payment/credit line(s) (not expenses)")
    return transactions


def _statement_year_month(text: str):
    """Find 'STATEMENT DATE  JUNE 15, 2026' on page 1 to anchor the year for
    transaction lines, which only carry a month and day."""
    match = _STATEMENT_DATE_RE.search(text)
    if not match:
        today = date.today()
        return today.year, today.month
    month_name, year_str = match.groups()
    month_num = _MONTH_LOOKUP.get(month_name[:3].lower())
    return int(year_str), month_num


def _parse_month_day(month_day: str, statement_year: int, statement_month: int):
    """'May 17' -> a date, using the statement's own year/month as the
    anchor. A transaction dated in a later calendar month than the
    statement (e.g. a December charge on a January statement) belongs to
    the previous year."""
    m = re.match(r"([A-Za-z]+)\.?\s+(\d{1,2})", month_day)
    if not m:
        return None
    month_name, day = m.group(1), int(m.group(2))
    try:
        month_num = _MONTH_LOOKUP[month_name[:3].lower()]
    except KeyError:
        return None
    year = statement_year - 1 if month_num > statement_month else statement_year
    try:
        return date(year, month_num, day)
    except ValueError:
        return None


_MONTH_LOOKUP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
