@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%~dp0..\venv\Scripts\python.exe"
if not exist "%PY%" (
    echo [ERROR] venv not found. Create it first:
    echo     python -m venv venv
    echo     .\venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)
"%PY%" -m pytest --cov=packages --cov-report=term-missing %*
endlocal
