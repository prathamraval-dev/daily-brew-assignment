@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"
set "SYS_PY="

if not exist "%VENV_PY%" (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
    if !errorlevel! equ 0 (
        set "SYS_PY=py -3"
    ) else (
        python -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>nul
        if !errorlevel! equ 0 (
            set "SYS_PY=python"
        )
    )

    if "!SYS_PY!"=="" (
        echo [ERROR] Python 3 was not found on PATH.
        echo Please install Python 3.10+ and re-run run.bat.
        pause
        exit /b 1
    )

    echo Creating virtual environment in .venv ...
    !SYS_PY! -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

if not exist "%VENV_PY%" (
    echo [ERROR] Virtual environment Python executable not found at "%VENV_PY%".
    pause
    exit /b 1
)

"%VENV_PY%" -c "import flask, pytest; from google import genai" >nul 2>nul
if errorlevel 1 (
    echo Installing project dependencies from requirements.txt ...
    "%VENV_PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies from requirements.txt.
        pause
        exit /b 1
    )
)

:menu
echo.
echo ============================================
echo   Daily Brew Assignment - Windows Launcher
echo ============================================
echo   1. Part C dashboard (http://127.0.0.1:5000)
echo   2. Part B CLI (Brew Buddy)
echo   3. Automated tests (pytest -v)
echo   4. Exit
echo ============================================
set "CHOICE="
set /p "CHOICE=Select an option [1-4]: " || exit /b 0

if "!CHOICE!"=="1" (
    echo.
    echo Starting Part C Order Tracking Support Dashboard at http://127.0.0.1:5000
    echo Press Ctrl+C in this window to stop the server.
    "%VENV_PY%" -m part_c.app
    goto menu
)
if "!CHOICE!"=="2" (
    echo.
    "%VENV_PY%" -m part_b.cli
    goto menu
)
if "!CHOICE!"=="3" (
    echo.
    "%VENV_PY%" -m pytest -v <nul
    goto menu
)
if "!CHOICE!"=="4" (
    exit /b 0
)

echo Invalid selection "!CHOICE!". Please enter 1, 2, 3, or 4.
goto menu
