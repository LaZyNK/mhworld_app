@echo off
rem Fabrique MHW-Tracker.exe (un seul fichier, sans Python a installer ensuite)
cd /d "%~dp0"
python -m pip install --upgrade PyQt6 pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name MHW-Tracker ^
    --add-data "monsters.json;." mhw_tracker.py
echo.
echo Termine : l'executable est dans le dossier "dist\MHW-Tracker.exe"
pause
