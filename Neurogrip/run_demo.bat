@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  python -m venv .venv
)

echo Installing project packages...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error

if not exist ".env" copy ".env.example" ".env" >nul

echo Creating/updating database tables...
".venv\Scripts\python.exe" manage.py migrate
if errorlevel 1 goto :error

echo Loading demo accounts if this is a new database...
".venv\Scripts\python.exe" manage.py seed_demo
if errorlevel 1 goto :error

echo Starting RehabFlex at http://127.0.0.1:8000/
".venv\Scripts\python.exe" manage.py runserver
exit /b 0

:error
echo.
echo Setup stopped. Copy the error shown above into the support chat.
pause
exit /b 1
