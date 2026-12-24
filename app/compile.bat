@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo [compile] Python launcher ^(py^) was not found.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [compile] Creating virtual environment...
    py -3 -m venv ".venv"
    if errorlevel 1 (
        echo [compile] Failed to create virtual environment.
        exit /b 1
    )
)

set "PYTHON=%~dp0.venv\Scripts\python.exe"
"%PYTHON%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo [compile] Python 3.10 or newer is required.
    exit /b 1
)

echo [compile] Installing app and packaging dependencies...
"%PYTHON%" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo [compile] Dependency installation failed.
    exit /b 1
)

echo [compile] Building executable...
"%PYTHON%" -m PyInstaller --noconfirm --clean --onefile --windowed --name GCD_LCM --icon "assets\app.ico" --add-data "assets;assets" --paths "src" "src\main.py"
if errorlevel 1 (
    echo [compile] Build failed.
    exit /b 1
)

echo [compile] Build succeeded: dist\GCD_LCM.exe
exit /b 0
