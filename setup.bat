@echo off
rem First-time setup for Windows
setlocal
cd /d "%~dp0"
set "PY="
for %%V in (3.12 3.13 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(not (3,11) <= sys.version_info[:2] <= (3,13))" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo Python 3.11, 3.12 or 3.13 was not found. Install Python 3.12 from https://www.python.org/downloads/
  goto failed
)
where ollama >nul 2>&1
if errorlevel 1 (
  echo Ollama was not found. Install it from https://ollama.com/download and run this file again.
  goto failed
)
if not exist .env copy .env.example .env >nul

echo 1/3  Python packages
if not exist backend\.venv %PY% -m venv backend\.venv
if errorlevel 1 goto failed
backend\.venv\Scripts\python -m pip install --upgrade pip -q
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
if errorlevel 1 goto failed

echo 2/3  Language model
set "MODEL=qwen3:4b-instruct"
for /f "tokens=1,* delims==" %%A in ('findstr /b "LLM_MODEL=" .env') do set "MODEL=%%B"
ollama pull %MODEL%
if errorlevel 1 goto failed

echo 3/3  Search and Docling models
cd backend
.venv\Scripts\python download_models.py
if errorlevel 1 goto failed
echo.
echo Setup is complete. Double-click start.bat to open the app.
pause
exit /b 0

:failed
echo.
echo Setup stopped. Read the message above, fix it, and run setup.bat again. It continues where it stopped.
pause
exit /b 1
