"""Review-table behaviour: bulk selection, column toggles, split maths.

Skipped when no display is available (headless CI); on Windows and macOS Tk
initialises fine, so these run there.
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
        Transaction(date(2026, 7, 17), "Sample Diner", 1258.13, "t", bank="BPI"),
        Transaction(date(2026, 7, 27), "Sample Hardware", 2499.00, "t", bank="UB"),
    ]
    instance._build_review_screen()
    instance.update()
    yield instance
    instance.destroy()


def test_truncate_adds_ellipsis_only_when_needed():
    from expense_splitter.gui import _truncate

    assert _truncate("short", 20) == "short"
    long = _truncate("A VERY LONG MERCHANT NAME, SOMEWHERE", 10)
    assert long.endswith("…") and len(long) == 10


def test_split_everything_evenly_fills_every_row(app):
    app._select_all_everywhere()

    for row in app.row_widgets:
        amounts = [float(row["amounts"][n].get()) for n in app.people]
        assert round(sum(amounts), 2) == row["txn"].amount


def test_clear_all_empties_every_row(app):
    app._select_all_everywhere()
    app._clear_all()

    for row in app.row_widgets:
        assert all(row["amounts"][n].get() == "" for n in app.people)


def test_column_toggle_turns_a_person_on_then_off(app):
    app._toggle_column("Cy")
    assert all(row["checks"]["Cy"].get() for row in app.row_widgets)
    # every row is now Cy-only, so Cy carries each full amount
    assert all(
        float(row["amounts"]["Cy"].get()) == row["txn"].amount for row in app.row_widgets
    )

    app._toggle_column("Cy")
    assert not any(row["checks"]["Cy"].get() for row in app.row_widgets)


def test_amount_box_is_shown_only_for_ticked_people(app):
    row = app.row_widgets[0]
    row["checks"]["Ced"].set(True)
    app._recompute_row(row)

    assert row["entries"]["Ced"].winfo_manager() == "place"
    assert row["entries"]["Cy"].winfo_manager() == ""


def test_totals_track_the_entered_amounts(app):
    app._select_all_everywhere()
    app.update()

    grand = sum(t.amount for t in app.transactions)
    shown = app.grand_total_label.cget("text")
    assert f"{grand:,.2f}" in shown


def test_each_person_header_sits_above_its_toggle(app):
    """The bug this guards: header and rows drifting apart, so a person's
    toggle rendered under a different column than their name."""
    import ttkbootstrap as ttk

    widgets = []

    def walk(w):
        for child in w.winfo_children():
            widgets.append(child)
            walk(child)

    walk(app)
    headers = {
        w.cget("text"): w.winfo_rootx()
        for w in widgets
        if isinstance(w, ttk.Label) and w.cget("text") in [p.upper() for p in app.people]
    }
    # every row repeats the same column positions, so dedupe to one per column
    toggles = sorted({w.winfo_rootx() for w in widgets if isinstance(w, ttk.Checkbutton)})
    assert len(toggles) == len(app.people)

    for name, toggle_x in zip(app.people, toggles):
        assert abs(toggle_x - headers[name.upper()]) <= 4, f"{name} toggle is not under its header"
