@echo off
setlocal
set "PY=%~dp0apps\nexus\.venv\Scripts\python.exe"
if exist "%PY%" "%PY%" "%~dp0apps\launcher\elsewhere.py" stop %*
if errorlevel 1 pause
timeout /t 3 >nul
