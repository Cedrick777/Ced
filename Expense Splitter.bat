@echo off
REM Double-click launcher for Expense Splitter.
REM Works from wherever this folder lives - it switches to its own directory
REM first, so the launcher can be shortcut'd to the desktop or Start menu.
cd /d "%~dp0"

REM pythonw runs the app without leaving a console window behind. Startup
REM errors still surface: run_app.py catches them and shows a dialog.
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "Expense Splitter" pythonw "run_app.py"
) else (
    where python >nul 2>&1
    if %errorlevel%==0 (
        start "Expense Splitter" python "run_app.py"
    ) else (
        echo Python was not found on this computer.
        echo Install it from https://www.python.org/downloads/ and tick
        echo "Add python.exe to PATH" during setup, then run this again.
        pause
    )
)
