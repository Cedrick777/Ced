# Ced

Two small tools live in this repo:

- **[Expense tracker](#expense-tracker)** — reads password-protected BPI and
  UnionBank credit card e-statements and splits every transaction into an
  Excel sheet.
- **[AULA F75 pet](aula_pet/README.md)** — a Tamagotchi-style virtual pet for
  the little screen on an AULA F75 keyboard.

---

# Expense Tracker

Reads password-protected BPI and UnionBank credit card e-statements (PDF),
extracts every transaction, lets you split each one between a group of
people, and writes an Excel file in the same layout as a manually-tracked
spreadsheet: `Date | Merchant | Total | <person columns> | Total row`.

Runs entirely on your own machine. Statements are decrypted to a temp file
for the duration of parsing only, and the temp file is deleted immediately
afterward. Passwords are entered interactively (never stored, never logged,
never committed).

## How the two statement formats are read

- **UnionBank**: the PDF's text extracts cleanly, so `pdftotext -layout` +
  regex reads the transaction table directly.
- **BPI**: the PDF embeds a custom font with no Unicode mapping, so plain
  text extraction returns garbled characters. Each page is rendered to a
  300dpi image and read with Tesseract OCR instead.

The bank format is auto-detected per file — you don't need to specify it.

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

```bash
python -m expense_tracker statement1.pdf statement2.pdf \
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
  bank means adding a new module under `expense_tracker/parsers/` that
  returns a list of `Transaction` objects — `unionbank.py` (text-based) or
  `bpi.py` (OCR-based) are the two templates to start from.

## Running tests

```bash
pip install pytest
pytest tests/ -v
```

Tests run against fabricated sample statement text (not real financial
data) — no PDFs are committed to this repo, since e-statements always
contain personal financial information.
