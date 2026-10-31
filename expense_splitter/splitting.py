"""Interactive per-transaction split assignment.

For each transaction we ask which people were involved and default to an
even split among them; the user can override with custom amounts when a
transaction wasn't split evenly (e.g. someone only had part of the bill).
Progress is saved after every transaction so a session can be resumed.
"""
import json
from pathlib import Path

from .models import Transaction


def assign_splits(transactions: list[Transaction], people: list[str], progress_path: Path | None = None):
    resume_index = 0
    if progress_path and progress_path.exists():
        saved = json.loads(progress_path.read_text())
        if saved.get("people") == people and len(saved.get("splits", [])) <= len(transactions):
            for txn, split in zip(transactions, saved["splits"]):
                txn.split = split
            resume_index = len(saved["splits"])
            if resume_index:
                print(f"Resuming: {resume_index}/{len(transactions)} transactions already split.")

    print("\nFor each transaction, choose who it should be split between.")
    print("People: " + ", ".join(f"{i + 1}={name}" for i, name in enumerate(people)))
    print("Enter numbers separated by commas (e.g. '1,3'), 'a' for everyone, or 'c' for a custom split.\n")

    for idx in range(resume_index, len(transactions)):
        txn = transactions[idx]
        print(f"[{idx + 1}/{len(transactions)}] {txn.txn_date}  {txn.description}  -  {txn.amount:,.2f}")
        txn.split = _prompt_split(txn, people)
        if progress_path:
            _save_progress(progress_path, people, transactions[: idx + 1])

    return transactions


def _prompt_split(txn: Transaction, people: list[str]) -> dict:
    while True:
        raw = input("  Who? ").strip().lower()
        if raw == "c":
            return _prompt_custom_split(txn, people)
        if raw == "a":
            selected = list(people)
        else:
            selected = _parse_selection(raw, people)
        if not selected:
            print("  Please select at least one person (or 'c' for custom).")
            continue
        share = round(txn.amount / len(selected), 2)
        split = {name: share for name in selected}
        _fix_rounding(split, txn.amount)
        return split


def _prompt_custom_split(txn: Transaction, people: list[str]) -> dict:
    print(f"  Enter each person's amount (must total {txn.amount:,.2f}); leave blank for 0.")
    split = {}
    for name in people:
        while True:
            raw = input(f"    {name}: ").strip()
            if raw == "":
                break
            try:
                split[name] = float(raw)
                break
            except ValueError:
                print("    Please enter a number.")
    total = sum(split.values())
    if abs(total - txn.amount) > 0.01:
        print(f"  Warning: entered amounts total {total:,.2f}, statement amount is {txn.amount:,.2f}.")
    return split


def _parse_selection(raw: str, people: list[str]) -> list[str]:
    selected = []
    for token in raw.replace(" ", "").split(","):
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(people):
            selected.append(people[int(token) - 1])
        else:
            matches = [p for p in people if p.lower() == token]
            if matches:
                selected.append(matches[0])
    return selected


def allocate_split(total: float, selected: list[str], fixed: dict[str, float]) -> dict:
    """Work out each selected person's share of `total`.

    Anyone in `fixed` keeps the amount typed for them; everyone else
    selected splits whatever is left over, evenly. So on a 500 bill with
    Ced fixed at 165, Cy and Erik each take 167.50.

    `fixed` entries for people who aren't selected are ignored. The
    remainder can go negative if the fixed amounts overshoot the total -
    that's left visible rather than clamped, so the row reads as wrong
    instead of quietly rebalancing behind the user.
    """
    locked = {name: fixed[name] for name in selected if name in fixed}
    auto = [name for name in selected if name not in locked]

    split = dict(locked)
    if auto:
        remainder = round(total - sum(locked.values()), 2)
        share = round(remainder / len(auto), 2)
        shares = {name: share for name in auto}
        _fix_rounding(shares, remainder)
        split.update(shares)
    return {name: split[name] for name in selected}


def unallocated(total: float, split: dict) -> float:
    """How much of `total` no one is carrying (0.00 when the row foots)."""
    return round(total - sum(split.values()), 2)


def _fix_rounding(split: dict, total: float) -> None:
    """Even splits of amounts like 100/3 leave a fractional centavo gap
    after rounding; put it on the first person so the row still foots."""
    if not split:
        return
    diff = round(total - sum(split.values()), 2)
    if diff:
        first_key = next(iter(split))
        split[first_key] = round(split[first_key] + diff, 2)


def _save_progress(path: Path, people: list[str], transactions: list[Transaction]) -> None:
    data = {
        "people": people,
        "splits": [t.split for t in transactions],
    }
    path.write_text(json.dumps(data, indent=2))
