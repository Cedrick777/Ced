"""Pinning an amount to one person and letting the rest share the remainder.

Skipped when no display is available; on Windows and macOS Tk initialises
fine, so these run there.
"""
from datetime import date

import pytest

from expense_splitter.models import Transaction

tk = pytest.importorskip("tkinter")


@pytest.fixture
def app():
    from expense_splitter.gui import ExpenseSplitterApp

    try:
        instance = ExpenseSplitterApp()
    except tk.TclError as exc:  # no display
        pytest.skip(f"no display available: {exc}")
    instance.people = ["Ced", "Cy", "Erik"]
    instance.transactions = [
        Transaction(date(2026, 7, 17), "Sample Dinner", 500.0, "t", bank="BPI")
    ]
    instance._build_review_screen()
    instance.update()
    yield instance
    instance.destroy()


def amounts(row, people):
    return {name: row["amounts"][name].get() for name in people}


def test_pinned_amount_leaves_the_rest_to_split_the_remainder(app):
    row = app.row_widgets[0]
    row["checks"]["Ced"].set(True)
    app._recompute_row(row)
    row["amounts"]["Ced"].set("165")

    for name in ("Cy", "Erik"):
        row["checks"][name].set(True)
        app._recompute_row(row)

    assert amounts(row, app.people) == {"Ced": "165", "Cy": "167.50", "Erik": "167.50"}


def test_second_pin_leaves_the_remainder_to_the_last_person(app):
    row = app.row_widgets[0]
    for name in app.people:
        row["checks"][name].set(True)
    app._recompute_row(row)

    row["amounts"]["Ced"].set("165")
    row["amounts"]["Cy"].set("170")

    assert row["amounts"]["Erik"].get() == "165.00"


def test_typing_an_amount_ticks_that_person(app):
    row = app.row_widgets[0]
    row["amounts"]["Cy"].set("200")

    assert row["checks"]["Cy"].get() is True
    assert "Cy" in row["pinned"]


def test_clearing_the_box_unpins_and_rejoins_the_even_split(app):
    row = app.row_widgets[0]
    for name in ("Ced", "Cy"):
        row["checks"][name].set(True)
    app._recompute_row(row)
    row["amounts"]["Ced"].set("400")
    assert row["amounts"]["Cy"].get() == "100.00"

    row["amounts"]["Ced"].set("")

    assert "Ced" not in row["pinned"]
    assert amounts(row, ["Ced", "Cy"]) == {"Ced": "250.00", "Cy": "250.00"}


def test_unticking_a_pinned_person_releases_their_amount(app):
    row = app.row_widgets[0]
    for name in ("Ced", "Cy"):
        row["checks"][name].set(True)
    app._recompute_row(row)
    row["amounts"]["Ced"].set("165")

    row["checks"]["Ced"].set(False)
    app._recompute_row(row)

    assert "Ced" not in row["pinned"]
    assert row["amounts"]["Ced"].get() == ""
    assert row["amounts"]["Cy"].get() == "500.00"


def test_row_total_is_flagged_when_the_shares_do_not_add_up(app):
    row = app.row_widgets[0]
    for name in ("Ced", "Cy"):
        row["checks"][name].set(True)
    app._recompute_row(row)
    # pin both, leaving 165 of the 500 on no one
    row["amounts"]["Ced"].set("165")
    row["amounts"]["Cy"].set("170")

    assert "danger" in str(row["total_label"].cget("style")).lower()


def test_row_total_is_unflagged_once_it_balances(app):
    row = app.row_widgets[0]
    for name in app.people:
        row["checks"][name].set(True)
    app._recompute_row(row)

    assert "danger" not in str(row["total_label"].cget("style")).lower()


def test_pinned_entry_is_styled_differently(app):
    row = app.row_widgets[0]
    row["checks"]["Ced"].set(True)
    app._recompute_row(row)
    row["amounts"]["Ced"].set("165")

    assert row["entries"]["Ced"].cget("style") == "Pinned.TEntry"
    assert row["entries"]["Cy"].cget("style") == "TEntry"


def test_committing_an_amount_formats_it_to_two_decimals(app):
    row = app.row_widgets[0]
    row["checks"]["Ced"].set(True)
    app._recompute_row(row)
    row["amounts"]["Ced"].set("165.5")

    app._on_amount_committed(row, "Ced")

    assert row["amounts"]["Ced"].get() == "165.50"


def test_split_everything_evenly_drops_pinned_amounts(app):
    row = app.row_widgets[0]
    row["checks"]["Ced"].set(True)
    app._recompute_row(row)
    row["amounts"]["Ced"].set("400")

    app._select_all_everywhere()

    assert row["pinned"] == set()
    assert round(sum(float(v) for v in amounts(row, app.people).values()), 2) == 500.0


def test_totals_count_pinned_and_auto_shares_alike(app):
    row = app.row_widgets[0]
    for name in app.people:
        row["checks"][name].set(True)
    app._recompute_row(row)
    row["amounts"]["Ced"].set("300")
    app.update()

    assert "300.00" in app.person_total_labels["Ced"].cget("text")
    assert "500.00" in app.grand_total_label.cget("text")
