@echo off
setlocal
cd /d "%~dp0"
title Backtesting Studio

rem ---- find Python (3.11 or newer) ----
set "PY=python"
where python >nul 2>nul || set "PY=py"
where %PY% >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.11 or newer from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during setup. Then double-click this file again.
  pause
  exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo This app needs Python 3.11 or newer. Your version is:
  %PY% --version
  pause
  exit /b 1
)

rem ---- first run only: private Python environment and packages ----
if not exist ".venv\Scripts\python.exe" (
  echo First run: creating a Python environment. This takes a few minutes, once.
  %PY% -m venv .venv
  if errorlevel 1 ( echo Could not create the environment. & pause & exit /b 1 )
)
rem ---- install, build if the code changed, back up the database, then run (see launch.py) ----
".venv\Scripts\python.exe" launch.py
if not %errorlevel%==3 goto done

rem ---- launch.py found a damaged environment: rebuild it once. It holds only packages, not your data ----
echo Rebuilding the Python environment. This takes a few minutes.
%PY% -m venv --clear .venv
if errorlevel 1 ( echo Could not rebuild it. Delete the .venv folder and run this again. & pause & exit /b 1 )
".venv\Scripts\python.exe" launch.py

:done
if errorlevel 1 pause
