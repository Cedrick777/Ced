import subprocess
from pathlib import Path

from . import bpi, unionbank


class UnknownBankFormatError(RuntimeError):
    pass


def _first_page_text(pdf_path: Path) -> str:
    result = subprocess.run(
        ["pdftotext", "-f", "1", "-l", "1", "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
    )
    return result.stdout


def parse(pdf_path: Path, source_label: str):
    """Auto-detect the statement's bank and return a list of Transactions."""
    text = _first_page_text(pdf_path)
    # BPI's PDFs use a custom font with no Unicode mapping, so pdftotext
    # returns garbled characters for them - that garbling is itself a
    # reliable signal, on top of the plain-text markers UnionBank exposes.
    if "unionbank" in text.lower() or "REWARDS VISA" in text:
        return unionbank.parse(pdf_path, source_label)
    if "BPI" in text or _looks_garbled(text):
        return bpi.parse(pdf_path, source_label)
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
