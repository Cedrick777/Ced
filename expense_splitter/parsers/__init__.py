import subprocess
from pathlib import Path

from . import bpi, unionbank, unionbank_xlsx
from ..tools import tool_path
from ..unlock import is_excel


class UnknownBankFormatError(RuntimeError):
    pass


# How many pages to sniff for the issuing bank. Some statements open with a
# near-empty cover sheet and don't name the bank until the summary page, so
# page 1 alone is not enough.
_DETECT_PAGES = 6


def _detection_text(pdf_path: Path) -> str:
    result = subprocess.run(
        [tool_path("pdftotext"), "-f", "1", "-l", str(_DETECT_PAGES), "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout or ""


def parse(pdf_path: Path, source_label: str, progress_cb=None):
    """Auto-detect the statement's bank and return a list of Transactions.

    progress_cb, if given, is called as progress_cb(current_page, total_pages)
    while OCR is running (BPI only - UnionBank parses near-instantly).
    """
    if is_excel(pdf_path):
        rows = unionbank_xlsx.read_rows(pdf_path)
        if unionbank_xlsx.looks_like_unionbank(rows):
            return unionbank_xlsx.parse(pdf_path, source_label)
        raise UnknownBankFormatError(
            f"{source_label} is a spreadsheet, but it has no "
            "DATE / DESCRIPTION / AMOUNT table to read."
        )

    raw = _detection_text(pdf_path)
    # Some BPI statements space every letter apart ("B P I Credit Card"), so
    # match against the collapsed text or the brand name is never seen.
    text = bpi.normalize_spaced_letters(raw)
    # Other BPI statements use a custom font with no Unicode mapping, so
    # pdftotext returns garbled characters - that garbling is itself a
    # reliable signal, on top of the plain-text markers each bank exposes.
    # UnionBank is checked first: its statements can list a "BPI BILLS
    # PAYMENT" transaction, which would otherwise look like a BPI marker.
    if "unionbank" in text.lower() or "REWARDS VISA" in text.upper():
        return unionbank.parse(pdf_path, source_label)
    if "BPI" in text.upper() or _looks_garbled(text):
        return bpi.parse(pdf_path, source_label, progress_cb=progress_cb)
    raise UnknownBankFormatError(
        f"Could not detect statement format for {source_label}. "
        "Only BPI and UnionBank e-statements are currently supported."
    )


def _looks_garbled(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 20:
        return False
    ascii_letters = [c for c in letters if c.isascii()]
    return (len(ascii_letters) / len(letters)) < 0.5
