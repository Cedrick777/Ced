"""Command-line entry point.

Usage:
    python -m expense_splitter statement1.pdf statement2.pdf \\
        --people Cy Ced Erik Pondo \\
        --output output/july_expenses.xlsx

Each PDF's password is requested interactively (via getpass, so it is never
echoed or stored). Statements are decrypted into a temp file that is deleted
immediately after parsing.
"""
import argparse
import getpass
from pathlib import Path

from . import parsers
from .unlock import StatementUnlockError, is_encrypted, unlocked_statement
from .splitting import assign_splits
from .export_xlsx import write_xlsx


def main():
    args = _parse_args()

    all_transactions = []
    for pdf_path in args.statements:
        pdf_path = Path(pdf_path)
        # Only prompt for statements that are actually password-protected.
        password = (
            getpass.getpass(f"Password for {pdf_path.name}: ")
            if is_encrypted(pdf_path)
            else ""
        )
        try:
            with unlocked_statement(pdf_path, password) as plain_path:
                transactions = parsers.parse(plain_path, source_label=pdf_path.name)
        except StatementUnlockError as e:
            print(f"Error: {e}")
            continue
        print(f"  [{pdf_path.name}] found {len(transactions)} transaction(s)")
        all_transactions.extend(transactions)

    if not all_transactions:
        print("No transactions found across the given statements. Nothing to export.")
        return

    progress_path = Path(args.output).with_suffix(".split.json") if args.resume else None
    assign_splits(all_transactions, args.people, progress_path)

    write_xlsx(all_transactions, args.people, Path(args.output))
    print(f"\nWrote {len(all_transactions)} transactions to {args.output}")
    if progress_path and progress_path.exists():
        progress_path.unlink()


def _parse_args():
    parser = argparse.ArgumentParser(description="Parse bank e-statements and split expenses.")
    parser.add_argument("statements", nargs="+", help="Path(s) to password-protected statement PDFs")
    parser.add_argument("--people", nargs="+", required=True, help="Names of people to split expenses between")
    parser.add_argument("--output", default="output/expenses.xlsx", help="Output .xlsx path")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Save split progress to a .split.json file next to the output so an interrupted run can be resumed",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
