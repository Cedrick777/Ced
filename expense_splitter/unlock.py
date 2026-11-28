"""Opening password-protected statement files.

Statements arrive either as PDFs or, from UnionBank, as encrypted Excel
workbooks. Both are unlocked into a private temp directory for the lifetime
of a single `with` block and removed as soon as it exits. Passwords are only
ever held in memory for the duration of the unlock - never logged, never
written to disk.
"""
import contextlib
import shutil
import subprocess
import tempfile
from pathlib import Path

from .tools import tool_path

_EXCEL_SUFFIXES = {".xlsx", ".xlsm", ".xls"}


class StatementUnlockError(RuntimeError):
    """Raised when a statement can't be opened with the given password."""


# The old name, kept so existing callers and tests keep working.
PdfUnlockError = StatementUnlockError


def is_excel(path: Path) -> bool:
    return path.suffix.lower() in _EXCEL_SUFFIXES


def is_encrypted(path: Path) -> bool:
    """Whether the statement needs a password at all."""
    if is_excel(path):
        return _is_excel_encrypted(path)
    return _is_pdf_encrypted(path)


@contextlib.contextmanager
def unlocked_statement(path: Path, password: str):
    """Yield a readable copy of `path`, decrypting it if it is protected."""
    if is_excel(path):
        with _decrypted_excel(path, password) as readable:
            yield readable
    else:
        with decrypted_pdf(path, password) as readable:
            yield readable


# ----------------------------------------------------------------- PDF

def _is_pdf_encrypted(pdf_path: Path) -> bool:
    """`qpdf --is-encrypted` exits 0 when encrypted and 2 when not. Anything
    else (a missing or unreadable file) is reported as not encrypted so the
    normal decrypt path raises the real error with qpdf's own message."""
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
                raise StatementUnlockError(f"{pdf_path.name}: wrong password")
            raise StatementUnlockError(
                f"{pdf_path.name}: qpdf could not decrypt it - {stderr[:300]}"
            )
        yield out_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# --------------------------------------------------------------- Excel

def _office_file(handle):
    """Import msoffcrypto lazily, with an error that says what to do.

    Reporting the import failure as "not encrypted" would be worse than
    useless: the app would skip the password prompt and then fail further
    in with something cryptic about zip files.
    """
    try:
        import msoffcrypto
    except ImportError as exc:
        raise StatementUnlockError(
            "Reading password-protected Excel statements needs the "
            "'msoffcrypto-tool' package. Install it with:  "
            "pip install -r requirements.txt"
        ) from exc
    return msoffcrypto.OfficeFile(handle)


# An encrypted Office file is an OLE compound document; an ordinary .xlsx is
# a zip starting "PK". Checking the signature needs no third-party library,
# so detection keeps working even when msoffcrypto is missing.
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _is_excel_encrypted(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            return handle.read(len(_OLE_MAGIC)) == _OLE_MAGIC
    except OSError:
        return False


@contextlib.contextmanager
def _decrypted_excel(path: Path, password: str):
    """Yield a readable workbook path, decrypting it when protected."""
    if not _is_excel_encrypted(path):
        yield path
        return

    tmp_dir = Path(tempfile.mkdtemp(prefix="expense_splitter_"))
    out_path = tmp_dir / f"decrypted{path.suffix.lower()}"
    try:
        try:
            with path.open("rb") as source, out_path.open("wb") as target:
                office = _office_file(source)
                office.load_key(password=password)
                office.decrypt(target)
        except StatementUnlockError:
            raise
        except Exception as exc:
            # msoffcrypto raises a mix of types for a bad password; the
            # distinction that matters to the user is wrong-password versus
            # not-a-workbook.
            if "password" in str(exc).lower():
                raise StatementUnlockError(f"{path.name}: wrong password") from exc
            raise StatementUnlockError(
                f"{path.name}: could not open the workbook - {str(exc)[:300]}"
            ) from exc
        yield out_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
