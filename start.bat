@echo off
cd /d "%~dp0backend"
if not exist .venv (
  echo Run setup.bat first.
  pause
  exit /b 1
)
echo The app opens at http://localhost:8000. Close this window to stop it.
start "" /b cmd /c "timeout /t 6 /nobreak >nul & start http://localhost:8000"
.venv\Scripts\python -m uvicorn main:app --host 127.0.0.1 --port 8000
pause
