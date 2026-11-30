# PulseDeck Studio 2.0 — WLAN Stream Deck, Direkte Virtual-Cam (wie Camo), Game-HUD & Spotify Auto-Mute

**PulseDeck** macht aus deinem Smartphone per WLAN ein frei konfigurierbares **Stream Deck**, eine **direkte HD-Webcam für Discord, Zoom & Teams (mit eigenem DirectShow-Treiber `PulseDeck Camera` — ohne OBS!)**, eine **Spotify Live-Steuerung mit automatischem Werbe- & Pause-Mute** und ein **dynamisches Game-HUD mit Hardware-Setup-Optimierer**.

---

## Download & Installation (Releases: Windows-Installer + Android APK)

Im GitHub-Release findest du direkt zwei Installationsdateien — einfach herunterladen und loslegen:

1. **Windows-Installer (`PulseDeck-Setup.exe`)**
   - Installiert **PulseDeck Studio 2.0** und **PulseDeck Webcam** inkl. Startmenü- & Desktop-Verknüpfung.
   - Registriert automatisch den nativen Virtual-Cam-Treiber **`PulseDeck Camera`** (`PulseDeckCamera64.dll`), sodass deine Handykamera **sofort in Discord, Teams, Zoom, Chrome & OBS** direkt als Kamera auswählbar ist — **kein OBS Studio nötig!**
2. **Android-App (`PulseDeck.apk`)**
   - Direkt über **Releases** laden *oder* direkt aus **PulseDeck Studio** per **📲 APK QR** kabellos aufs Handy installieren.
   - Alternativ lässt sich PulseDeck auch als Web-App (PWA) über den Haupt-QR-Code in jedem Handy-Browser öffnen.

---

## Hauptfunktionen

- **Direkte Virtual Camera für Discord (`PulseDeck Camera`, ohne OBS Studio)**
  - Eigene native x64-DirectShow-Kamera (`native/pulsedeck_vcam.cpp` → `PulseDeckCamera64.dll`) wie bei Camo Studio.
  - Läuft komplett unabhängig von OBS über eigenen `PulseDeckVirtualCamVideo`-Shared-Memory (auch wenn OBS gleichzeitig läuft, gibt es keine Treiber-Kollisionen).
  - *Optional für OBS Studio:* Falls du das Bild zusätzlich in eine OBS-Szene legen willst, wähle in OBS **Quellen → `+` → Browser** mit URL `http://127.0.0.1:8444/cam/view` (oder direkt **Videoaufnahmegerät → `PulseDeck Camera`**).
- **Spotify Live-Steuerung, Live-Lyrics (Wort & Satz) & Werbe-/Pause-Auto-Mute**
  - Zeigt aktuellen Song, Künstler und Live-Zeitstempel via Windows SMTC + `EnumWindows` (funktioniert sogar, wenn Spotify minimiert im Tray liegt).
  - **Live-Lyrics mit Wort- & Satz-Hervorhebung (`🎤 Lyrics`):** Synchronisiert jede gesungene Zeile und jedes einzelne Wort live in Echtzeit (auf Tablets direkt im Dashboard sichtbar, am Handy über den `🎤`-Button).
  - **Auto-Mute bei Werbung & Pause:** Erkennt Spotify-Werbung (`Advertisement` / `Werbung`) sowie Pause im 0,45s-Takt, mutet Spotify sofort automatisch und entmutet direkt, sobald Musik weiterläuft.
- **Automatische Tablet-Erkennung & Tablet als 2. Windows-Bildschirm (`🖥️ 2. Monitor`)**
  - Erkennt Tablets automatisch (`smallestScreenWidthDp >= 600` bzw. Browser-Viewport) und erweitert das Dashboard automatisch auf **12 Schnellzugriffs-Tasten + eingebettete Live-Lyrics**.
  - Überträgt deinen Desktop (primärer Monitor oder echter erweiterter 2. Windows-Monitor über den installierbaren Virtual Display Driver) mit Touch-Maus- & Scroll-Steuerung per WLAN auf dein Tablet.
- **Kompaktes Handy-Querformat (Zero-Scroll Layout)**
  - Speziell für Smartphones im Querformat optimiert: Alle Steuerelemente passen ohne Herunterscrollen auf den Bildschirm.
- **Dynamisches Game-HUD & Hardware-Optimierer (nur aktiv beim Spielen)**
  - Erkennt Spiele über Taskleiste/Fenstertitel (`EnumWindows`) und Prozesslast (`psutil`).
  - Die dynamische Seite `🎮 <Spiel>` erscheint auf dem Handy automatisch, sobald ein Spiel läuft, zeigt Live-Werte & auf deinen PC zugeschnittene Tipps und optimiert per Klick Windows Spielmodus, Energieplan und unterstützte Game-Configs (inkl. Backup).
- **Cactus Needle 3 (Schlaue KI-Buttons + Einrichtungs-Guides)**
  - Findet installierte Spiele/Apps automatisch vor dem Speichern und prüft z. B. bei *„Discord muten“* direkt deine `settings.json` — fehlt dort ein Keybind, zeigt Cactus die exakte Discord-Anleitung Schritt für Schritt an.
- **Antigravity KI-Benachrichtigungen ans Handy**
  - Integrierter MCP-Server (`pulsedeck/mcp_bridge.py`) + `POST /api/notify` schicken Bestätigungen und Fertig-Meldungen direkt als Push/Toast aufs Smartphone.

---

## Aus dem Quellcode starten & selbst bauen

```powershell
# 1. Abhängigkeiten installieren
pip install -r requirements.txt

# 2. Tests ausführen
$env:QT_QPA_PLATFORM = "offscreen"
pytest -v

# 3. PC Studio starten
python launch_pulsedeck.py
```

Komplett-Build inkl. DirectShow-DLL, `PulseDeck.apk`, `PulseDeck.exe`, `PulseDeckWebcam.exe` und **`PulseDeck-Setup.exe`**:

```powershell
.\scripts\build_all.ps1
```

## Projektstruktur

```text
PulseDeck/
├── android/                        # Android Studio / Gradle App (PulseDeck.apk)
├── assets/                         # Icons, APK & PulseDeckCamera64.dll
├── native/                         # C++ DirectShow Virtual Camera Quelle (ohne OBS)
├── pulsedeck/                      # Python Core (Studio, Server, Cactus KI, Game-HUD, Spotify, Webcam, MCP)
├── scripts/
│   ├── build_all.ps1               # Build-Pipeline (DLL + Tests + APK + EXEs + Setup.exe)
│   └── pulsedeck_installer.iss     # Inno Setup Script für PulseDeck-Setup.exe
├── tests/                          # Automatisierte Pytest-Suite
├── web/                            # PhoneBox-UI / PWA (Querformat-optimiert, Game-HUD, Spotify, Customizer)
└── .github/workflows/              # CI & Release Workflow (Windows-Setup + Android APK)
```
