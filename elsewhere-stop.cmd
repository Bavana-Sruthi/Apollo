@echo off
setlocal
set "PY=%~dp0apps\nexus\.venv\Scripts\python.exe"
if exist "%PY%" "%PY%" "%~dp0apps\launcher\elsewhere.py" stop %*
if errorlevel 1 pause
"%SystemRoot%\System32\timeout.exe" /t 3 >nul 2>&1
