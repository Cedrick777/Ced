"""Desktop GUI for the expense tracker.

Run with:  python -m expense_splitter.gui

Three steps in one window: (1) add statement PDFs and their passwords and
the people to split between, (2) review every extracted transaction and
tick who it's split between, (3) export to Excel.
"""
import os
import sys
import threading
import tkinter as tk
from pathlib import Path

import ttkbootstrap as ttk
from ttkbootstrap.constants import PRIMARY, SECONDARY, SUCCESS, DANGER
from tkinter import filedialog, messagebox

from . import parsers
from .export_pdf import write_pdf
from .export_xlsx import write_xlsx
from .unlock import StatementUnlockError, is_encrypted, unlocked_statement
from .splitting import allocate_split, unallocated

APP_FONT = "Segoe UI"

# Brand-adjacent badge colors so the source bank reads at a glance
# (the text label itself always carries the identity, never color alone).
_BANK_COLORS = {"BPI": "#a41d31", "UB": "#f26522"}

# Table geometry, in pixels. The header and every data row are built from
# cells of exactly these widths, which is what keeps the columns aligned.
_COL_DATE_W = 92
_COL_BANK_W = 58
_COL_MERCHANT_W = 280
_COL_TOTAL_W = 100
_COL_PERSON_W = 132
_ROW_H = 34
_MERCHANT_CHARS = 34
# Shared anchor points inside a person column: the toggle and that
# person's header label both sit at _TOGGLE_X; the amount box and the
# footer total both sit _CELL_PAD in from the right edge.
_TOGGLE_X = 8
_CELL_PAD = 8
# Tint for an amount the user pinned, so it reads apart from the
# shares the app worked out.
_PINNED_STYLE = "Pinned.TEntry"
_PINNED_FILL = "#e3f0fd"
_PINNED_INK = "#1c5cab"


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class _Tooltip:
    """Minimal hover tooltip - this ttkbootstrap build has no ToolTip widget."""

    def __init__(self, widget, text: str):
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")

    def set_text(self, text: str) -> None:
        """Change what's shown without binding another pair of handlers."""
        self.text = text
        self._hide()

    def _show(self, _event=None):
        if self.tip is not None or not self.text:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 2
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(
            self.tip, text=self.text, justify="left", background="#ffffe0",
            relief="solid", borderwidth=1, font=(APP_FONT, 9), padx=6, pady=3,
        ).pack()

    def _hide(self, _event=None):
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None


class ExpenseSplitterApp(ttk.Window):
    def __init__(self):
        super().__init__(title="Expense Splitter", themename="flatly")
        self.geometry("980x680")
        self.minsize(760, 480)
        self._set_window_icon()

        self.statement_files: list[Path] = []
        self.password_vars: dict[Path, tk.StringVar] = {}
        self.needs_password: dict[Path, bool] = {}
        self.people: list[str] = []
        self.transactions: list = []
        self.row_widgets: list[dict] = []
        # True while the code is filling amount boxes, so the write
        # traces can tell its own updates from the user's typing.
        self._writing_amounts = False
        ttk.Style().configure(
            _PINNED_STYLE, fieldbackground=_PINNED_FILL,
            foreground=_PINNED_INK, bordercolor=_PINNED_INK,
        )

        self._build_setup_screen()

    def _set_window_icon(self):
        """Use the bundled .ico for the title bar and taskbar when present.

        Missing or unsupported icons are non-fatal - the app just keeps Tk's
        default rather than failing to open.
        """
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).resolve().parent
        else:
            base = Path(__file__).resolve().parent.parent
        icon = base / "assets" / "expense_splitter.ico"
        if not icon.is_file():
            return
        try:
            self.iconbitmap(str(icon))
        except tk.TclError:
            pass

    # ---------------------------------------------------------------- setup

    def _build_setup_screen(self):
        for widget in self.winfo_children():
            widget.destroy()

        header = ttk.Frame(self, padding=(24, 20, 24, 10))
        header.pack(fill="x")
        ttk.Label(header, text="Expense Splitter", font=(APP_FONT, 20, "bold")).pack(anchor="w")
        ttk.Label(
            header,
            text="Add your statements (PDF or Excel), then decide who splits each expense.",
            bootstyle=SECONDARY,
        ).pack(anchor="w", pady=(2, 0))

        body = ttk.Frame(self, padding=(24, 0, 24, 0))
        body.pack(fill="both", expand=True)

        step1 = ttk.Labelframe(body, text=" 1. Statements ", padding=16)
        step1.pack(fill="x", pady=(0, 16))

        ttk.Button(
            step1, text="+ Add statement(s)", command=self._add_files, bootstyle=PRIMARY
        ).pack(anchor="w")

        self.files_frame = ttk.Frame(step1)
        self.files_frame.pack(fill="x", pady=(12, 0))
        self._render_file_rows()

        step2 = ttk.Labelframe(body, text=" 2. Who's splitting expenses? ", padding=16)
        step2.pack(fill="x", pady=(0, 16))

        entry_row = ttk.Frame(step2)
        entry_row.pack(fill="x")
        self.person_name_var = tk.StringVar()
        name_entry = ttk.Entry(entry_row, textvariable=self.person_name_var, font=(APP_FONT, 11), width=28)
        name_entry.pack(side="left")
        name_entry.bind("<Return>", lambda e: self._add_person())
        ttk.Button(entry_row, text="＋ Add", command=self._add_person, bootstyle=PRIMARY).pack(
            side="left", padx=(8, 0)
        )
        ttk.Label(
            step2, text="Type a name and click ＋ Add (or press Enter).", bootstyle=SECONDARY
        ).pack(anchor="w", pady=(4, 0))

        self.people_frame = ttk.Frame(step2)
        self.people_frame.pack(fill="x", pady=(10, 0))
        self._render_people_chips()

        progress_area = ttk.Frame(body)
        progress_area.pack(fill="x", pady=(4, 0))
        self.progress_bar = ttk.Progressbar(progress_area, mode="indeterminate", bootstyle=PRIMARY)
        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(progress_area, textvariable=self.status_var, bootstyle=SECONDARY)
        self.status_label.pack(anchor="w")

        footer = ttk.Frame(self, padding=(24, 10, 24, 20))
        footer.pack(fill="x", side="bottom")
        self.process_btn = ttk.Button(
            footer, text="Process statements  →", command=self._on_process_clicked, bootstyle=SUCCESS
        )
        self.process_btn.pack(side="right")

    def _render_file_rows(self):
        for widget in self.files_frame.winfo_children():
            widget.destroy()

        if not self.statement_files:
            ttk.Label(self.files_frame, text="No files added yet.", bootstyle=SECONDARY).pack(anchor="w")
            return

        for path in self.statement_files:
            row = ttk.Frame(self.files_frame)
            row.pack(fill="x", pady=4)
            ttk.Label(row, text="📄", font=(APP_FONT, 12)).pack(side="left", padx=(0, 8))
            ttk.Label(row, text=path.name, width=42, anchor="w").pack(side="left")
            if self.needs_password.get(path, True):
                ttk.Label(row, text="Password").pack(side="left", padx=(16, 6))
                pw_var = self.password_vars.setdefault(path, tk.StringVar())
                ttk.Entry(row, textvariable=pw_var, show="•", width=18).pack(side="left")
            else:
                ttk.Label(row, text="🔓 no password needed", width=26, bootstyle=SECONDARY).pack(
                    side="left", padx=(16, 0)
                )
            ttk.Button(
                row, text="Remove", command=lambda p=path: self._remove_file(p),
                bootstyle="danger-outline",
            ).pack(side="left", padx=12)

    def _add_person(self):
        name = self.person_name_var.get().strip()
        if not name:
            return
        if name.lower() in (p.lower() for p in self.people):
            self._set_status(f"{name} is already in the list.", error=True)
            return
        self.people.append(name)
        self.person_name_var.set("")
        self._set_status("")
        self._render_people_chips()

    def _remove_person(self, name: str):
        self.people.remove(name)
        self._render_people_chips()

    def _render_people_chips(self):
        for widget in self.people_frame.winfo_children():
            widget.destroy()

        if not self.people:
            ttk.Label(self.people_frame, text="No one added yet.", bootstyle=SECONDARY).pack(anchor="w")
            return

        for name in self.people:
            chip = ttk.Frame(self.people_frame, padding=(0, 2))
            chip.pack(side="left", padx=(0, 8))
            ttk.Label(chip, text=f"👤 {name}", font=(APP_FONT, 11)).pack(side="left", padx=(0, 4))
            ttk.Button(
                chip, text="✕", width=2, command=lambda n=name: self._remove_person(n),
                bootstyle="danger-outline",
            ).pack(side="left")

    def _add_files(self):
        paths = filedialog.askopenfilenames(
            title="Select statements",
            filetypes=[
                ("Statements", "*.pdf *.xlsx *.xlsm"),
                ("PDF files", "*.pdf"),
                ("Excel files", "*.xlsx *.xlsm"),
            ],
        )
        for p in paths:
            path = Path(p)
            if path not in self.statement_files:
                self.statement_files.append(path)
                self.password_vars[path] = tk.StringVar()
                # Only ask for a password when the file actually has one.
                self.needs_password[path] = is_encrypted(path)
        self._render_file_rows()

    def _remove_file(self, path: Path):
        self.statement_files.remove(path)
        self.password_vars.pop(path, None)
        self.needs_password.pop(path, None)
        self._render_file_rows()

    def _on_process_clicked(self):
        if not self.statement_files:
            self._set_status("Add at least one PDF statement first.", error=True)
            return
        if not self.people:
            self._set_status("Add at least one person first.", error=True)
            return
        # A typed-but-not-added name is almost certainly meant to be included.
        pending = self.person_name_var.get().strip()
        if pending:
            self._add_person()
        for path in self.statement_files:
            if self.needs_password.get(path, True) and not self.password_vars[path].get():
                self._set_status(f"Enter a password for {path.name}.", error=True)
                return

        self.process_btn.configure(state="disabled")
        self.progress_bar.pack(fill="x", pady=(0, 6))
        self.progress_bar.start(12)
        self._set_status("Starting...")
        # Read the passwords here, on the main thread: Tk variables belong to
        # the thread that owns the interpreter, so the worker gets plain
        # strings rather than reaching back into widgets.
        passwords = {path: self.password_vars[path].get() for path in self.statement_files}
        statements = list(self.statement_files)
        threading.Thread(
            target=self._process_statements, args=(statements, passwords), daemon=True
        ).start()

    def _set_status(self, text: str, error: bool = False):
        self.status_var.set(text)
        self.status_label.configure(bootstyle=DANGER if error else SECONDARY)

    def _process_statements(self, statements, passwords):
        all_transactions = []
        errors = []
        for path in statements:
            password = passwords.get(path, "")
            self.after(0, lambda p=path: self._set_status(f"Unlocking {p.name}..."))
            try:
                with unlocked_statement(path, password) as plain_path:
                    def on_progress(current, total, p=path):
                        self.after(
                            0,
                            lambda: self._set_status(
                                f"Reading {p.name} — scanning page {current} of {total}..."
                            ),
                        )

                    self.after(0, lambda p=path: self._set_status(f"Reading {p.name}..."))
                    txns = parsers.parse(plain_path, source_label=path.name, progress_cb=on_progress)
                if not txns:
                    errors.append(
                        f"{path.name}: the statement was read but no transactions were "
                        "recognized in it - its layout may differ from what the parser expects."
                    )
                all_transactions.extend(txns)
            except StatementUnlockError as e:
                errors.append(str(e))
            except parsers.UnknownBankFormatError:
                errors.append(f"{path.name}: unrecognized statement format")
            except Exception as e:  # never leave the window stuck on "Reading..."
                errors.append(f"{path.name}: unexpected error - {e}")

        self.after(0, lambda: self._on_processed(all_transactions, errors))

    def _on_processed(self, transactions, errors):
        # The setup screen's widgets are gone once the review screen is up,
        # so touching them is only safe while they still exist.
        if self.progress_bar.winfo_exists():
            self.progress_bar.stop()
            self.progress_bar.pack_forget()
            self.process_btn.configure(state="normal")
        if errors:
            messagebox.showerror("Some statements failed", "\n".join(errors))
        if not transactions:
            self._set_status("No transactions found. Check passwords and try again.", error=True)
            return
        self.transactions = transactions
        self._build_review_screen()

    # --------------------------------------------------------------- review

    def _build_review_screen(self):
        for widget in self.winfo_children():
            widget.destroy()
        self._fit_window_to_table()

        header = ttk.Frame(self, padding=(24, 20, 24, 10))
        header.pack(fill="x")
        top_row = ttk.Frame(header)
        top_row.pack(fill="x")
        ttk.Label(top_row, text="Who shares each transaction?", font=(APP_FONT, 20, "bold")).pack(side="left")
        ttk.Button(top_row, text="← Start over", command=self._build_setup_screen, bootstyle="secondary-outline").pack(
            side="right"
        )
        ttk.Label(
            header,
            text=(
                "Tick who's in on each one to split it evenly. Type an amount to pin that "
                "person's share (shown in blue) — whoever else is ticked splits the rest."
            ),
            bootstyle=SECONDARY,
        ).pack(anchor="w", pady=(2, 0))

        bulk = ttk.Frame(self, padding=(24, 4, 24, 0))
        bulk.pack(fill="x")
        ttk.Button(
            bulk, text="Split everything evenly", command=self._select_all_everywhere, bootstyle="primary-outline"
        ).pack(side="left")
        ttk.Button(
            bulk, text="Clear all", command=self._clear_all, bootstyle="secondary-outline"
        ).pack(side="left", padx=(8, 0))
        ttk.Label(
            bulk, text="Tip: click a person's name in the header to toggle their whole column.",
            bootstyle=SECONDARY,
        ).pack(side="left", padx=(12, 0))

        # The header and the rows are laid out with identical fixed-pixel
        # column widths, so they cannot drift out of alignment the way two
        # independent grids do.
        table_header = ttk.Frame(self, padding=(24, 10, 24, 4))
        table_header.pack(fill="x")
        self._header_cell(table_header, "DATE", _COL_DATE_W, "w")
        self._header_cell(table_header, "BANK", _COL_BANK_W, "w")
        self._header_cell(table_header, "MERCHANT", _COL_MERCHANT_W, "w")
        self._header_cell(table_header, "TOTAL", _COL_TOTAL_W, "e")
        for name in self.people:
            # Placed at the same x as the row toggles below, so a person's
            # name sits directly above the control it labels.
            self._header_cell(
                table_header, name.upper(), _COL_PERSON_W, "w",
                x=_TOGGLE_X, on_click=lambda n=name: self._toggle_column(n),
            )

        canvas_frame = ttk.Frame(self, padding=(24, 0, 24, 0))
        canvas_frame.pack(side="top", fill="both", expand=True)
        surface_color = self.style.colors.bg
        canvas = tk.Canvas(canvas_frame, borderwidth=0, highlightthickness=0, background=surface_color)
        scroll_frame = ttk.Frame(canvas)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        self.row_widgets = []

        for txn in sorted(self.transactions, key=lambda t: t.txn_date):
            row = {"txn": txn, "checks": {}, "amounts": {}, "entries": {}, "pinned": set()}

            line = ttk.Frame(scroll_frame)
            line.pack(fill="x")

            date_cell = self._fixed_cell(line, _COL_DATE_W)
            ttk.Label(date_cell, text=str(txn.txn_date)).place(relx=0, rely=0.5, anchor="w")

            bank = txn.bank or "?"
            bank_cell = self._fixed_cell(line, _COL_BANK_W)
            tk.Label(
                bank_cell, text=bank, font=(APP_FONT, 8, "bold"), padx=5,
                fg="white", bg=_BANK_COLORS.get(bank, "#898781"),
            ).place(relx=0, rely=0.5, anchor="w")

            merchant_cell = self._fixed_cell(line, _COL_MERCHANT_W)
            shown = _truncate(txn.description, _MERCHANT_CHARS)
            label = ttk.Label(merchant_cell, text=shown)
            label.place(relx=0, rely=0.5, anchor="w")
            if shown != txn.description:
                _Tooltip(label, txn.description)

            total_cell = self._fixed_cell(line, _COL_TOTAL_W)
            total_label = ttk.Label(total_cell, text=f"₱{txn.amount:,.2f}")
            total_label.place(relx=1.0, x=-_CELL_PAD, rely=0.5, anchor="e")
            row["total_label"] = total_label
            row["total_tip"] = _Tooltip(total_label, "")

            for name in self.people:
                cell = self._fixed_cell(line, _COL_PERSON_W)
                check_var = tk.BooleanVar(value=False)
                amount_var = tk.StringVar(value="")
                row["checks"][name] = check_var
                row["amounts"][name] = amount_var
                amount_var.trace_add(
                    "write", lambda *_, rw=row, n=name: self._on_amount_typed(rw, n)
                )
                ttk.Checkbutton(
                    cell, variable=check_var, bootstyle="round-toggle",
                    command=lambda rw=row: self._recompute_row(rw),
                ).place(x=_TOGGLE_X, rely=0.5, anchor="w")
                # The amount box only appears once someone is ticked, so an
                # untouched table isn't a wall of empty inputs.
                entry = ttk.Entry(cell, textvariable=amount_var, width=8, justify="right")
                entry.bind("<FocusOut>", lambda _e, rw=row, n=name: self._on_amount_committed(rw, n))
                entry.bind("<Return>", lambda _e, rw=row, n=name: self._on_amount_committed(rw, n))
                row["entries"][name] = entry

            ttk.Separator(scroll_frame).pack(fill="x")
            self.row_widgets.append(row)

        totals_bar = ttk.Frame(self, padding=(24, 8, 24, 6))
        totals_bar.pack(fill="x")
        ttk.Separator(totals_bar).pack(fill="x", pady=(0, 8))
        totals_row = ttk.Frame(totals_bar)
        totals_row.pack(fill="x")
        # Same fixed widths as the table, so each figure sits under its column.
        label_w = _COL_DATE_W + _COL_BANK_W + _COL_MERCHANT_W + _COL_TOTAL_W
        label_cell = ttk.Frame(totals_row, width=label_w, height=_ROW_H)
        label_cell.pack_propagate(False)
        label_cell.pack(side="left")
        ttk.Label(label_cell, text="Total per person", font=(APP_FONT, 10, "bold")).place(
            relx=0, rely=0.25, anchor="w"
        )
        self.grand_total_label = ttk.Label(label_cell, text="", bootstyle=SECONDARY)
        self.grand_total_label.place(relx=0, rely=0.75, anchor="w")

        self.person_total_labels = {}
        for name in self.people:
            cell = ttk.Frame(totals_row, width=_COL_PERSON_W, height=_ROW_H)
            cell.pack_propagate(False)
            cell.pack(side="left")
            lbl = ttk.Label(cell, text="₱0.00", font=(APP_FONT, 10, "bold"))
            lbl.place(relx=1.0, x=-_CELL_PAD, rely=0.5, anchor="e")
            self.person_total_labels[name] = lbl

        footer = ttk.Frame(self, padding=(24, 6, 24, 20))
        footer.pack(fill="x", side="bottom")
        ttk.Button(footer, text="Export to Excel...", command=self._export_excel, bootstyle=SUCCESS).pack(
            side="right"
        )
        ttk.Button(
            footer, text="Export to PDF...", command=self._export_pdf, bootstyle="success-outline"
        ).pack(side="right", padx=(0, 10))

        self._recompute_totals()

    # ------------------------------------------------------- table plumbing

    def _fit_window_to_table(self):
        """Widen the window so every person's column is visible.

        The header and rows share fixed pixel widths, so a window narrower
        than their sum would clip the last columns - and a horizontal scroll
        would slide the rows out from under the header.
        """
        table_w = (
            _COL_DATE_W + _COL_BANK_W + _COL_MERCHANT_W + _COL_TOTAL_W
            + _COL_PERSON_W * len(self.people)
        )
        wanted = table_w + 90  # side padding plus the scrollbar
        width = min(wanted, self.winfo_screenwidth() - 80)
        height = max(self.winfo_height(), 700)
        if width > self.winfo_width():
            self.geometry(f"{width}x{height}")

    def _fixed_cell(self, parent, width: int) -> ttk.Frame:
        """A cell that holds its exact width regardless of its contents."""
        cell = ttk.Frame(parent, width=width, height=_ROW_H)
        cell.pack_propagate(False)
        cell.pack(side="left")
        return cell

    def _header_cell(self, parent, text: str, width: int, anchor: str,
                     x: int = 0, on_click=None) -> None:
        cell = ttk.Frame(parent, width=width, height=20)
        cell.pack_propagate(False)
        cell.pack(side="left")
        label = ttk.Label(cell, text=text, font=(APP_FONT, 9, "bold"), bootstyle=SECONDARY)
        if anchor == "e":
            label.place(relx=1.0, x=-_CELL_PAD, rely=0.5, anchor="e")
        else:
            label.place(x=x, rely=0.5, anchor="w")
        if on_click is not None:
            label.configure(cursor="hand2")
            label.bind("<Button-1>", lambda _e: on_click())
            _Tooltip(label, f"Click to tick or untick {text.title()} on every row")

    # ------------------------------------------------------- bulk selection

    def _select_all_everywhere(self):
        """A reset to a plain even split, so pinned amounts are dropped."""
        for row in self.row_widgets:
            row["pinned"].clear()
            for var in row["checks"].values():
                var.set(True)
            self._recompute_row(row)

    def _clear_all(self):
        for row in self.row_widgets:
            row["pinned"].clear()
            for var in row["checks"].values():
                var.set(False)
            self._recompute_row(row)

    def _toggle_column(self, name: str):
        """Tick this person on every row, or untick them if they're all on."""
        turn_on = not all(row["checks"][name].get() for row in self.row_widgets)
        for row in self.row_widgets:
            row["checks"][name].set(turn_on)
            self._recompute_row(row)

    def _recompute_row(self, row):
        """Lay out the row's shares: pinned amounts stay, the rest divide
        what's left. Called whenever a toggle or a typed amount changes."""
        selected = [name for name, var in row["checks"].items() if var.get()]
        # Someone unticked can't hold a pinned amount any more.
        row["pinned"].intersection_update(selected)
        fixed = {}
        for name in row["pinned"]:
            try:
                fixed[name] = float(row["amounts"][name].get().strip())
            except ValueError:
                fixed[name] = 0.0  # mid-typing or nonsense; flagged below

        split = allocate_split(row["txn"].amount, selected, fixed)

        self._writing_amounts = True
        try:
            for name in self.people:
                entry = row["entries"].get(name)
                if name in split:
                    # Never rewrite the box being typed into - reformatting
                    # mid-keystroke would fight the user.
                    if name not in row["pinned"]:
                        row["amounts"][name].set(f"{split[name]:.2f}")
                    if entry is not None:
                        entry.place(relx=1.0, x=-_CELL_PAD, rely=0.5, anchor="e")
                else:
                    row["amounts"][name].set("")
                    if entry is not None:
                        entry.place_forget()
                if entry is not None:
                    entry.configure(
                        style=_PINNED_STYLE if name in row["pinned"] else "TEntry"
                    )
        finally:
            self._writing_amounts = False
        ttk.Style().configure(
            _PINNED_STYLE, fieldbackground=_PINNED_FILL,
            foreground=_PINNED_INK, bordercolor=_PINNED_INK,
        )

        self._mark_row_balance(row, split)
        self._recompute_totals()

    def _mark_row_balance(self, row, split):
        """Colour the row's total red when the shares don't add up to it."""
        short = unallocated(row["txn"].amount, split) if split else 0.0
        off = abs(short) >= 0.01
        row["total_label"].configure(bootstyle=DANGER if off else "default")
        # One tooltip per row, retargeted - rebinding each recompute would
        # stack a new pair of handlers on every keystroke.
        row["total_tip"].set_text(
            f"₱{short:,.2f} of this row isn't assigned to anyone" if off else ""
        )

    def _on_amount_typed(self, row, name):
        """A typed amount pins that person; clearing the box unpins them."""
        if self._writing_amounts:
            return
        if row["amounts"][name].get().strip():
            row["pinned"].add(name)
            if not row["checks"][name].get():
                row["checks"][name].set(True)
        else:
            row["pinned"].discard(name)
        self._recompute_row(row)

    def _on_amount_committed(self, row, name):
        """Tidy a pinned amount to two decimals once the user moves on."""
        raw = row["amounts"][name].get().strip()
        if not raw:
            return
        try:
            value = float(raw)
        except ValueError:
            return
        self._writing_amounts = True
        try:
            row["amounts"][name].set(f"{value:.2f}")
        finally:
            self._writing_amounts = False
        ttk.Style().configure(
            _PINNED_STYLE, fieldbackground=_PINNED_FILL,
            foreground=_PINNED_INK, bordercolor=_PINNED_INK,
        )
        self._recompute_row(row)

    def _recompute_totals(self):
        if not hasattr(self, "person_total_labels"):
            return
        totals = {name: 0.0 for name in self.people}
        for row in self.row_widgets:
            for name in self.people:
                raw = row["amounts"][name].get().strip()
                if raw:
                    try:
                        totals[name] += float(raw)
                    except ValueError:
                        pass
        for name, lbl in self.person_total_labels.items():
            lbl.configure(text=f"₱{totals[name]:,.2f}")
        self.grand_total_label.configure(text=f"Grand total: ₱{sum(totals.values()):,.2f}")

    def _collect_splits(self) -> bool:
        """Read the entered amounts back onto the transactions. False = bad input."""
        for row in self.row_widgets:
            split = {}
            for name in self.people:
                raw = row["amounts"][name].get().strip()
                if raw:
                    try:
                        split[name] = float(raw)
                    except ValueError:
                        messagebox.showerror(
                            "Invalid amount",
                            f"'{raw}' isn't a valid number for {name} on {row['txn'].description}.",
                        )
                        return False
            row["txn"].split = split
        return True

    def _export_excel(self):
        self._export_as("xlsx")

    def _export_pdf(self):
        self._export_as("pdf")

    def _export_as(self, fmt: str):
        if not self._collect_splits():
            return
        dates = [row["txn"].txn_date for row in self.row_widgets]
        stem = f"{min(dates):%Y-%m-%d}_to_{max(dates):%Y-%m-%d}_expenses" if dates else "expenses"
        if fmt == "xlsx":
            filetypes, default_name = [("Excel files", "*.xlsx")], f"{stem}.xlsx"
        else:
            filetypes, default_name = [("PDF files", "*.pdf")], f"{stem}.pdf"
        out_path = filedialog.asksaveasfilename(
            title="Save expenses as...",
            defaultextension=f".{fmt}",
            filetypes=filetypes,
            initialfile=default_name,
        )
        if not out_path:
            return
        txns = [row["txn"] for row in self.row_widgets]
        if fmt == "xlsx":
            write_xlsx(txns, self.people, Path(out_path))
        else:
            write_pdf(txns, self.people, Path(out_path))
        if messagebox.askyesno("Done", f"Saved to {out_path}\n\nOpen it now?"):
            _open_file(out_path)


def _open_file(path: str):
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - user-chosen local file, Windows only
    elif sys.platform == "darwin":
        os.system(f'open "{path}"')
    else:
        os.system(f'xdg-open "{path}"')


def main():
    app = ExpenseSplitterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
