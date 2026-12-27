@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
py -3 -B -c "import sys,tkinter;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if not errorlevel 1 (
  py -3 -B start.py --maps
  if errorlevel 1 pause
  exit /b
)
python -B -c "import sys,tkinter;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if not errorlevel 1 (
  python -B start.py --maps
  if errorlevel 1 pause
  exit /b
)
echo Please install Python 3.10 or newer from python.org with Tcl/Tk and the Windows launcher enabled.
pause
