@echo off
rem Runs Mix Prep with Python (python.org install, "Add to PATH" checked).
cd /d "%~dp0"
python -c "import numpy, scipy" 2>nul || (
  echo Installing numpy and scipy the first time...
  python -m pip install --user -r requirements.txt
)
start "" pythonw MixPrep.py
