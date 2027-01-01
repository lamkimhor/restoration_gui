@echo off
rem Double-click this file to start the app. Close the black window to stop it.
title Service restoration server
set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Creating the Python environment...
  py -3 -m venv "%~dp0..\.venv"
)
"%PY%" -c "import fastapi, uvicorn, numpy, scipy" 2>nul
if errorlevel 1 (
  echo Installing the Python packages. This happens only the first time...
  "%PY%" -m pip install fastapi uvicorn numpy scipy
  if errorlevel 1 (
    echo The installation failed. Check the internet connection and try again.
    pause
    exit /b 1
  )
)
cd /d "%~dp0server"
start "" /min cmd /c "ping -n 4 127.0.0.1 >nul & start http://localhost:8000"
"%PY%" -m uvicorn main:app --port 8000
pause
