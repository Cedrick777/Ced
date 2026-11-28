# Expense Splitter

Reads password-protected BPI and UnionBank credit card e-statements -
PDFs, and UnionBank's encrypted `.xlsx` export - extracts every
transaction, lets you split each one between a group of people, and
exports the result as **Excel or PDF**.

- The Excel file keeps the familiar layout (`Date | Merchant | Total |
  <person columns> | Total row`) and adds a **Charts** sheet — total per
  person, top merchants, and spending by day — driven by live formulas, so
  the charts update if you edit the sheet afterward.
- The PDF is a shareable report: per-person summary, per-person and
  top-merchant charts, and the full split table.

Runs entirely on your own machine. Statements are decrypted to a temp file
for the duration of parsing only, and the temp file is deleted immediately
afterward. Passwords are entered interactively (never stored, never logged,
never committed).

## Quick start — open it like an app

Double-click **`Expense Splitter.bat`** in this folder. That's it.

To make it feel like a real installed app, right-click that file →
**Show more options → Send to → Desktop (create shortcut)**. Then
right-click the new desktop shortcut → **Properties → Change Icon...** →
**Browse** → pick `assets\expense_splitter.ico`, and rename the shortcut
to *Expense Splitter*. You can also drag it onto the taskbar or Start menu
to pin it.

The launcher needs Python plus the three helper tools installed once on
this computer (see **Setup** below). To hand the app to someone who has
none of that, see **Shipping as a standalone .exe**.

## How the statement formats are read

- **UnionBank (PDF)**: the text extracts cleanly, so `pdftotext -layout` +
  regex reads the transaction table directly.
- **UnionBank (.xlsx)**: the downloaded workbook is encrypted with a
  passcode shown at download time. It's decrypted with `msoffcrypto-tool`
  and read with `openpyxl`; the transaction table is found by its
  `DATE / DESCRIPTION / AMOUNT` header row rather than a fixed cell, so a
  summary block of a different height doesn't break it.
- **BPI** issues two kinds of PDF, and both are handled:
  - Newer ones carry real text, but with the letters of some words spaced
    apart (`A m o u n t`); those runs are collapsed before parsing.
  - Older ones embed a custom font with no Unicode mapping, so extraction
    returns garbled characters — each page is rendered to a 300dpi image
    and read with Tesseract OCR instead.

  Text extraction is tried first and OCR is the fallback, so a text-based
  statement parses in well under a second instead of ~10s of OCR.

The format is auto-detected per file — you don't need to specify it, and
PDFs and spreadsheets can be mixed in one run. Password protection is
detected too: the app only asks for a password on files that have one.

## Setup

System dependencies (install once):

```bash
# Debian/Ubuntu
sudo apt-get install poppler-utils tesseract-ocr qpdf

# macOS
brew install poppler tesseract qpdf
```

Python dependencies:

```bash
pip install -r requirements.txt
```

## Usage

### GUI (recommended)

```bash
python -m expense_splitter.gui
```

Opens a window: add your statement PDFs and their passwords, list the
people to split between, click "Process statements," then tick who shares
each transaction (amounts split evenly among however many you tick,
editable per cell for an uneven split) while a live running total per
person updates at the bottom. Click "Export to Excel..." to save the
result and optionally open it right away. No terminal commands needed
after launching it.

While statements are being read, the status line shows exactly what's
happening (unlocking, which file, which OCR page) instead of appearing to
freeze - BPI statements take longer since each page has to be OCR'd.

Requires Tkinter, which ships with the standard Python installer on
Windows and macOS, plus `ttkbootstrap` for the styling (installed via
`pip install -r requirements.txt`).

### CLI

```bash
python -m expense_splitter statement1.pdf statement2.pdf \
    --people Cy Ced Erik Pondo \
    --output output/july_expenses.xlsx
```

You'll be prompted for each PDF's password, then walked through every
transaction found across all statements combined:

```
[3/19] 2026-06-30  Shell Treetops Service  -  2,016.71
  Who? 1,2
```

- Enter comma-separated numbers (or names) for who shares that transaction —
  it splits evenly among them.
- Enter `a` to split among everyone.
- Enter `c` for a custom, uneven split (e.g. one person only had part of the
  bill) — you'll be asked to type each person's amount directly.

Add `--resume` to save progress after every transaction to a
`<output>.split.json` file, so an interrupted session can be picked back up
by re-running the same command — it's deleted automatically on success.

## Notes / limitations

- Payments, bill credits, and finance charges are excluded automatically
  (anything with a negative or zero amount) — only purchases are treated as
  expenses to split.
- BPI transaction dates carry no year on the statement itself; the year is
  inferred from the statement's own "STATEMENT DATE" header, correctly
  handling December→January statement boundaries.
- Only BPI and UnionBank formats are currently supported. Adding another
  bank means adding a new module under `expense_splitter/parsers/` that
  returns a list of `Transaction` objects — `unionbank.py` (text-based) or
  `bpi.py` (OCR-based) are the two templates to start from.

## Shipping as a standalone .exe (Windows)

End users of the packaged app need no Python, no pip installs, and no
PATH setup - everything ships in one folder with `ExpenseSplitter.exe`.

One-time setup on the machine that builds the app:

1. Create a folder named `vendor` in the repo root, and copy the three
   external tools into it (each as its whole folder, so they keep their
   own DLLs and data files):
   - `vendor\Tesseract-OCR\` - copy all of `C:\Program Files\Tesseract-OCR`
   - `vendor\poppler\` - the extracted poppler folder (must contain
     `...\Library\bin\pdftoppm.exe` and `pdftotext.exe` somewhere inside)
   - `vendor\qpdf\` - the extracted qpdf folder (contains `bin\qpdf.exe`)
2. Run: `packaging\build_exe.bat`

The finished app is the whole `dist\ExpenseSplitter` folder. Zip it and
share; recipients extract anywhere and double-click `ExpenseSplitter.exe`.

The app looks for the tools in `vendor/` next to the exe first, then falls
back to the system PATH - so the same code runs unbundled in development.

## Running tests

```bash
pip install pytest
pytest tests/ -v
```

Tests run against fabricated sample statement text (not real financial
data) — no PDFs are committed to this repo, since e-statements always
contain personal financial information.
