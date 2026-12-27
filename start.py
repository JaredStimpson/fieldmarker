"""Windows double-click bootstrap. Keep the app separate from the terminal."""
import sys
sys.dont_write_bytecode=True
import subprocess, os, time
from pathlib import Path
base=Path(__file__).resolve().parent
python=Path(sys.executable)
if os.name=='nt' and python.with_name('pythonw.exe').is_file():
    python=python.with_name('pythonw.exe')
p=subprocess.Popen([str(python),'-B',str(base/'app.py'),*sys.argv[1:]],cwd=base,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
time.sleep(.65)
if p.poll() is not None:
    print('Application did not start. For diagnostics run python -B app.py',*sys.argv[1:])
    sys.exit(1)
