import subprocess
from pathlib import Path

import pytest

from expense_splitter.unlock import StatementUnlockError, is_encrypted, unlocked_statement

_MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    b"trailer<</Root 1 0 R>>\n"
)


@pytest.fixture
def plain_pdf(tmp_path) -> Path:
    path = tmp_path / "plain.pdf"
    path.write_bytes(_MINIMAL_PDF)
    # let qpdf normalize it into a structurally valid file
    fixed = tmp_path / "fixed.pdf"
    subprocess.run(["qpdf", str(path), str(fixed)], capture_output=True)
    return fixed if fixed.exists() else path


def test_unencrypted_pdf_needs_no_password(plain_pdf):
    assert is_encrypted(plain_pdf) is False


def test_encrypted_pdf_is_detected(plain_pdf, tmp_path):
    locked = tmp_path / "locked.pdf"
    subprocess.run(
        ["qpdf", "--encrypt", "pw", "pw", "256", "--", str(plain_pdf), str(locked)],
        capture_output=True,
    )
    assert is_encrypted(locked) is True


def test_unencrypted_pdf_opens_with_empty_password(plain_pdf):
    with unlocked_statement(plain_pdf, "") as out:
        assert out.exists()


def test_wrong_password_raises(plain_pdf, tmp_path):
    locked = tmp_path / "locked.pdf"
    subprocess.run(
        ["qpdf", "--encrypt", "right", "right", "256", "--", str(plain_pdf), str(locked)],
        capture_output=True,
    )
    with pytest.raises(StatementUnlockError, match="wrong password"):
        with unlocked_statement(locked, "wrong"):
            pass
