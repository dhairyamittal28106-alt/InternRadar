@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (echo Install Python 3.11 or newer first. & pause & exit /b 1)
where npm >nul 2>&1
if errorlevel 1 (echo Install Node.js 20.19 or newer first. & pause & exit /b 1)
if not exist .venv\Scripts\python.exe python -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if errorlevel 1 goto fail
if not exist .env copy .env.example .env >nul
call npm --prefix frontend ci
if errorlevel 1 goto fail
call npm --prefix frontend run build
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m backend.init_db
if errorlevel 1 goto fail
echo.
echo InternRadar is ready. Run start.bat to open your dashboard.
pause
exit /b 0
:fail
echo Setup failed. Review the error above and run setup.bat again.
pause
exit /b 1

