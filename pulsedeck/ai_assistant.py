"""Local AI button generator powered by Cactus Needle 3, Discord/App inspection, and Setup Guides."""

from __future__ import annotations

import os
import re
from typing import Any

from pulsedeck.app_finder import find_discord_keybind, find_installed_apps
from pulsedeck.app_icons import extract_button_icon_png

os.environ.setdefault("CACTUS_TELEMETRY", "0")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

COLOR_MAP = {
    "rot": "#e11d48",
    "red": "#e11d48",
    "blau": "#2563eb",
    "blue": "#2563eb",
    "grün": "#059669",
    "gruen": "#059669",
    "green": "#059669",
    "lila": "#7c3aed",
    "violett": "#7c3aed",
    "purple": "#7c3aed",
    "orange": "#ea580c",
    "gelb": "#ca8a04",
    "yellow": "#ca8a04",
    "türkis": "#0d9488",
    "teal": "#0d9488",
    "cyan": "#0284c7",
    "grau": "#334155",
    "gray": "#334155",
}

PRESET_RULES: list[tuple[tuple[str, ...], dict[str, str]]] = [
    (("webcam", "kamera", "camera", "cam"), {"label": "Webcam", "subtitle": "PC Cam App", "icon": "📹", "color": "#e11d48", "action_type": "webcam", "action_value": "open"}),
    (("mikrofon", "mic", "mikro"), {"label": "Mic Mute", "subtitle": "Stummschalten", "icon": "🎙️", "color": "#2563eb", "action_type": "hotkey", "action_value": "ctrl+shift+m"}),
    (("deafen", "taub", "kopfhörer"), {"label": "Deafen", "subtitle": "Discord", "icon": "🎧", "color": "#4f46e5", "action_type": "hotkey", "action_value": "ctrl+shift+d"}),
    (("aufnahme", "record", "rec", "obs"), {"label": "Aufnahme", "subtitle": "OBS Record", "icon": "⏺️", "color": "#b91c1c", "action_type": "hotkey", "action_value": "f9"}),
    (("stream", "live"), {"label": "Live Stream", "subtitle": "OBS Stream", "icon": "📡", "color": "#9333ea", "action_type": "hotkey", "action_value": "f10"}),
    (("screenshot", "bildschirmfoto", "snip"), {"label": "Screenshot", "subtitle": "Snipping", "icon": "📸", "color": "#7c3aed", "action_type": "hotkey", "action_value": "win+shift+s"}),
    (("play", "pause", "wiedergabe", "musik"), {"label": "Play / Pause", "subtitle": "Medien", "icon": "⏯️", "color": "#059669", "action_type": "media", "action_value": "playpause"}),
    (("nächster", "weiter", "skip", "next"), {"label": "Nächster", "subtitle": "Track +", "icon": "⏭️", "color": "#0d9488", "action_type": "media", "action_value": "nexttrack"}),
    (("vorheriger", "zurück", "prev"), {"label": "Zurück", "subtitle": "Track -", "icon": "⏮️", "color": "#0d9488", "action_type": "media", "action_value": "prevtrack"}),
    (("stumm", "mute", "ton aus", "muten"), {"label": "Ton Aus", "subtitle": "Master Mute", "icon": "🔇", "color": "#dc2626", "action_type": "media", "action_value": "volumemute"}),
    (("lauter", "volume up", "vol+"), {"label": "Lauter", "subtitle": "Audio +", "icon": "🔊", "color": "#334155", "action_type": "media", "action_value": "volumeup"}),
    (("leiser", "volume down", "vol-"), {"label": "Leiser", "subtitle": "Audio -", "icon": "🔉", "color": "#334155", "action_type": "media", "action_value": "volumedown"}),
    (("youtube",), {"label": "YouTube", "subtitle": "Browser", "icon": "📺", "color": "#e11d48", "action_type": "url", "action_value": "https://www.youtube.com"}),
    (("twitch",), {"label": "Twitch", "subtitle": "Stream", "icon": "🎮", "color": "#7c3aed", "action_type": "url", "action_value": "https://www.twitch.tv"}),
    (("discord",), {"label": "Discord", "subtitle": "App öffnen", "icon": "💬", "color": "#4f46e5", "action_type": "app", "action_value": "discord.exe"}),
    (("spotify",), {"label": "Spotify", "subtitle": "Musik", "icon": "🎵", "color": "#059669", "action_type": "app", "action_value": "spotify.exe"}),
    (("desktop", "minimieren"), {"label": "Desktop", "subtitle": "Minimieren", "icon": "🖥️", "color": "#1e293b", "action_type": "hotkey", "action_value": "win+d"}),
    (("sperren", "lock"), {"label": "PC Sperren", "subtitle": "Lock", "icon": "🔒", "color": "#b45309", "action_type": "command", "action_value": "rundll32.exe user32.dll,LockWorkStation"}),
]


def is_cactus_available() -> bool:
    """Return True if cactus-compute package is importable."""
    try:
        import cactus  # noqa: F401
        return True
    except ImportError:
        return False


def _strip_wake_phrases(prompt: str) -> str:
    txt = (prompt or "").strip()
    txt = re.sub(r"^(?:hey\s+|hi\s+|ok\s+)?(?:cactus|caktus|needle(?:\s*3)?)\s*[,:\-]?\s*", "", txt, flags=re.IGNORECASE)
    return txt.strip()


def _detect_color(prompt: str, default: str = "#2563eb") -> str:
    hex_m = re.search(r"#[0-9a-fA-F]{6}", prompt)
    if hex_m:
        return hex_m.group(0).lower()
    low = prompt.lower()
    for word, hex_col in COLOR_MAP.items():
        if re.search(rf"\b{re.escape(word)}\w*", low):
            return hex_col
    return default


def _detect_hotkey(prompt: str) -> str | None:
    m = re.search(
        r"\b((?:(?:ctrl|strg|alt|shift|win)\s*\+\s*)+(?:[a-z0-9]|f\d{1,2}|esc|escape|tab|space))\b",
        prompt,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).lower().replace("strg", "ctrl").replace(" ", "")
    f_m = re.search(r"\b(f(?:1[0-2]|[1-9]))\b", prompt, re.IGNORECASE)
    if f_m:
        return f_m.group(1).lower()
    return None


def _detect_url(prompt: str) -> str | None:
    m = re.search(r"(https?://\S+)", prompt, re.IGNORECASE)
    return m.group(1).rstrip(".,)") if m else None


def _detect_volume(prompt: str) -> int | None:
    m = re.search(r"(?:lautst[äa]rke|volume|vol)\D{0,15}(\d{1,3})\s*%?", prompt, re.IGNORECASE)
    if m:
        return max(0, min(100, int(m.group(1))))
    return None


def _looks_like_control_intent(low: str) -> bool:
    control_words = (
        "webcam", "kamera", "camera", "mikro", "mic", "deafen", "stumm", "mute", "muten",
        "lauter", "leiser", "volume", "play", "pause", "nächster", "vorheriger",
        "screenshot", "snip", "aufnahme", "record", "sperren", "lock", "desktop",
        "hotkey", "tastenkürzel",
    )
    return any(w in low for w in control_words)


def _run_needle3_call(prompt: str) -> dict[str, Any]:
    """Query Cactus Needle 3 locally for structured button parameters."""
    import cactus

    def create_button(
        label: str,
        action_type: str,
        action_value: str,
        color: str = "#2563eb",
        icon: str = "⚡",
    ) -> dict[str, str]:
        """Create a PulseDeck button. action_type must be hotkey, media, volume_set, app, url, command, text, or webcam."""
        return {
            "label": label,
            "action_type": action_type,
            "action_value": action_value,
            "color": color,
            "icon": icon,
        }

    with cactus.Needle(tools=[create_button], auto_date=False) as needle:
        res = needle.complete(prompt)

    calls = res.get("function_calls") or res.get("suppressed_calls") or []
    args = calls[0].get("arguments", {}) if calls else {}
    return {
        "used_needle3": True,
        "confidence": res.get("confidence", 0.0),
        "decode_tps": res.get("decode_tps", 0.0),
        "peak_ram_mb": res.get("peak_ram_mb", 0.0),
        "raw_args": args,
    }


def _build_candidates(app_matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for app in app_matches:
        candidates.append(
            {
                "label": app["name"][:24],
                "subtitle": app.get("subtitle") or app.get("source", "App"),
                "icon": app.get("emoji", "📦"),
                "icon_path": app.get("icon_path", ""),
                "color": app.get("color", "#2563eb"),
                "action_type": app.get("action_type", "app"),
                "action_value": app.get("action_value", ""),
                "source": app.get("source", "App"),
                "has_exe_icon": bool(extract_button_icon_png(app)),
            }
        )
        if app.get("alt_value") and app["alt_value"] != app.get("action_value"):
            candidates.append(
                {
                    "label": app["name"][:24],
                    "subtitle": "Direkt-EXE",
                    "icon": app.get("emoji", "🎮"),
                    "icon_path": app.get("icon_path") or app["alt_value"],
                    "color": app.get("color", "#2563eb"),
                    "action_type": "app",
                    "action_value": app["alt_value"],
                    "source": f"{app.get('source', 'App')} (Direkt-EXE)",
                    "has_exe_icon": bool(extract_button_icon_png({"action_type": "app", "icon_path": app["alt_value"]})),
                }
            )
    return candidates


def _discord_hotkey_suggestion(low: str) -> tuple[dict[str, Any], dict[str, Any]]:
    is_deafen = any(w in low for w in ("deafen", "taub", "sound aus", "kopfhörer"))
    kind = "deafen" if is_deafen else "mute"
    dk = find_discord_keybind(kind)
    default_combo = "ctrl+shift+d" if is_deafen else "ctrl+shift+m"
    combo = dk.get("combo") or default_combo

    btn = {
        "label": "Discord Deafen" if is_deafen else "Discord Mute",
        "subtitle": f"Hotkey ({combo.upper()})",
        "icon": "🎧" if is_deafen else "🎙️",
        "icon_path": "",
        "color": "#4f46e5" if is_deafen else "#2563eb",
        "action_type": "hotkey",
        "action_value": combo,
    }

    if dk.get("found_keybind"):
        guide = {
            "found": True,
            "title": "Discord-Tastenkürzel automatisch gefunden!",
            "steps": [
                f"In deiner Discord-Konfiguration wurde „{combo.upper()}“ automatisch ausgelesen.",
                "Du kannst den Button jetzt direkt speichern oder vorher testen.",
            ],
        }
    else:
        action_name = "Audio-Ausgabe stummschalten (Toggle Deafen)" if is_deafen else "Stummschaltung umschalten (Toggle Mute)"
        status_note = (
            "Discord ist auf diesem PC installiert, aber es ist noch kein globales Tastenkürzel in Discord gespeichert."
            if dk.get("installed")
            else "Discord wurde noch nicht installiert oder die Konfigurationsdatei wurde noch nicht angelegt."
        )
        guide = {
            "found": False,
            "title": f"So stellst du „Discord {'Deafen' if is_deafen else 'Mute'}“ richtig ein:",
            "steps": [
                status_note,
                "1. Öffne Discord → unten links auf ⚙ Benutzereinstellungen → Tastenkürzel.",
                f"2. Klicke auf „Tastenkürzel hinzufügen“ → Aktion: „{action_name}“.",
                f"3. Drücke als Tastenkombination z. B. {default_combo.upper()} (genau wie im Vorschlag eingetragen!).",
                "4. Speichere danach diesen PulseDeck-Button — ab sofort mutest du Discord per Handy-Tap.",
            ],
        }
    return btn, guide


def suggest_button_from_prompt(prompt: str, use_needle3: bool = True) -> dict[str, Any]:
    """Generate an editable button suggestion, PC app/keybind search, and setup guide BEFORE saving."""
    text = _strip_wake_phrases(prompt)
    if not text:
        raise ValueError("Bitte beschreibe den gewünschten Button.")

    needle_meta: dict[str, Any] = {"used_needle3": False}
    if use_needle3 and is_cactus_available():
        try:
            needle_meta = _run_needle3_call(text)
        except Exception as exc:
            needle_meta = {"used_needle3": False, "error": str(exc)}

    low = text.lower()
    guide: dict[str, Any] | None = None
    button: dict[str, Any] = {
        "label": "Aktion",
        "subtitle": "Neu",
        "icon": "⚡",
        "icon_path": "",
        "color": "#2563eb",
        "action_type": "hotkey",
        "action_value": "",
    }

    url = _detect_url(text)
    vol = _detect_volume(text)
    hotkey = _detect_hotkey(text)

    # Smart Discord Mute / Deafen inspection (checks real Discord settings.json + explains how to bind if missing!)
    if "discord" in low and any(w in low for w in ("mute", "muten", "stumm", "mikro", "mic", "deafen", "taub")):
        dc_btn, guide = _discord_hotkey_suggestion(low)
        button.update(dc_btn)
        candidates: list[dict[str, Any]] = []
        needle_meta["discovered_app"] = "Discord Einstellungen"
        button["has_exe_icon"] = False
        explicit_color = _detect_color(text, default="")
        if explicit_color:
            button["color"] = explicit_color
        return {"button": button, "candidates": candidates, "guide": guide, "meta": needle_meta}

    # Spotify volume / mute quick rules
    if "spotify" in low and (vol is not None or any(w in low for w in ("lautstärke", "volume", "vol", "leiser", "lauter", "stumm", "mute", "pause", "play"))):
        if vol is not None:
            button.update({"label": f"Spotify {vol}%", "subtitle": "Spotify Lautstärke", "icon": "🎵", "color": "#059669", "action_type": "spotify_volume", "action_value": str(vol)})
        elif "leiser" in low:
            button.update({"label": "Spotify Leiser", "subtitle": "Musik 35%", "icon": "🔉", "color": "#059669", "action_type": "spotify_volume", "action_value": "35"})
        elif "lauter" in low:
            button.update({"label": "Spotify Lauter", "subtitle": "Musik 85%", "icon": "🔊", "color": "#059669", "action_type": "spotify_volume", "action_value": "85"})
        elif any(w in low for w in ("stumm", "mute")):
            button.update({"label": "Spotify Mute", "subtitle": "Stumm / An", "icon": "🔇", "color": "#dc2626", "action_type": "spotify_mute", "action_value": "toggle"})
        else:
            button.update({"label": "Spotify Play", "subtitle": "Play / Pause", "icon": "⏯️", "color": "#059669", "action_type": "media", "action_value": "playpause"})
        return {"button": button, "candidates": [], "guide": None, "meta": needle_meta}

    needle_label = str(needle_meta.get("raw_args", {}).get("label") or "").strip()
    search_query = text if not needle_label or needle_label.lower() in low else f"{text} {needle_label}"
    app_matches: list[dict[str, Any]] = []
    if not url and vol is None and not hotkey and not _looks_like_control_intent(low):
        app_matches = find_installed_apps(search_query, limit=6)
        if not app_matches and needle_label:
            app_matches = find_installed_apps(needle_label, limit=6)
    elif any(w in low for w in ("discord", "spotify", "obs")):
        app_matches = find_installed_apps(text, limit=4)

    candidates = _build_candidates(app_matches)

    matched_preset = False
    for keywords, preset in PRESET_RULES:
        if any(kw in low for kw in keywords):
            button.update(preset)
            matched_preset = True
            break

    if url:
        button.update({"action_type": "url", "action_value": url, "icon": "🌐", "subtitle": "Web"})
        if not matched_preset:
            host = url.split("//", 1)[-1].split("/")[0].replace("www.", "")
            button["label"] = host.split(".")[0].capitalize() or "Link"
    elif vol is not None:
        button.update({"label": f"Ton {vol}%", "subtitle": "Lautstärke", "icon": "🔊", "action_type": "volume_set", "action_value": str(vol)})
    elif hotkey:
        button["action_type"] = "hotkey"
        button["action_value"] = hotkey
        if not matched_preset:
            button["label"] = hotkey.upper()
            button["subtitle"] = "Hotkey"
    elif candidates and (not matched_preset or candidates[0]["action_type"] == "app"):
        best = candidates[0]
        button.update(
            {
                "label": best["label"],
                "subtitle": best["subtitle"],
                "icon": best["icon"],
                "icon_path": best.get("icon_path", ""),
                "color": best["color"],
                "action_type": best["action_type"],
                "action_value": best["action_value"],
            }
        )
        needle_meta["discovered_app"] = best["source"]
    elif not matched_preset:
        raw = needle_meta.get("raw_args") or {}
        valid_types = {"hotkey", "media", "volume_set", "app", "url", "command", "text", "webcam", "page", "spotify_volume", "spotify_mute"}
        atype = str(raw.get("action_type", "")).lower().strip()
        if atype in valid_types:
            button["action_type"] = atype
        if raw.get("label"):
            button["label"] = str(raw["label"])[:20]
        if raw.get("action_value") and raw.get("action_value") not in ("starten", "open", "oeffnen"):
            button["action_value"] = str(raw["action_value"])
        if raw.get("icon"):
            button["icon"] = str(raw["icon"])[:4]

        # When neither local app nor preset matched cleanly, give actionable guidance!
        if not button.get("action_value"):
            guide = {
                "found": False,
                "title": "Nicht automatisch gefunden — so stellst du diesen Button ein:",
                "steps": [
                    f"Cactus hat Epic Games, Steam, Startmenü, Registry und Windows-Tools nach „{text}“ durchsucht, aber kein passendes Programm/Kürzel gefunden.",
                    "1. Für ein Programm: Aktionstyp „Programm starten“ wählen und rechts über „Datei…“ die .exe / Verknüpfung auswählen.",
                    "2. Für eine App-Funktion (z. B. OBS/Discord-Shortcut): Aktionstyp „Tastenkürzel“ wählen und zuerst in der jeweiligen App ein Hotkey festlegen.",
                    "3. Für eine Webseite: Aktionstyp „URL öffnen“ wählen und https://... eintragen.",
                ],
            }

    explicit_color = _detect_color(text, default="")
    if explicit_color:
        button["color"] = explicit_color
    elif not matched_preset and not candidates and needle_meta.get("raw_args", {}).get("color"):
        c_raw = str(needle_meta["raw_args"]["color"]).lower()
        button["color"] = _detect_color(c_raw, default=button["color"])

    button["has_exe_icon"] = bool(extract_button_icon_png(button))
    return {
        "button": button,
        "candidates": candidates,
        "guide": guide,
        "meta": needle_meta,
    }
