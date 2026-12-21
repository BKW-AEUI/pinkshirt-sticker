@echo off
cd /d "%~dp0"
echo === Building pinkshirt.exe. This takes a few minutes. ===
".venv\Scripts\python.exe" -m pip install pyinstaller pywin32
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name pinkshirt --add-data "assets;assets" main.py
if errorlevel 1 goto fail
if exist quiz.csv copy /y quiz.csv "dist\pinkshirt\quiz.csv" >nul
echo.
echo === Done. Copy the folder dist\pinkshirt to your USB drive. ===
echo === Start: dist\pinkshirt\pinkshirt.exe ===
pause
exit /b 0
:fail
echo.
echo === Build FAILED. Send the messages above to Claude. ===
pause
