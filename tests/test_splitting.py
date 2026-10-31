from datetime import date

from expense_splitter.models import Transaction
from expense_splitter.splitting import _fix_rounding, _parse_selection


def test_parse_selection_by_number():
    people = ["Cy", "Ced", "Erik", "Pondo"]
    assert _parse_selection("1,3", people) == ["Cy", "Erik"]


def test_parse_selection_by_name():
    people = ["Cy", "Ced", "Erik", "Pondo"]
    assert _parse_selection("ced,pondo", people) == ["Ced", "Pondo"]


def test_fix_rounding_puts_remainder_on_first_person():
    split = {"Cy": 33.33, "Ced": 33.33, "Erik": 33.33}
    _fix_rounding(split, 100.0)
    assert round(sum(split.values()), 2) == 100.0
    assert split["Cy"] == 33.34


def test_even_split_sums_to_total():
    txn = Transaction(date(2026, 1, 1), "Test", 100.0, "test.pdf")
    share = round(txn.amount / 3, 2)
    split = {name: share for name in ["Cy", "Ced", "Erik"]}
    _fix_rounding(split, txn.amount)
    assert round(sum(split.values()), 2) == txn.amount
