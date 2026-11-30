@echo off
title PulseDeck Deinstallieren
cd /d "%~dp0"
echo PulseDeck Studio & Webcam werden beendet...
taskkill /F /IM PulseDeck.exe >nul 2>nul
taskkill /F /IM PulseDeckWebcam.exe >nul 2>nul

if exist "%LOCALAPPDATA%\Programs\PulseDeck\unins000.exe" (
    start "" "%LOCALAPPDATA%\Programs\PulseDeck\unins000.exe"
    exit /b 0
)
if exist "unins000.exe" (
    start "" "unins000.exe"
    exit /b 0
)

echo Entferne PulseDeck Virtual Camera Treiber-Registrierung...
if exist "assets\PulseDeckCamera64.dll" (
    regsvr32 /s /u "assets\PulseDeckCamera64.dll"
)
reg delete "HKCU\Software\Classes\CLSID\{6F7B1290-9A3E-4D1B-B5C8-1D2E3F4A5B6C}" /f >nul 2>nul
reg delete "HKCU\Software\Classes\CLSID\{860BB310-5D01-11D0-BD3B-00A0C911CE86}\Instance\{6F7B1290-9A3E-4D1B-B5C8-1D2E3F4A5B6C}" /f >nul 2>nul
if exist "%LOCALAPPDATA%\PulseDeck" rmdir /S /Q "%LOCALAPPDATA%\PulseDeck"
echo Deinstallation der Treiber abgeschlossen.
pause
