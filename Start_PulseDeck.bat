@echo off
cd /d "%~dp0"
if exist "dist\PulseDeck\PulseDeck.exe" (
    start "" "dist\PulseDeck\PulseDeck.exe"
    exit /b 0
)
where python >nul 2>nul
if %errorlevel%==0 (
    python launch_pulsedeck.py
    exit /b %errorlevel%
)
if exist "%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" (
    "%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" launch_pulsedeck.py
    exit /b %errorlevel%
)
py -3 launch_pulsedeck.py
