@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_CMD=python"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" --version >nul 2>&1
  if not errorlevel 1 set "PYTHON_CMD=.venv\Scripts\python.exe"
)
%PYTHON_CMD% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Nao foi possivel instalar as dependencias do backend.
  pause
  exit /b 1
)
%PYTHON_CMD% app.py
