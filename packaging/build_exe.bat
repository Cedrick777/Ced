@echo off
REM Build the standalone Expense Splitter app.
REM Run this from the repo root:  packaging\build_exe.bat
setlocal

if not exist vendor (
    echo.
    echo ERROR: no "vendor" folder found next to this repo's files.
    echo Create one first with the external tools inside it - see README.md
    echo ^("Shipping as a standalone .exe"^) for exactly what to copy where.
    exit /b 1
)

python -m pip install --upgrade pyinstaller || exit /b 1
python -m pip install -r requirements.txt || exit /b 1

python -m PyInstaller packaging\ExpenseSplitter.spec --noconfirm || exit /b 1

echo Copying the vendored tools next to the exe...
xcopy /E /I /Y vendor "dist\ExpenseSplitter\vendor" >nul || exit /b 1

echo.
echo Done. The finished app is the whole folder:  dist\ExpenseSplitter
echo Zip that folder and share it - users just extract and run ExpenseSplitter.exe
endlocal
