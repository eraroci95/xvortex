@echo off
rem Starts XVORTEX on your PC: applies database changes, then opens the backend and frontend in two windows.
rem Run it by double-clicking, or from the project folder: start-local.bat
setlocal
cd /d "%~dp0"

if not exist backend\.venv\Scripts\activate.bat (
  echo The backend is not set up yet. In the backend folder run:
  echo   python -m venv .venv
  echo   .venv\Scripts\activate
  echo   pip install -r requirements-dev.txt
  pause
  exit /b 1
)
if not exist backend\.env (
  echo backend\.env is missing. Copy .env.example to backend\.env and fill in DATABASE_URL, SECRET_KEY, ADMIN_EMAIL and ADMIN_PASSWORD.
  pause
  exit /b 1
)

echo Applying database changes...
pushd backend
call .venv\Scripts\activate.bat
alembic upgrade head
if errorlevel 1 (
  echo.
  echo The database step failed. Read the message above, fix it, then run this again.
  popd
  pause
  exit /b 1
)
popd

if not exist frontend\node_modules (
  echo Installing frontend packages, this takes a minute...
  pushd frontend
  call npm install
  popd
)

start "XVORTEX backend" /D "%~dp0backend" cmd /k "call .venv\Scripts\activate.bat && uvicorn app.main:app --reload"
start "XVORTEX frontend" /D "%~dp0frontend" cmd /k "npm run dev"

echo.
echo Starting. Open http://localhost:5173 in a few seconds. Close the two new windows to stop.
timeout /t 8 >nul
start http://localhost:5173
