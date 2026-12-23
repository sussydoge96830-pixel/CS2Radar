@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  set "PYTHON=python"
) else (
  set "PYTHON=py -3"
)
%PYTHON% -c "import tkinter,sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo Please install Python 3.10+ with Tcl/Tk from python.org
  pause
  exit /b 1
)
%PYTHON% launcher.py --install
if errorlevel 1 pause
