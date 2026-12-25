@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo [ChipForge] First run: creating the Python environment, please wait...
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0bootstrap.ps1"
    if errorlevel 1 (
        echo.
        echo [ChipForge] Setup failed. See the error messages above.
        pause
        exit /b 1
    )
)
if /i "%~1"=="--console" (
    ".venv\Scripts\python.exe" -m app %2 %3 %4
    exit /b %errorlevel%
)
start "" ".venv\Scripts\pythonw.exe" -m app %*
