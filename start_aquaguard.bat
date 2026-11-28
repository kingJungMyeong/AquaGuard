@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
    echo Python virtual environment not found. See README.md.
    if /i not "%~1"=="--no-browser" pause
    exit /b 1
)
"backend\.venv\Scripts\python.exe" -X utf8 "backend\launch.py" %*
if errorlevel 1 (
    if /i not "%~1"=="--no-browser" pause
    exit /b 1
)

