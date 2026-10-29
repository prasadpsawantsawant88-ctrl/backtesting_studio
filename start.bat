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
if not exist ".venv\.installed" (
  echo Installing Python packages...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 ( echo Package install failed. Check your internet connection and run this again. & pause & exit /b 1 )
  echo done> ".venv\.installed"
)

rem ---- build the web app if it has not been built yet ----
if not exist "frontend\out\index.html" (
  where npm >nul 2>nul
  if errorlevel 1 (
    echo The web app is not built and Node.js was not found.
    echo Install Node.js LTS from https://nodejs.org/ and run this again.
    pause
    exit /b 1
  )
  echo Building the web app. This takes a few minutes, once.
  pushd frontend
  call npm install
  call npm run build
  popd
  if not exist "frontend\out\index.html" ( echo The web app build failed. & pause & exit /b 1 )
)

rem ---- open the browser a few seconds from now, then run the server in this window ----
start "" cmd /c "timeout /t 4 >nul & start "" http://127.0.0.1:8000"
echo.
echo Backtesting Studio is running at http://127.0.0.1:8000
echo Keep this window open while you use it. Close it to stop the app.
echo.
".venv\Scripts\python.exe" -m uvicorn backend.main:app --port 8000
echo.
echo The app stopped. If you saw "address already in use", it is already running: open http://127.0.0.1:8000
pause
