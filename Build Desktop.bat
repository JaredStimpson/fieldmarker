@echo off
setlocal
cd /d "%~dp0"
set "runner=py -3"
py -3 -c "import tkinter" >nul 2>&1
if errorlevel 1 set "runner=python"
%runner% -c "import sys,tkinter;sys.exit(sys.version_info[:2] < (3,10))"
if errorlevel 1 goto fail
if not exist ".build-env\Scripts\python.exe" %runner% -m venv .build-env
if errorlevel 1 goto fail
set "builder=.build-env\Scripts\python.exe"
"%builder%" -m pip install -r requirements.txt "pyinstaller>=6.11,<7"
if errorlevel 1 goto fail
set "buildid=%RANDOM%-%RANDOM%-%RANDOM%"
if not defined buildid goto fail
set "dest=dist\Fieldmark-%buildid%"
mkdir "%dest%" || goto fail
"%builder%" -m PyInstaller --onefile --windowed --name "Fieldmark Track" --distpath "%dest%" --workpath "build\%buildid%" --specpath . --add-data "ui\*.js;ui" --add-data "ui\*.css;ui" --add-data "ui\*.html;ui" --add-data "world.gz;." --collect-all ijson --collect-all tzdata app.py
if errorlevel 1 goto fail
copy /b "%dest%\Fieldmark Track.exe" "%dest%\PMTiles Downloader.exe" >nul || goto fail
copy README.md "%dest%\" >nul || goto fail
echo Windows build ready in "%dest%"
pause
exit /b 0
:fail
echo Build failed. Check the messages above and your Python installation with Tcl/Tk and pip.
pause
exit /b 1
