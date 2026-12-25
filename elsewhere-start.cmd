@echo off
setlocal
set "PY=%~dp0apps\nexus\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo.
  echo   ELSEWHERE is not installed yet. Run elsewhere-install.cmd first.
  echo.
  pause
  exit /b 1
)
"%PY%" "%~dp0apps\launcher\elsewhere.py" start %*
if errorlevel 1 pause
