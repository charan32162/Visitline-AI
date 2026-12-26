@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if exist ".venv\Scripts\python.exe" goto deps
py -3.12 -m venv .venv 2>nul
if errorlevel 1 py -3.13 -m venv .venv
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if not exist ".venv\Scripts\python.exe" goto failed
:deps
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt || goto failed
"%PY%" traces.py || goto failed
docker compose up -d --wait || goto offline
set DB_TESTS=1
"%PY%" -m pytest -q || goto failed
echo Setup finished. Open record.cmd for the English demo.
pause
exit /b 0
:offline
echo Start Docker Desktop, then run setup.cmd again. You can use practice.cmd now.
pause
exit /b 1
:failed
echo Setup failed. Check Python 3.12 or 3.13, your network and the message above.
pause
exit /b 1
