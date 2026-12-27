@echo off
setlocal
set PY=..\venv\Scripts\python.exe
if not exist "%PY%" set PY=python
"%PY%" -m pytest --cov=packages --cov-report=term-missing
endlocal
