@echo off
rem DocuLens AI - one-click start for Windows (needs Python 3.10+ and Node.js 18+ installed).
rem Builds the frontend and serves everything from http://127.0.0.1:8000
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python was not found. Install Python 3.10 or newer from https://www.python.org and tick "Add python.exe to PATH".
  goto :fail
)
where npm >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js was not found. Install Node.js 18 or newer from https://nodejs.org
  goto :fail
)

if not exist backend\.venv\Scripts\activate.bat (
  echo Creating Python virtual environment...
  python -m venv backend\.venv
  if errorlevel 1 goto :fail
)
call backend\.venv\Scripts\activate.bat
echo Installing backend dependencies...
python -m pip install -q -r backend\requirements.txt
if errorlevel 1 goto :fail

if not exist backend\.env (
  copy backend\.env.example backend\.env >nul
  echo.
  echo Created backend\.env - set AI_API_KEY in the file that opens, save it, then close Notepad to continue.
  start /wait notepad backend\.env
)

cd frontend
if not exist node_modules (
  echo Installing frontend dependencies...
  call npm install
  if errorlevel 1 goto :fail
)
echo Building frontend...
call npm run build
if errorlevel 1 goto :fail
cd ..\backend

echo.
echo DocuLens AI is starting at http://127.0.0.1:8000  (press Ctrl+C to stop)
start "" http://127.0.0.1:8000
uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
exit /b

:fail
echo.
echo Setup stopped because of the error above.
pause
exit /b 1
