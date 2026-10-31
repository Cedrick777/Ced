# PyInstaller spec for the Expense Splitter desktop app.
# Build from the repo root with:  pyinstaller packaging/ExpenseSplitter.spec --noconfirm
#
# Produces dist/ExpenseSplitter/ (one-folder build - more reliable than
# one-file for Tk apps, and the vendor/ tools folder ships alongside).

a = Analysis(
    ["../run_app.py"],
    pathex=["."],
    binaries=[],
    # The window icon is read from assets/ at runtime, next to the exe.
    datas=[("../assets/expense_splitter.ico", "assets")],
    hiddenimports=["PIL._tkinter_finder"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ExpenseSplitter",
    debug=False,
    strip=False,
    upx=False,
    console=False,  # no terminal window behind the app
    icon="../assets/expense_splitter.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ExpenseSplitter",
)
