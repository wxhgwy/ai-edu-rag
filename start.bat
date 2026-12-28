@echo off
setlocal
cd /d "%~dp0"

rem Prefer a venv inside the repository, then fall back to the legacy parent-folder venv.
set "PY="
if exist "%~dp0venv\Scripts\python.exe" set "PY=%~dp0venv\Scripts\python.exe"
if not defined PY if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if not defined PY if exist "%~dp0..\venv\Scripts\python.exe" set "PY=%~dp0..\venv\Scripts\python.exe"
if not defined PY (
    echo [ERROR] venv not found. Create it in the repository root first:
    echo     python -m venv venv
    echo     .\venv\Scripts\python.exe -m pip install -r requirements.txt
    echo     copy .env.example .env
    pause
    exit /b 1
)
echo Using Python: %PY%

rem Check whether PostgreSQL is listening on 5432 (Docker container or Windows service).
%SystemRoot%\System32\netstat.exe -ano | %SystemRoot%\System32\findstr.exe /R /C:":5432 .*LISTENING" >nul
if errorlevel 1 (
    echo [ERROR] PostgreSQL is not listening on port 5432.
    echo   Option A ^(Docker^): docker compose up -d db
    echo   Option B ^(Windows service^): Start-Service postgresql-x64-16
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
