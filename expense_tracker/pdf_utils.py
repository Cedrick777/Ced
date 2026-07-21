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


class PdfUnlockError(RuntimeError):
    """Raised when qpdf cannot open a PDF with the given password."""


@contextlib.contextmanager
def decrypted_pdf(pdf_path: Path, password: str):
    """Decrypt `pdf_path` with `password` and yield the path to a plaintext copy.

    The plaintext copy lives in a temp dir that is deleted on exit, even if
    the caller raises.
    """
    tmp_dir = Path(tempfile.mkdtemp(prefix="expense_tracker_"))
    out_path = tmp_dir / "decrypted.pdf"
    try:
        result = subprocess.run(
            ["qpdf", f"--password={password}", "--decrypt", str(pdf_path), str(out_path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise PdfUnlockError(
                f"Could not open {pdf_path.name} with the given password: "
                f"{result.stderr.strip()}"
            )
        yield out_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
