"""Live PC game detection (taskbar windows + process/load), hardware profiler, and setup optimizer."""

from __future__ import annotations

import configparser
import ctypes
import ctypes.wintypes as wintypes
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

from pulsedeck.app_finder import discover_installed_apps

KNOWN_GAME_EXES: dict[str, dict[str, str]] = {
    "fortniteclient-win64-shipping.exe": {"id": "fortnite", "name": "Fortnite", "genre": "Battle Royale"},
    "fortniteclient-win64-shipping_eac_eos.exe": {"id": "fortnite", "name": "Fortnite", "genre": "Battle Royale"},
    "fortnitelauncher.exe": {"id": "fortnite", "name": "Fortnite", "genre": "Battle Royale"},
    "bread&fred.exe": {"id": "bread_and_fred", "name": "Bread & Fred", "genre": "Co-op Platformer"},
    "cs2.exe": {"id": "cs2", "name": "Counter-Strike 2", "genre": "Tactical FPS"},
    "valorant-win64-shipping.exe": {"id": "valorant", "name": "VALORANT", "genre": "Tactical FPS"},
    "minecraft.windows.exe": {"id": "minecraft", "name": "Minecraft", "genre": "Sandbox"},
    "rocketleague.exe": {"id": "rocket_league", "name": "Rocket League", "genre": "Sports"},
    "gta5.exe": {"id": "gta5", "name": "GTA V", "genre": "Open World"},
    "cyberpunk2077.exe": {"id": "cyberpunk", "name": "Cyberpunk 2077", "genre": "RPG"},
    "league of legends.exe": {"id": "lol", "name": "League of Legends", "genre": "MOBA"},
    "r5apex.exe": {"id": "apex", "name": "Apex Legends", "genre": "Battle Royale"},
    "overwatch.exe": {"id": "overwatch", "name": "Overwatch 2", "genre": "Hero Shooter"},
}

IGNORE_LAUNCHER_EXES = {
    "epicgameslauncher.exe",
    "epicwebhelper.exe",
    "crashreportclient.exe",
    "steam.exe",
    "steamwebhelper.exe",
    "discord.exe",
    "spotify.exe",
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "obs64.exe",
    "explorer.exe",
    "pulsedeck.exe",
    "pulsedeckwebcam.exe",
}

_HW_CACHE: dict[str, Any] | None = None


def get_hardware_profile(force_refresh: bool = False) -> dict[str, Any]:
    """Read real PC CPU, GPU, RAM, Display Hz, and performance tier."""
    global _HW_CACHE
    if _HW_CACHE is not None and not force_refresh:
        return dict(_HW_CACHE)

    cpu_name = "Unbekannte CPU"
    gpu_name = "Standard GPU"
    display_w, display_h, display_hz = 1920, 1080, 60
    ram_gb = round(psutil.virtual_memory().total / (1024**3), 1)
    cores = psutil.cpu_count(logical=False) or 4
    threads = psutil.cpu_count(logical=True) or 8

    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                cpu_name = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass

        try:
            cls_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cls_path) as parent:
                gpus: list[str] = []
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(parent, i)
                        i += 1
                        with winreg.OpenKey(parent, sub) as k:
                            try:
                                desc = str(winreg.QueryValueEx(k, "DriverDesc")[0]).strip()
                                if desc and "basic display" not in desc.lower():
                                    gpus.append(desc)
                            except OSError:
                                pass
                    except OSError:
                        break
                if gpus:
                    dedicated = [g for g in gpus if any(v in g.lower() for v in ("radeon", "geforce", "rtx", "gtx", "arc", "rx "))]
                    gpu_name = dedicated[0] if dedicated else gpus[0]
        except OSError:
            pass

        try:
            class DEVMODEW(ctypes.Structure):
                _fields_ = [
                    ("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", ctypes.c_uint16), ("dmDriverVersion", ctypes.c_uint16),
                    ("dmSize", ctypes.c_uint16), ("dmDriverExtra", ctypes.c_uint16), ("dmFields", ctypes.c_uint32),
                    ("dmPositionX", ctypes.c_int32), ("dmPositionY", ctypes.c_int32), ("dmDisplayOrientation", ctypes.c_uint32),
                    ("dmDisplayFixedOutput", ctypes.c_uint32), ("dmColor", ctypes.c_int16), ("dmDuplex", ctypes.c_int16),
                    ("dmYResolution", ctypes.c_int16), ("dmTTOption", ctypes.c_int16), ("dmCollate", ctypes.c_int16),
                    ("dmFormName", ctypes.c_wchar * 32), ("dmLogPixels", ctypes.c_uint16), ("dmBitsPerPel", ctypes.c_uint32),
                    ("dmPelsWidth", ctypes.c_uint32), ("dmPelsHeight", ctypes.c_uint32), ("dmDisplayFlags", ctypes.c_uint32),
                    ("dmDisplayFrequency", ctypes.c_uint32), ("dmICMMethod", ctypes.c_uint32), ("dmICMIntent", ctypes.c_uint32),
                    ("dmMediaType", ctypes.c_uint32), ("dmDitherType", ctypes.c_uint32), ("dmReserved1", ctypes.c_uint32),
                    ("dmReserved2", ctypes.c_uint32), ("dmPanningWidth", ctypes.c_uint32), ("dmPanningHeight", ctypes.c_uint32),
                ]

            dm = DEVMODEW()
            dm.dmSize = ctypes.sizeof(DEVMODEW)
            u32 = ctypes.WinDLL("user32", use_last_error=True)
            u32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(DEVMODEW)]
            u32.EnumDisplaySettingsW.restype = wintypes.BOOL
            if u32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm)):
                if dm.dmPelsWidth > 0:
                    display_w = int(dm.dmPelsWidth)
                    display_h = int(dm.dmPelsHeight)
                if dm.dmDisplayFrequency > 0:
                    display_hz = int(dm.dmDisplayFrequency)
        except Exception:
            pass

    gl = gpu_name.lower()
    if any(x in gl for x in ("rtx 307", "rtx 308", "rtx 309", "rtx 40", "rtx 50", "rx 68", "rx 69", "rx 78", "rx 79")):
        tier = "high"
    elif any(x in gl for x in ("rx 580", "rx 570", "rx 590", "gtx 106", "gtx 166", "rtx 20", "rtx 306", "rx 66")) or ram_gb >= 16:
        tier = "mid"
    else:
        tier = "low"

    _HW_CACHE = {
        "cpu": cpu_name,
        "cores": cores,
        "threads": threads,
        "ram_gb": ram_gb,
        "gpu": gpu_name,
        "display_w": display_w,
        "display_h": display_h,
        "display_hz": display_hz,
        "tier": tier,
    }
    return dict(_HW_CACHE)


def _list_window_pids() -> tuple[int, dict[int, str]]:
    """Return (foreground_pid, {pid: visible_window_title}) cleanly using 64-bit Win32 ctypes."""
    if sys.platform != "win32":
        return 0, {}
    titles: dict[int, str] = {}
    fg_pid = 0
    try:
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u32.IsWindowVisible.argtypes = [wintypes.HWND]
        u32.IsWindowVisible.restype = wintypes.BOOL
        u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u32.GetWindowTextLengthW.restype = ctypes.c_int
        u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u32.GetWindowTextW.restype = ctypes.c_int
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u32.GetWindowThreadProcessId.restype = wintypes.DWORD
        u32.GetForegroundWindow.restype = wintypes.HWND
        u32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
        u32.EnumWindows.restype = wintypes.BOOL

        fg = u32.GetForegroundWindow()
        if fg:
            pid_dw = wintypes.DWORD()
            u32.GetWindowThreadProcessId(fg, ctypes.byref(pid_dw))
            fg_pid = int(pid_dw.value)

        def cb(hwnd: int, _lp: int) -> bool:
            if u32.IsWindowVisible(hwnd):
                length = u32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    u32.GetWindowTextW(hwnd, buf, length + 1)
                    title = buf.value.strip()
                    if title:
                        pid_dw = wintypes.DWORD()
                        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_dw))
                        pid_i = int(pid_dw.value)
                        if pid_i and pid_i not in titles:
                            titles[pid_i] = title
            return True

        u32.EnumWindows(WNDENUMPROC(cb), 0)
    except Exception:
        pass
    return fg_pid, titles


def _build_game_recommendations(game_id: str, game_name: str, hw: dict[str, Any]) -> dict[str, Any]:
    """Generate personalized settings & rich live tips tailored to detected hardware."""
    hz = int(hw.get("display_hz", 60))
    res = f"{hw.get('display_w', 1920)}×{hw.get('display_h', 1080)}"
    tier = hw.get("tier", "mid")
    gpu = str(hw.get("gpu", "GPU"))
    cpu = str(hw.get("cpu", "CPU"))
    ram = hw.get("ram_gb", 16.0)
    fps_cap = 120 if hz <= 75 else hz

    if game_id == "fortnite":
        render_mode = "Performance / DirectX 11" if ("rx 5" in gpu.lower() or tier != "high") else "DirectX 12 (DLSS/TSR)"
        textures = "Mittel" if tier == "mid" else ("Hoch" if tier == "high" else "Niedrig")
        return {
            "can_auto_apply": True,
            "summary": f"Optimiert für {cpu.split('  ')[0]} + {gpu} ({ram} GB RAM, {res} @ {hz}Hz)",
            "tips": [
                "💡 Performance/DX11 + Schatten AUS bringt auf RX 580 / Ryzen 1600 ca. +40–55% stabilere 1%-Low-FPS.",
                f"🎯 FPS-Limit auf {fps_cap} FPS senkt deinen Input-Lag auch am {hz}Hz-Display spürbar.",
                "🔇 Tasten-Tipp: Mit Mic Mute + Clip-Hotkey (F9) steuerst du Discord & OBS direkt nebenbei.",
                "🧹 Sichtweite auf „Weit“ hält Gegner/Builds scharf, während Effekte auf „Niedrig“ GPU-Drops verhindern.",
            ],
            "settings": [
                {"name": "Rendering-Modus", "value": render_mode},
                {"name": "Auflösung & 3D", "value": f"{res} · 100% (VSync Aus)"},
                {"name": "FPS-Limit", "value": f"{fps_cap} FPS (bShowFPS: AN)"},
                {"name": "Schatten & GI", "value": "Aus / Niedrig"},
                {"name": "Sichtweite", "value": "Weit (Qualität 2)"},
                {"name": "Texturen & Effekte", "value": f"Texturen {textures} · Effekte Niedrig"},
                {"name": "Windows Tuning", "value": "Spielmodus AN · Energieplan Höchstleistung"},
            ],
        }

    if game_id == "bread_and_fred":
        return {
            "can_auto_apply": True,
            "summary": f"Co-op Setup für {gpu} ({res} @ {hz}Hz)",
            "tips": [
                "🐧 VSync/FPS sauber auf Monitor-Hz synchronisieren verhindert Tearing beim Springen.",
                "🎙️ Discord Push-to-Mute / Toggle-Mute Griffbereit halten für enge Timing-Calls!",
            ],
            "settings": [
                {"name": "Auflösung", "value": f"{res} Vollbild"},
                {"name": "FPS-Limit", "value": f"{hz} FPS (Stabil)"},
                {"name": "Windows Tuning", "value": "Spielmodus AN · Energieplan Höchstleistung"},
            ],
        }

    return {
        "can_auto_apply": True,
        "summary": f"Empfohlen für {cpu.split('  ')[0]} + {gpu} ({ram} GB RAM, {res} @ {hz}Hz)",
        "tips": [
            f"⚡ Für {gpu} ({tier.upper()}-Tier) auf {res} sind mittlere Texturen + niedrige Schatten optimal.",
            "🔋 Windows Energieplan „Höchstleistung“ + Spielmodus verhindern CPU-Takteinbrüche im Gefecht.",
        ],
        "settings": [
            {"name": "Auflösung", "value": f"{res} · VSync Aus"},
            {"name": "Bildrate", "value": f"{fps_cap} FPS Cap"},
            {"name": "Schatten & Nachbearbeitung", "value": "Niedrig" if tier != "high" else "Mittel"},
            {"name": "Texturen", "value": "Mittel" if tier == "mid" else ("Hoch" if tier == "high" else "Niedrig")},
            {"name": "Windows Tuning", "value": "Spielmodus AN · Höchstleistung"},
        ],
    }


class GameMonitor:
    """Monitors running processes, taskbar windows, and PC load for active games."""

    def __init__(self) -> None:
        self._proc_cache: dict[int, psutil.Process] = {}
        self._active_game_id: str | None = None
        self._started_at: float | None = None
        self._simulated_game: dict[str, Any] | None = None

    def set_simulated_game(self, name: str | None) -> None:
        if not name or not name.strip():
            self._simulated_game = None
            return
        clean = name.strip()
        gid = "fortnite" if "fortnite" in clean.lower() else ("bread_and_fred" if "bread" in clean.lower() else clean.lower().replace(" ", "_"))
        self._simulated_game = {"id": gid, "name": clean, "exe": f"{clean}.exe", "pid": 0, "simulated": True}

    def snapshot(self) -> dict[str, Any]:
        hw = get_hardware_profile()
        installed = discover_installed_apps()
        installed_exes: dict[str, dict[str, Any]] = {}
        for app in installed:
            for key in ("icon_path", "action_value"):
                val = str(app.get(key) or "")
                if val.lower().endswith(".exe"):
                    installed_exes[Path(val).name.lower()] = app

        fg_pid, win_titles = _list_window_pids()

        matched: dict[str, Any] | None = None
        if self._simulated_game:
            sim = self._simulated_game
            rec = _build_game_recommendations(sim["id"], sim["name"], hw)
            return {
                "active": True,
                "simulated": True,
                "id": sim["id"],
                "name": sim["name"],
                "exe": sim["exe"],
                "pid": 0,
                "source": "Simulation",
                "in_foreground": True,
                "in_taskbar": True,
                "window_title": sim["name"],
                "cpu_percent": round(psutil.cpu_percent(interval=None), 1),
                "ram_mb": 2450,
                "session_sec": 42,
                "hardware": hw,
                **rec,
            }

        alive_pids: set[int] = set()
        candidates: list[tuple[int, dict[str, Any]]] = []
        logical_cores = max(1, psutil.cpu_count(logical=True) or 1)

        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                pid = int(p.info["pid"])
                alive_pids.add(pid)
                pname = str(p.info.get("name") or "")
                low = pname.lower()
                if not low or low in IGNORE_LAUNCHER_EXES:
                    continue

                known = KNOWN_GAME_EXES.get(low)
                inst_app = installed_exes.get(low) if (low in installed_exes and installed_exes[low].get("source") in ("Epic Games", "Steam")) else None
                if not known and not inst_app:
                    continue

                proc = self._proc_cache.get(pid)
                if proc is None:
                    proc = p
                    proc.cpu_percent(interval=None)
                    self._proc_cache[pid] = proc
                cpu_pct = round(proc.cpu_percent(interval=None) / logical_cores, 1)
                mem = p.info.get("memory_info")
                ram_mb = round((mem.rss if mem else 0) / (1024 * 1024))
                win_title = win_titles.get(pid, "")
                in_fg = pid == fg_pid
                in_taskbar = bool(win_title)

                # Guard: ignore tiny idle helper subprocesses (< 80 MB without taskbar window)
                if ram_mb < 80 and not in_taskbar and not in_fg:
                    continue

                score = ram_mb + (1500 if in_fg else 0) + (600 if in_taskbar else 0) + int(cpu_pct * 20)
                if known:
                    gid, gname, genre = known["id"], known["name"], known["genre"]
                    src = "Game Engine"
                else:
                    assert inst_app is not None
                    gid = inst_app["name"].lower().replace(" ", "_")
                    gname = inst_app["name"]
                    genre = inst_app.get("subtitle", "PC Spiel")
                    src = inst_app.get("source", "Launcher")

                candidates.append(
                    (
                        score,
                        {
                            "id": gid,
                            "name": gname,
                            "genre": genre,
                            "exe": pname,
                            "pid": pid,
                            "source": src,
                            "in_foreground": in_fg,
                            "in_taskbar": in_taskbar,
                            "window_title": win_title or gname,
                            "cpu_percent": cpu_pct,
                            "ram_mb": ram_mb,
                        },
                    )
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        for stale in list(self._proc_cache):
            if stale not in alive_pids:
                self._proc_cache.pop(stale, None)

        if candidates:
            candidates.sort(key=lambda x: -x[0])
            matched = candidates[0][1]

        if not matched:
            self._active_game_id = None
            self._started_at = None
            return {"active": False, "hardware": hw}

        now = time.monotonic()
        if self._active_game_id != matched["id"]:
            self._active_game_id = matched["id"]
            self._started_at = now
        session_sec = int(now - (self._started_at or now))

        rec = _build_game_recommendations(matched["id"], matched["name"], hw)
        return {
            "active": True,
            "simulated": False,
            "session_sec": session_sec,
            "hardware": hw,
            **matched,
            **rec,
        }


def apply_game_setup_recommendations(game_id: str, hw: dict[str, Any] | None = None) -> dict[str, Any]:
    """Safely apply recommended Windows Game Mode, Power Plan, and game INI tweaks with backup."""
    if hw is None:
        hw = get_hardware_profile()
    applied: list[str] = []
    hz = int(hw.get("display_hz", 60))
    fps_cap = 120 if hz <= 75 else hz
    tier = hw.get("tier", "mid")

    if sys.platform == "win32":
        import winreg

        # 1. Enable Windows Game Mode cleanly
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as k:
                winreg.SetValueEx(k, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1)
            applied.append("Windows Spielmodus aktiviert")
        except OSError:
            pass

        # 2. Switch to High Performance Power Plan (standard Windows GUID)
        try:
            proc = subprocess.run(
                ["powercfg", "/setactive", "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"],
                capture_output=True,
                timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0:
                applied.append("Windows Energieplan auf Höchstleistung gesetzt")
        except Exception:
            pass

    # 3. Fortnite GameUserSettings.ini safe backup + optimization
    if game_id == "fortnite":
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        ini_path = local_app / "FortniteGame" / "Saved" / "Config" / "WindowsClient" / "GameUserSettings.ini"
        if ini_path.is_file():
            try:
                bak = ini_path.with_suffix(".ini.pulsedeck.bak")
                if not bak.exists():
                    shutil.copy2(ini_path, bak)
                text = ini_path.read_text(encoding="utf-8", errors="ignore")
                tex_q = 1 if tier == "mid" else (2 if tier == "high" else 0)
                updates = {
                    "bShowFPS": "True",
                    "bUseVSync": "False",
                    "bMotionBlur": "False",
                    "FrameRateLimit": f"{float(fps_cap):.6f}",
                    "sg.ResolutionQuality": "100" if tier != "low" else "80",
                    "sg.ViewDistanceQuality": "2",
                    "sg.ShadowQuality": "0",
                    "sg.GlobalIlluminationQuality": "0",
                    "sg.ReflectionQuality": "0",
                    "sg.EffectsQuality": "0",
                    "sg.PostProcessQuality": "0",
                    "sg.TextureQuality": str(tex_q),
                }
                lines = text.splitlines()
                new_lines: list[str] = []
                seen: set[str] = set()
                for line in lines:
                    if "=" in line and not line.strip().startswith((";", "[")):
                        k = line.split("=", 1)[0].strip()
                        if k in updates:
                            new_lines.append(f"{k}={updates[k]}")
                            seen.add(k)
                            continue
                    new_lines.append(line)
                ini_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
                applied.append(f"Fortnite GameUserSettings.ini optimiert (Backup: {bak.name})")
            except Exception as exc:
                return {"ok": False, "error": f"Fortnite Config Fehler: {exc}", "applied": applied}

    if not applied:
        return {"ok": False, "error": "Keine anwendbaren Einstellungen gefunden."}
    return {"ok": True, "applied": applied, "message": " · ".join(applied)}
