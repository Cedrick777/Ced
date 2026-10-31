"""Entry point for the Expense Splitter desktop app.

Used both by the double-click launcher and by the PyInstaller build. When
launched with pythonw.exe (or as a windowed .exe) there is no console, so a
startup crash would otherwise vanish silently - anything unexpected is
written to expense_splitter_error.log next to this file and shown in a
dialog.
"""
import sys
import traceback
from pathlib import Path


def main() -> int:
    try:
        from expense_splitter.gui import main as gui_main

        gui_main()
        return 0
    except Exception:
        details = traceback.format_exc()
        log_path = Path(__file__).resolve().parent / "expense_splitter_error.log"
        try:
            log_path.write_text(details, encoding="utf-8")
        except OSError:
            log_path = None
        _report(details, log_path)
        return 1


def _report(details: str, log_path: Path | None) -> None:
    where = f"\n\nSaved to:\n{log_path}" if log_path else ""
    message = f"Expense Splitter could not start.\n\n{details.strip().splitlines()[-1]}{where}"
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Expense Splitter", message)
        root.destroy()
    except Exception:
        print(details, file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
