@echo off
rem Lance l'overlay MHW Tracker (version script Python)
cd /d "%~dp0"
python -c "import PyQt6" 2>nul || (
    echo Installation de PyQt6...
    python -m pip install PyQt6
)
start "" pythonw mhw_tracker.py %*
