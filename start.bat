@echo off
setlocal
cd /d "%~dp0"

set "PY=%~dp0..\venv\Scripts\python.exe"
if not exist "%PY%" (
    echo [ERROR] venv not found: %PY%
    echo Please create venv in the parent folder and install requirements.txt, or start manually per README.
    pause
    exit /b 1
)

"%SystemRoot%\System32\sc.exe" query postgresql-x64-16 | "%SystemRoot%\System32\findstr.exe" /i "RUNNING" >nul
if errorlevel 1 (
    echo [ERROR] PostgreSQL service postgresql-x64-16 is not running.
    echo Run in an admin PowerShell: Start-Service postgresql-x64-16
    pause
    exit /b 1
)

echo Starting backend on 8000 and UI on 7860. Keep the two new windows open...
start "AI_EDU Backend 8000" cmd /k ""%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
"%SystemRoot%\System32\ping.exe" -n 4 127.0.0.1 >nul
start "AI_EDU UI 7860" cmd /k ""%PY%" -m app.gradio_app"
"%SystemRoot%\System32\ping.exe" -n 11 127.0.0.1 >nul
if /i not "%~1"=="--no-browser" start "" "http://127.0.0.1:7860"

echo.
echo Backend docs: http://127.0.0.1:8000/docs
echo Health check: http://127.0.0.1:8000/health
echo Student UI:   http://127.0.0.1:7860
echo If the browser did not open, visit the UI address manually.
"%SystemRoot%\System32\ping.exe" -n 4 127.0.0.1 >nul
endlocal