param(
    [switch]$SkipApk,
    [switch]$SkipExe,
    [switch]$SkipSetup,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $PythonExe) {
    $LocalPy = Join-Path $env:LOCALAPPDATA "Python\pythoncore-3.15-64\python.exe"
    if (Test-Path $LocalPy) { $PythonExe = $LocalPy }
}
if (-not $PythonExe) {
    throw "Python nicht gefunden. Bitte Python >= 3.11 installieren."
}

# 1. Rebuild Native DirectShow Virtual Camera DLL if Zig is available
$ZigExe = (Get-Command zig -ErrorAction SilentlyContinue).Source
if (-not $ZigExe) {
    $ZigExe = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter "zig.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName)
}
if ($ZigExe -and (Test-Path $ZigExe)) {
    Write-Host "[1/5] PulseDeck Camera DirectShow DLL (x64) kompilieren..." -ForegroundColor Cyan
    & $ZigExe c++ -target x86_64-windows-gnu -shared -O2 -std=c++17 -D_WIN32_WINNT=0x0601 `
        "native\pulsedeck_vcam.cpp" "native\pulsedeck_vcam.def" `
        -o "assets\PulseDeckCamera64.dll" `
        -lole32 -loleaut32 -luuid -ladvapi32 -lstrmiids
    if ($LASTEXITCODE -ne 0) { throw "DirectShow DLL Kompilierung fehlgeschlagen." }
}

if (-not $SkipTests) {
    Write-Host "[2/5] Tests ausfuehren..." -ForegroundColor Cyan
    $env:QT_QPA_PLATFORM = "offscreen"
    & $PythonExe -m pytest -v
    if ($LASTEXITCODE -ne 0) { throw "Tests fehlgeschlagen." }
}

if (-not $SkipApk) {
    Write-Host "[3/5] Android APK bauen..." -ForegroundColor Cyan
    $Toolchain = Join-Path $env:LOCALAPPDATA "PulseDeckToolchain"
    if (Test-Path $Toolchain) {
        $env:JAVA_HOME = Join-Path $Toolchain "jdk-17.0.21.1+2"
        $env:ANDROID_HOME = Join-Path $Toolchain "android-sdk"
        $GradleBat = Join-Path $Toolchain "gradle-8.10.2\bin\gradle.bat"
    } else {
        $GradleBat = (Get-Command gradle -ErrorAction SilentlyContinue).Source
    }
    if ($GradleBat -and (Test-Path $GradleBat)) {
        Push-Location (Join-Path $Root "android")
        & $GradleBat assembleDebug --offline --no-daemon
        Pop-Location
        $ApkOut = Join-Path $Root "android\app\build\outputs\apk\debug\app-debug.apk"
        if (Test-Path $ApkOut) {
            New-Item -ItemType Directory -Force -Path (Join-Path $Root "dist") | Out-Null
            Copy-Item $ApkOut (Join-Path $Root "dist\PulseDeck.apk") -Force
            Copy-Item $ApkOut (Join-Path $Root "assets\PulseDeck.apk") -Force
            Copy-Item $ApkOut (Join-Path $Root "PulseDeck.apk") -Force
        }
    } else {
        Write-Warning "Gradle/Android SDK nicht gefunden — APK-Build uebersprungen."
    }
}

if (-not $SkipExe) {
    Write-Host "[4/5] Windows EXEs mit PyInstaller bauen..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path (Join-Path $Root "dist") | Out-Null

    & $PythonExe -m PyInstaller --noconfirm --clean --windowed --name PulseDeck `
        --icon "assets\pulsedeck.ico" `
        --add-data "web;web" --add-data "assets;assets" `
        --workpath ".pyi_build" `
        "launch_pulsedeck.py"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller PulseDeck fehlgeschlagen." }

    & $PythonExe -m PyInstaller --noconfirm --clean --windowed --name PulseDeckWebcam `
        --icon "assets\pulsedeck.ico" `
        --add-data "web;web" --add-data "assets;assets" `
        --distpath ".pyi_dist_cam" --workpath ".pyi_build_cam" `
        "launch_webcam.py"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller PulseDeckWebcam fehlgeschlagen." }

    New-Item -ItemType Directory -Force -Path (Join-Path $Root "dist\PulseDeckWebcam") | Out-Null
    Copy-Item ".pyi_dist_cam\PulseDeckWebcam\*" (Join-Path $Root "dist\PulseDeckWebcam") -Recurse -Force
    Remove-Item ".pyi_build", ".pyi_build_cam", ".pyi_dist_cam", "PulseDeck.spec", "PulseDeckWebcam.spec" -Recurse -Force -ErrorAction SilentlyContinue
}

if (-not $SkipSetup) {
    $IsccExe = (Get-Command iscc -ErrorAction SilentlyContinue).Source
    if (-not $IsccExe) {
        $IsccExe = (Get-ChildItem "$env:LOCALAPPDATA\Programs", "C:\Program Files (x86)", "C:\Program Files" -Recurse -Filter "ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName)
    }
    if ($IsccExe -and (Test-Path $IsccExe)) {
        Write-Host "[5/5] Windows Installer (PulseDeck-Setup.exe) mit Inno Setup bauen..." -ForegroundColor Cyan
        & $IsccExe (Join-Path $Root "scripts\pulsedeck_installer.iss")
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup fehlgeschlagen." }
    } else {
        Write-Warning "Inno Setup (ISCC.exe) nicht gefunden — Setup-Installer uebersprungen."
    }
}

Write-Host "Build abgeschlossen!" -ForegroundColor Green
