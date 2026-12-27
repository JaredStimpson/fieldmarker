@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
set "runner=py -3"
py -3 -c "import tkinter" >nul 2>&1
if errorlevel 1 set "runner=python"
%runner% -c "import sys,tkinter;sys.exit(sys.version_info[:2] < (3,10))"
if errorlevel 1 goto fail
if not exist ".venv\Scripts\python.exe" %runner% -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -c "import fitdecode,ijson,tzdata,PIL,defusedxml" >nul 2>&1
if errorlevel 1 .venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe -B start.py --photos
if errorlevel 1 goto fail
exit /b
:fail
echo Check your Python 3.10+ installation with Tk and your internet connection for first setup.
pause
