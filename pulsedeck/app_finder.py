"""Automatic Windows app & game discovery (Epic, Steam, Start Menu, Registry, PATH)."""

from __future__ import annotations

import configparser
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

_CACHE_LOCK = threading.Lock()
_CACHED_APPS: list[dict[str, Any]] = []
_CACHED_AT: float = 0.0
_CACHE_TTL_SEC = 120.0

ALIASES: dict[str, str] = {
    "fn": "fortnite",
    "dc": "discord",
    "ps": "powershell",
    "rechner": "calc",
    "calculator": "calc",
    "dateien": "explorer",
    "terminal": "powershell",
    "cmd": "cmd",
    "browser": "chrome",
    "vscode": "visual studio code",
}

ACCENT_HINTS: tuple[tuple[str, str, str], ...] = (
    ("fortnite", "#7c3aed", "🎮"),
    ("epic games", "#334155", "🕹️"),
    ("steam", "#1d4ed8", "🎮"),
    ("discord", "#4f46e5", "💬"),
    ("spotify", "#059669", "🎵"),
    ("obs", "#6d28d9", "🎬"),
    ("chrome", "#0284c7", "🌐"),
    ("edge", "#0284c7", "🌐"),
    ("firefox", "#ea580c", "🦊"),
    ("vlc", "#ea580c", "🎞️"),
    ("code", "#2563eb", "💻"),
    ("powershell", "#1d4ed8", "💻"),
    ("explorer", "#ca8a04", "📁"),
    ("calc", "#475569", "🧮"),
    ("valorant", "#e11d48", "🎯"),
    ("minecraft", "#059669", "⛏️"),
    ("bread", "#d97706", "🍞"),
)

IGNORE_EXES = {
    "unins000.exe",
    "uninstall.exe",
    "uninstallhelper",
    "crashreportclient",
    "ueprereqsetup",
    "vc_redist",
    "dxsetup",
    "easyanticheat",
    "update.exe",
    "installer",
}


def _style_for_name(name: str, default_emoji: str = "⚡") -> tuple[str, str]:
    low = name.lower()
    for kw, color, emoji in ACCENT_HINTS:
        if kw in low:
            return color, emoji
    return "#2563eb", default_emoji


def _clean_icon_path(raw: str) -> str:
    txt = (raw or "").strip().strip('"')
    if "," in txt:
        head, tail = txt.rsplit(",", 1)
        if tail.strip().lstrip("-").isdigit():
            txt = head.strip()
    return txt


def _find_best_exe_in_dir(install_dir: str, preferred_rel: str = "") -> str:
    base = Path(install_dir)
    if not base.is_dir():
        return ""
    if preferred_rel:
        cand = base / preferred_rel.replace("/", os.sep)
        if cand.is_file():
            return str(cand)
    exes: list[Path] = []
    try:
        for p in base.rglob("*.exe"):
            low = p.name.lower()
            if any(bad in low for bad in IGNORE_EXES):
                continue
            exes.append(p)
            if len(exes) >= 40:
                break
    except OSError:
        return ""
    if not exes:
        return ""
    exes.sort(key=lambda p: (0 if "launcher" in p.name.lower() else 1, -p.stat().st_size if p.exists() else 0))
    return str(exes[0])


def _scan_epic_games() -> list[dict[str, Any]]:
    manifest_dir = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
    if not manifest_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for item_file in manifest_dir.glob("*.item"):
        try:
            data = json.loads(item_file.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        name = str(data.get("DisplayName") or data.get("AppName") or "").strip()
        if not name or data.get("bIsIncompleteInstall"):
            continue
        ns = str(data.get("CatalogNamespace") or "").strip()
        cid = str(data.get("CatalogItemId") or "").strip()
        app_name = str(data.get("AppName") or "").strip()
        install_loc = str(data.get("InstallLocation") or "").strip()
        launch_rel = str(data.get("LaunchExecutable") or "").strip()

        exe_path = _find_best_exe_in_dir(install_loc, launch_rel)
        if ns and cid and app_name:
            # Official Epic Games Launcher protocol keeps EAC + online auth working cleanly
            raw_id = f"{ns}:{cid}:{app_name}"
            uri = f"com.epicgames.launcher://apps/{urllib.parse.quote(raw_id, safe='')}?action=launch&silent=true"
        else:
            uri = exe_path

        if not uri:
            continue
        color, emoji = _style_for_name(name, "🎮")
        out.append(
            {
                "name": name,
                "subtitle": "Epic Games",
                "action_type": "app",
                "action_value": uri,
                "alt_value": exe_path,
                "icon_path": exe_path,
                "color": color,
                "emoji": emoji,
                "source": "Epic Games",
            }
        )
    return out


def _scan_steam_games() -> list[dict[str, Any]]:
    if sys.platform != "win32":
        return []
    import winreg

    steam_dir = ""
    for root, sub, val in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(root, sub) as k:
                steam_dir = str(winreg.QueryValueEx(k, val)[0]).strip()
                if steam_dir:
                    break
        except OSError:
            continue

    if not steam_dir:
        return []

    libs = [Path(steam_dir)]
    vdf_path = Path(steam_dir) / "steamapps" / "libraryfolders.vdf"
    if vdf_path.is_file():
        try:
            txt = vdf_path.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                p = Path(m.group(1).replace("\\\\", "\\"))
                if p.is_dir() and p not in libs:
                    libs.append(p)
        except OSError:
            pass

    out: list[dict[str, Any]] = []
    for lib in libs:
        apps_dir = lib / "steamapps"
        if not apps_dir.is_dir():
            continue
        for acf in apps_dir.glob("appmanifest_*.acf"):
            try:
                content = acf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            appid_m = re.search(r'"appid"\s+"(\d+)"', content)
            name_m = re.search(r'"name"\s+"([^"]+)"', content)
            inst_m = re.search(r'"installdir"\s+"([^"]+)"', content)
            if not appid_m or not name_m:
                continue
            appid = appid_m.group(1)
            name = name_m.group(1).strip()
            if name.lower().startswith("steamworks common redistributables"):
                continue
            install_dir = str(apps_dir / "common" / inst_m.group(1)) if inst_m else ""
            exe_path = _find_best_exe_in_dir(install_dir) if install_dir else ""
            color, emoji = _style_for_name(name, "🎮")
            out.append(
                {
                    "name": name,
                    "subtitle": "Steam",
                    "action_type": "app",
                    "action_value": f"steam://rungameid/{appid}",
                    "alt_value": exe_path,
                    "icon_path": exe_path,
                    "color": color,
                    "emoji": emoji,
                    "source": "Steam",
                }
            )
    return out


def _scan_registry_apps() -> list[dict[str, Any]]:
    if sys.platform != "win32":
        return []
    import winreg

    out: list[dict[str, Any]] = []
    # App Paths
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for sub in (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths",
        ):
            try:
                with winreg.OpenKey(root, sub) as parent:
                    i = 0
                    while True:
                        try:
                            key_name = winreg.EnumKey(parent, i)
                            i += 1
                            with winreg.OpenKey(parent, key_name) as k:
                                target = str(winreg.QueryValueEx(k, "")[0]).strip().strip('"')
                                if target and os.path.isfile(target) and "windowsapps" not in target.lower():
                                    pretty = Path(key_name).stem
                                    color, emoji = _style_for_name(pretty, "📦")
                                    out.append(
                                        {
                                            "name": pretty,
                                            "subtitle": "Windows App",
                                            "action_type": "app",
                                            "action_value": target,
                                            "icon_path": target,
                                            "color": color,
                                            "emoji": emoji,
                                            "source": "Registry",
                                        }
                                    )
                        except OSError:
                            break
            except OSError:
                continue

    # Uninstall DisplayName + DisplayIcon
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for sub in (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ):
            try:
                with winreg.OpenKey(root, sub) as parent:
                    i = 0
                    while True:
                        try:
                            sub_name = winreg.EnumKey(parent, i)
                            i += 1
                            with winreg.OpenKey(parent, sub_name) as k:
                                try:
                                    dname = str(winreg.QueryValueEx(k, "DisplayName")[0]).strip()
                                except OSError:
                                    continue
                                if not dname:
                                    continue
                                low_dn = dname.lower()
                                if any(bad in low_dn for bad in ("redistributable", "runtime", "sdk", "update for")):
                                    continue
                                dicon = ""
                                inst = ""
                                try:
                                    dicon = _clean_icon_path(str(winreg.QueryValueEx(k, "DisplayIcon")[0]))
                                except OSError:
                                    pass
                                try:
                                    inst = str(winreg.QueryValueEx(k, "InstallLocation")[0]).strip().strip('"')
                                except OSError:
                                    pass
                                exe_target = ""
                                if dicon.lower().endswith(".exe") and os.path.isfile(dicon) and not any(bad in dicon.lower() for bad in IGNORE_EXES):
                                    exe_target = dicon
                                elif inst and os.path.isdir(inst):
                                    exe_target = _find_best_exe_in_dir(inst)
                                if not exe_target or any(bad in exe_target.lower() for bad in IGNORE_EXES):
                                    continue
                                color, emoji = _style_for_name(dname, "📦")
                                out.append(
                                    {
                                        "name": dname,
                                        "subtitle": "Installierte App",
                                        "action_type": "app",
                                        "action_value": exe_target,
                                        "icon_path": dicon if dicon and os.path.isfile(dicon) else exe_target,
                                        "color": color,
                                        "emoji": emoji,
                                        "source": "Registry",
                                    }
                                )
                        except OSError:
                            break
            except OSError:
                continue
    return out


def _scan_shortcuts() -> list[dict[str, Any]]:
    if sys.platform != "win32":
        return []
    roots = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop",
        Path.home() / "Desktop",
    ]
    out: list[dict[str, Any]] = []
    lnk_files: list[Path] = []
    for base in roots:
        if not base or not base.is_dir():
            continue
        for p in base.rglob("*.url"):
            try:
                cp = configparser.ConfigParser(interpolation=None)
                cp.read(p, encoding="utf-8", errors="ignore")
                if not cp.has_section("InternetShortcut"):
                    continue
                url = cp.get("InternetShortcut", "URL", fallback="").strip()
                ico = _clean_icon_path(cp.get("InternetShortcut", "IconFile", fallback=""))
                if not url:
                    continue
                is_app_proto = "://" in url and not url.lower().startswith(("http://", "https://"))
                color, emoji = _style_for_name(p.stem, "🎮" if is_app_proto else "🌐")
                out.append(
                    {
                        "name": p.stem,
                        "subtitle": "Desktop/Startmenü",
                        "action_type": "app" if is_app_proto else "url",
                        "action_value": url,
                        "icon_path": ico if ico and os.path.isfile(ico) else str(p),
                        "color": color,
                        "emoji": emoji,
                        "source": "Shortcut",
                    }
                )
            except Exception:
                continue

        for p in base.rglob("*.lnk"):
            low = p.stem.lower()
            if any(bad in low for bad in ("uninstall", "deinstall", "hilfe", "help", "readme", "manual")):
                continue
            lnk_files.append(p)
            if len(lnk_files) >= 180:
                break

    # Resolve .lnk target paths via fast WScript.Shell batch (best-effort)
    resolved_targets: dict[str, tuple[str, str]] = {}
    if lnk_files:
        ps_script = (
            "$sh = New-Object -ComObject WScript.Shell; "
            "$items = @(); "
            "foreach($f in $args){ try { $sc = $sh.CreateShortcut($f); "
            "$items += [PSCustomObject]@{p=$f; t=$sc.TargetPath; i=$sc.IconLocation} } catch {} }; "
            "$items | ConvertTo-Json -Compress"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script, *[str(x) for x in lnk_files[:120]]],
                capture_output=True,
                text=True,
                timeout=4.5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parsed = json.loads(proc.stdout.strip())
                if isinstance(parsed, dict):
                    parsed = [parsed]
                for entry in parsed:
                    resolved_targets[str(entry.get("p", ""))] = (
                        str(entry.get("t", "")).strip(),
                        _clean_icon_path(str(entry.get("i", ""))),
                    )
        except Exception:
            pass

    for p in lnk_files:
        target, ico = resolved_targets.get(str(p), ("", ""))
        action_val = target if target and os.path.exists(target) else str(p)
        icon_p = ico if ico and os.path.isfile(ico) else (target if target and os.path.isfile(target) else str(p))
        color, emoji = _style_for_name(p.stem, "📦")
        out.append(
            {
                "name": p.stem,
                "subtitle": "Startmenü",
                "action_type": "app",
                "action_value": action_val,
                "icon_path": icon_p,
                "color": color,
                "emoji": emoji,
                "source": "Startmenü",
            }
        )
    return out


def _scan_builtin_tools() -> list[dict[str, Any]]:
    tools = [
        ("PowerShell", "powershell.exe", "Terminal", "#1d4ed8", "💻"),
        ("Windows Explorer", "explorer.exe", "Dateien", "#ca8a04", "📁"),
        ("Rechner", "calc.exe", "Windows", "#475569", "🧮"),
        ("Editor (Notepad)", "notepad.exe", "Windows", "#334155", "📝"),
        ("Paint", "mspaint.exe", "Windows", "#0284c7", "🎨"),
        ("CMD Eingabeaufforderung", "cmd.exe", "Terminal", "#1e293b", "⌨️"),
    ]
    out: list[dict[str, Any]] = []
    for name, exe, sub, color, emoji in tools:
        resolved = shutil.which(exe) or exe
        out.append(
            {
                "name": name,
                "subtitle": sub,
                "action_type": "app",
                "action_value": exe,
                "icon_path": resolved,
                "color": color,
                "emoji": emoji,
                "source": "Windows",
            }
        )
    return out


def _scan_known_local_apps() -> list[dict[str, Any]]:
    """Explicitly check common user-profile apps (Spotify, Discord, OBS Studio)."""
    if sys.platform != "win32":
        return []
    out: list[dict[str, Any]] = []
    appdata = Path(os.environ.get("APPDATA", ""))
    localappdata = Path(os.environ.get("LOCALAPPDATA", ""))

    spotify_exe = appdata / "Spotify" / "Spotify.exe"
    if spotify_exe.is_file():
        out.append(
            {
                "name": "Spotify",
                "subtitle": "Musik & Audio",
                "action_type": "app",
                "action_value": str(spotify_exe),
                "icon_path": str(spotify_exe),
                "color": "#059669",
                "emoji": "🎵",
                "source": "UserApp",
            }
        )

    discord_root = localappdata / "Discord"
    if discord_root.is_dir():
        app_exes = sorted(discord_root.glob("app-*/Discord.exe"), reverse=True)
        update_exe = discord_root / "Update.exe"
        icon_p = str(app_exes[0]) if app_exes else (str(update_exe) if update_exe.is_file() else "")
        launch_val = f'"{update_exe}" --processStart Discord.exe' if update_exe.is_file() else icon_p
        if launch_val:
            out.append(
                {
                    "name": "Discord",
                    "subtitle": "Sprachchat",
                    "action_type": "app",
                    "action_value": launch_val,
                    "icon_path": icon_p,
                    "color": "#4f46e5",
                    "emoji": "💬",
                    "source": "UserApp",
                }
            )

    obs_exe = Path(r"C:\Program Files\obs-studio\bin\64bit\obs64.exe")
    if obs_exe.is_file():
        out.append(
            {
                "name": "OBS Studio",
                "subtitle": "Streaming & Aufnahme",
                "action_type": "app",
                "action_value": str(obs_exe),
                "icon_path": str(obs_exe),
                "color": "#6d28d9",
                "emoji": "🎬",
                "source": "UserApp",
            }
        )
    return out


_VK_NAME_MAP = {
    17: "ctrl", 162: "ctrl", 163: "ctrl",
    16: "shift", 160: "shift", 161: "shift",
    18: "alt", 164: "alt", 165: "alt",
    91: "win", 92: "win",
    32: "space", 9: "tab", 13: "enter", 27: "esc",
    190: ".", 188: ",", 189: "-", 187: "=",
}


def _decode_discord_shortcut(shortcut: Any) -> str | None:
    if not isinstance(shortcut, list) or not shortcut:
        return None
    keys: list[str] = []
    for item in shortcut:
        code = item[1] if isinstance(item, list) and len(item) >= 2 else item
        if not isinstance(code, int):
            continue
        if code in _VK_NAME_MAP:
            name = _VK_NAME_MAP[code]
        elif 65 <= code <= 90 or 48 <= code <= 57:
            name = chr(code).lower()
        elif 112 <= code <= 123:
            name = f"f{code - 111}"
        else:
            continue
        if name not in keys:
            keys.append(name)
    return "+".join(keys) if keys else None


def find_discord_keybind(action_kind: str = "mute") -> dict[str, Any]:
    """Check whether Discord is installed and whether a Toggle Mute/Deafen keybind is configured."""
    appdata = Path(os.environ.get("APPDATA", ""))
    localappdata = Path(os.environ.get("LOCALAPPDATA", ""))
    installed = (localappdata / "Discord" / "Update.exe").is_file() or bool(list((localappdata / "Discord").glob("app-*/Discord.exe")) if (localappdata / "Discord").is_dir() else False)

    target_actions = {"TOGGLE_MUTE", "PUSH_TO_MUTE"} if action_kind == "mute" else {"TOGGLE_DEAFEN"}
    cfg_paths = [appdata / d / "settings.json" for d in ("discord", "discordcanary", "discordptb")]
    checked_path = ""
    for p in cfg_paths:
        if not p.is_file():
            continue
        checked_path = str(p)
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        raw_binds = data.get("KEYBINDS") or data.get("keybinds") or []
        if isinstance(raw_binds, list):
            for entry in raw_binds:
                if not isinstance(entry, dict):
                    continue
                act = str(entry.get("action") or "").upper()
                if act in target_actions or (action_kind in act.lower()):
                    combo = _decode_discord_shortcut(entry.get("shortcut") or entry.get("keybind"))
                    if combo:
                        return {
                            "installed": True,
                            "found_keybind": True,
                            "combo": combo,
                            "config_path": checked_path,
                        }
    return {
        "installed": installed or bool(checked_path),
        "found_keybind": False,
        "combo": None,
        "config_path": checked_path,
    }


def discover_installed_apps(force_refresh: bool = False) -> list[dict[str, Any]]:
    """Return cached list of installed Windows apps & games."""
    global _CACHED_APPS, _CACHED_AT
    now = time.monotonic()
    with _CACHE_LOCK:
        if not force_refresh and _CACHED_APPS and (now - _CACHED_AT) < _CACHE_TTL_SEC:
            return list(_CACHED_APPS)

    raw = (
        _scan_epic_games()
        + _scan_steam_games()
        + _scan_known_local_apps()
        + _scan_shortcuts()
        + _scan_registry_apps()
        + _scan_builtin_tools()
    )

    dedup: dict[str, dict[str, Any]] = {}
    for item in raw:
        key = re.sub(r"[^a-z0-9]+", "", item["name"].lower()) + "::" + item["source"]
        if key not in dedup:
            dedup[key] = item

    # Sort Epic/Steam games & Start Menu ahead of raw registry entries
    priority = {"Epic Games": 0, "Steam": 1, "UserApp": 2, "Shortcut": 2, "Startmenü": 3, "Windows": 4, "Registry": 5}
    items = sorted(dedup.values(), key=lambda x: (priority.get(x["source"], 9), x["name"].lower()))

    with _CACHE_LOCK:
        _CACHED_APPS = items
        _CACHED_AT = time.monotonic()
    return list(items)


def _extract_search_tokens(query: str) -> list[str]:
    stop = {
        "ich", "brauche", "einen", "ein", "eine", "button", "knopf", "taste", "um",
        "zu", "starten", "öffnen", "oeffnen", "open", "launch", "start", "bitte",
        "füge", "fuege", "hinzu", "erstelle", "mach", "mache", "mir", "für", "fuer",
        "mit", "als", "bild", "icon", "app", "programm", "spiel", "game", "und",
        "cactus", "caktus", "needle", "hey", "neuen", "neu", "auf", "der", "die", "das",
        "auch", "damit", "er", "es", "man", "kann", "soll", "will", "möchte", "moechte",
    }
    words = re.findall(r"[a-zA-Z0-9äöüÄÖÜß]+", query.lower())
    tokens = [ALIASES.get(w, w) for w in words if w not in stop and len(w) >= 2]
    return tokens


def find_installed_apps(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Search installed Windows apps/games matching free-text query."""
    apps = discover_installed_apps()
    q_low = (query or "").strip().lower()
    if not q_low:
        return apps[:limit]

    tokens = _extract_search_tokens(q_low)
    if not tokens:
        tokens = [w for w in re.findall(r"[a-zA-Z0-9äöüÄÖÜß]+", q_low) if len(w) >= 2]
    if not tokens:
        return []

    scored: list[tuple[int, dict[str, Any]]] = []
    source_bonus = {"Epic Games": 18, "Steam": 16, "Startmenü": 10, "Shortcut": 10, "Windows": 8, "Registry": 4}
    for app in apps:
        name_low = app["name"].lower()
        val_low = app["action_value"].lower()
        score = 0
        for tok in tokens:
            if name_low == tok:
                score += 120
            elif name_low.startswith(tok):
                score += 85
            elif tok in name_low:
                score += 65
            elif tok in val_low:
                score += 35
        if score > 0:
            score += source_bonus.get(app["source"], 0)
            if app.get("icon_path"):
                score += 10
            scored.append((score, app))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["name"].lower()))
    seen_names: set[str] = set()
    results: list[dict[str, Any]] = []
    for score, app in scored:
        nk = app["name"].lower()
        # Keep up to one per unique launch target + preserve high-value alternative
        target_key = f"{nk}::{app['action_value'].lower()}"
        if target_key in seen_names:
            continue
        seen_names.add(target_key)
        copy = dict(app)
        copy["score"] = score
        results.append(copy)
        if len(results) >= limit:
            break
    return results
