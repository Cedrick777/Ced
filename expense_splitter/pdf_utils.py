"""Password-protected PDF handling.

Statements are decrypted into a private temp directory for the lifetime of a
single `with` block and removed as soon as it exits. Passwords are only ever
held in memory for the duration of the qpdf subprocess call - never logged,
never written to disk.
"""
import contextlib
import shutil
import subprocess
import tempfile
from pathlib import Path

from .tools import tool_path


class PdfUnlockError(RuntimeError):
    """Raised when qpdf cannot open a PDF with the given password."""


def is_encrypted(pdf_path: Path) -> bool:
    """Whether the PDF needs a password at all.

    `qpdf --is-encrypted` exits 0 when encrypted and 2 when not. Anything
    else (a missing or unreadable file) is reported as not encrypted so the
    normal decrypt path raises the real error with qpdf's own message.
    """
    result = subprocess.run(
        [tool_path("qpdf"), "--is-encrypted", str(pdf_path)],
        capture_output=True,
    )
    return result.returncode == 0


@contextlib.contextmanager
def decrypted_pdf(pdf_path: Path, password: str):
    """Decrypt `pdf_path` with `password` and yield the path to a plaintext copy.

    The plaintext copy lives in a temp dir that is deleted on exit, even if
    the caller raises.
    """
    tmp_dir = Path(tempfile.mkdtemp(prefix="expense_splitter_"))
    out_path = tmp_dir / "decrypted.pdf"
    try:
        result = subprocess.run(
            [tool_path("qpdf"), f"--password={password}", "--decrypt", str(pdf_path), str(out_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        # qpdf exit codes: 0 = success, 3 = success with warnings. Bank PDFs
        # (BPI's in particular) are structurally quirky and routinely trigger
        # warnings even though decryption worked, so 3 must not be a failure.
        if result.returncode not in (0, 3) or not out_path.exists():
            stderr = (result.stderr or "").strip()
            if "invalid password" in stderr.lower():
                raise PdfUnlockError(f"{pdf_path.name}: wrong password")
            raise PdfUnlockError(f"{pdf_path.name}: qpdf could not decrypt it - {stderr[:300]}")
        yield out_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
