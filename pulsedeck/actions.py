"""Windows desktop action execution for PulseDeck buttons."""

from __future__ import annotations

import os
import shlex
import subprocess
import webbrowser
from typing import Any, Callable

from pulsedeck.spotify_controller import set_spotify_mute, set_spotify_volume, toggle_spotify_mute

KEY_ALIASES = {
    "win": "winleft",
    "windows": "winleft",
    "meta": "winleft",
    "cmd": "winleft",
    "control": "ctrl",
    "esc": "escape",
    "del": "delete",
    "ret": "enter",
    "return": "enter",
    "prtsc": "printscreen",
    "print": "printscreen",
}

MEDIA_KEYS = {
    "playpause",
    "nexttrack",
    "prevtrack",
    "stop",
    "volumeup",
    "volumedown",
    "volumemute",
}


def normalize_hotkey(combo: str) -> list[str]:
    """Parse a '+'-separated hotkey combo string into pyautogui key names."""
    parts = [part.strip().lower() for part in combo.split("+") if part.strip()]
    return [KEY_ALIASES.get(part, part) for part in parts]


def set_system_volume(percent: int) -> bool:
    """Set Windows master volume (0-100) via pycaw."""
    try:
        from pycaw.pycaw import AudioUtilities

        scalar = max(0.0, min(1.0, percent / 100.0))
        device = AudioUtilities.GetSpeakers()
        device.EndpointVolume.SetMasterVolumeLevelScalar(scalar, None)
        return True
    except Exception:
        return False


def toggle_system_mute() -> bool:
    """Toggle Windows master mute state via pycaw."""
    try:
        from pycaw.pycaw import AudioUtilities

        device = AudioUtilities.GetSpeakers()
        ep = device.EndpointVolume
        ep.SetMute(0 if ep.GetMute() else 1, None)
        return True
    except Exception:
        return False


class ActionExecutor:
    """Executes configured button actions safely on the PC."""

    def __init__(self, on_webcam_trigger: Callable[[str], None] | None = None) -> None:
        self.on_webcam_trigger = on_webcam_trigger

    def execute(self, button: dict[str, Any]) -> dict[str, Any]:
        """Run the action associated with a button definition."""
        action_type = str(button.get("action_type", "")).strip().lower()
        value = str(button.get("action_value", "")).strip()

        if action_type == "hotkey":
            return self._run_hotkey(value)
        if action_type == "media":
            return self._run_media(value)
        if action_type == "volume_set":
            try:
                pct = int(float(value))
            except ValueError:
                return {"ok": False, "error": f"Ungültige Lautstärke: {value}"}
            ok = set_system_volume(pct)
            return {"ok": ok, "message": f"Lautstärke auf {pct}% gesetzt" if ok else "Audiofehler"}
        if action_type == "app":
            return self._run_app(value)
        if action_type == "url":
            return self._run_url(value)
        if action_type == "command":
            return self._run_command(value)
        if action_type == "text":
            return self._run_text(value)
        if action_type == "webcam":
            if self.on_webcam_trigger:
                self.on_webcam_trigger(value or "open")
            return {"ok": True, "message": "Webcam wird geöffnet", "open_webcam": True}
        if action_type == "page":
            return {"ok": True, "message": f"Wechsel zu Seite {value}", "switch_page": value}
        if action_type == "spotify_volume":
            try:
                pct = int(float(value))
            except ValueError:
                return {"ok": False, "error": f"Ungültige Spotify-Lautstärke: {value}"}
            ok = set_spotify_volume(pct)
            return {"ok": ok, "message": f"Spotify auf {pct}% gesetzt" if ok else "Spotify läuft nicht"}
        if action_type == "spotify_mute":
            if value in ("on", "true", "1"):
                ok = set_spotify_mute(True)
                return {"ok": ok, "message": "Spotify stummgeschaltet" if ok else "Spotify läuft nicht"}
            if value in ("off", "false", "0"):
                ok = set_spotify_mute(False)
                return {"ok": ok, "message": "Spotify Ton an" if ok else "Spotify läuft nicht"}
            res = toggle_spotify_mute()
            if res is None:
                return {"ok": False, "error": "Spotify läuft nicht"}
            return {"ok": True, "message": "Spotify stumm" if res else "Spotify aktiv"}

        return {"ok": False, "error": f"Unbekannter Aktionstyp: {action_type}"}

    def _run_hotkey(self, combo: str) -> dict[str, Any]:
        keys = normalize_hotkey(combo)
        if not keys:
            return {"ok": False, "error": "Leeres Tastenkürzel"}
        try:
            import pyautogui

            pyautogui.FAILSAFE = False
            pyautogui.hotkey(*keys)
            return {"ok": True, "message": f"Hotkey {' + '.join(keys)} ausgelöst"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _run_media(self, key: str) -> dict[str, Any]:
        normalized = key.lower().strip()
        if normalized == "volumemute" and toggle_system_mute():
            return {"ok": True, "message": "Ton stumm/aktiv umgeschaltet"}
        if normalized not in MEDIA_KEYS:
            return {"ok": False, "error": f"Unbekannte Medientaste: {key}"}
        try:
            import pyautogui

            pyautogui.FAILSAFE = False
            pyautogui.press(normalized)
            return {"ok": True, "message": f"Medientaste {normalized} gesendet"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _run_app(self, target: str) -> dict[str, Any]:
        if not target:
            return {"ok": False, "error": "Kein Programm angegeben"}
        try:
            low = target.lower()
            if "://" in target or low.endswith((".lnk", ".url")) or os.path.exists(target):
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                args = shlex.split(target, posix=False)
                subprocess.Popen(args, shell=False)
            return {"ok": True, "message": f"Gestartet: {target}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _run_url(self, url: str) -> dict[str, Any]:
        if not url:
            return {"ok": False, "error": "Keine URL angegeben"}
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        webbrowser.open(url)
        return {"ok": True, "message": f"URL geöffnet: {url}"}

    def _run_command(self, cmd: str) -> dict[str, Any]:
        if not cmd:
            return {"ok": False, "error": "Kein Befehl angegeben"}
        try:
            subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd])
            return {"ok": True, "message": f"Befehl gestartet: {cmd}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _run_text(self, text: str) -> dict[str, Any]:
        try:
            import pyautogui

            pyautogui.FAILSAFE = False
            pyautogui.write(text, interval=0.01)
            return {"ok": True, "message": "Text eingegeben"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
