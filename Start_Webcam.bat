@echo off
cd /d "%~dp0"
if exist "dist\PulseDeckWebcam\PulseDeckWebcam.exe" (
    start "" "dist\PulseDeckWebcam\PulseDeckWebcam.exe"
    exit /b 0
)
where python >nul 2>nul
if %errorlevel%==0 (
    python launch_webcam.py
    exit /b %errorlevel%
)
if exist "%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" (
    "%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" launch_webcam.py
    exit /b %errorlevel%
)
py -3 launch_webcam.py
