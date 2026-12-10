@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3.14 -m venv .venv
    )
    if errorlevel 1 goto fail
)
if not exist ".venv\installed" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto fail
    type nul > ".venv\installed"
)
echo API: http://127.0.0.1:8001/docs
echo Gmail: http://127.0.0.1:8001/gmail.user.js
".venv\Scripts\python.exe" -B api.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Check that Python 3.13 is installed and port 8001 is available.
pause
exit /b 1
