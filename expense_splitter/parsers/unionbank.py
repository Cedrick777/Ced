"""Parser for UnionBank e-statements.

These PDFs extract cleanly as text (no font-encoding issues), so we just
shell out to `pdftotext -layout` and regex the transaction table. Rows look
like:

    04/17/26   04/18/26   JOLLIBEE JB3972, PASAY              PHP    995.00
    05/04/26   05/05/26   BPI BILLS PAYMENT -EONLINE & EMOBILE PHP -8,852.71
"""
import re
import subprocess
from datetime import datetime
from pathlib import Path

from ..models import Transaction
from ..tools import tool_path

_LINE_RE = re.compile(
    r"^\s*(\d{2}/\d{2}/\d{2})\s+(\d{2}/\d{2}/\d{2})\s+(.+?)\s+"
    r"(?:PHP|P)\s*(-?[\d,]+\.\d{2})\s*$"
)


def _extract_text(pdf_path: Path) -> str:
    result = subprocess.run(
        [tool_path("pdftotext"), "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout or ""


def parse(pdf_path: Path, source_label: str):
    text = _extract_text(pdf_path)
    transactions = []
    skipped_credits = 0
    for line in text.splitlines():
        match = _LINE_RE.match(line)
        if not match:
            continue
        _txn_date_str, post_date_str, description, amount_str = match.groups()
        amount = float(amount_str.replace(",", ""))
        if amount <= 0:
            # Payments/credits (e.g. "BPI BILLS PAYMENT") aren't expenses.
            skipped_credits += 1
            continue
        txn_date = datetime.strptime(post_date_str, "%m/%d/%y").date()
        transactions.append(
            Transaction(
                txn_date=txn_date,
                description=description.strip(),
                amount=amount,
                source_file=source_label,
                bank="UB",
            )
        )
    if skipped_credits:
        print(f"  [{source_label}] skipped {skipped_credits} payment/credit line(s) (not expenses)")
    return transactions
