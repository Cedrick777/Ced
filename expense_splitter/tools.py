"""Locating the external tools (qpdf, poppler, tesseract).

When shipped as a packaged app, the tools live in a `vendor/` folder next to
the executable (each in its own original directory structure, so e.g.
tesseract finds its tessdata relative to its own exe). During development
they're simply expected on PATH. Resolution order:

1. `EXPENSE_SPLITTER_TOOLS` env var, if set (a directory searched recursively)
2. `vendor/` next to the frozen executable (PyInstaller) or the repo root
3. the system PATH
"""
import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path


def _vendor_dirs() -> list[Path]:
    dirs = []
    env_dir = os.environ.get("EXPENSE_SPLITTER_TOOLS")
    if env_dir and Path(env_dir).is_dir():
        dirs.append(Path(env_dir))
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    if (base / "vendor").is_dir():
        dirs.append(base / "vendor")
    return dirs


@lru_cache(maxsize=None)
def tool_path(name: str) -> str:
    """Absolute path to `name` (e.g. "qpdf"), preferring vendored copies."""
    exe = f"{name}.exe" if os.name == "nt" else name
    for vendor in _vendor_dirs():
        direct = vendor / exe
        if direct.is_file():
            return str(direct)
        for candidate in sorted(vendor.glob(f"**/{exe}")):
            if candidate.is_file():
                return str(candidate)
    return shutil.which(name) or name
