"""Configuration management for PulseDeck."""

from __future__ import annotations

import copy
import json
import secrets
import sys
import uuid
from pathlib import Path
from typing import Any

if getattr(sys, "frozen", False):
    BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    PROJECT_ROOT = Path(sys.executable).resolve().parent
    DATA_ROOT = Path.home() / ".pulsedeck"
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
    BUNDLE_ROOT = PROJECT_ROOT
    DATA_ROOT = PROJECT_ROOT

DEFAULT_CONFIG_PATH = DATA_ROOT / "config" / "pulsedeck_config.json"


def default_webcam_settings() -> dict[str, Any]:
    """Return default camera and image processing settings."""
    return {
        "facing": "environment",
        "resolution": "720p",
        "fps": 30,
        "zoom": 1.0,
        "torch": False,
        "mirror": False,
        "flip": False,
        "rotate": 0,
        "brightness": 1.0,
        "contrast": 1.0,
        "saturation": 1.0,
        "paused": False,
    }


def default_preferences() -> dict[str, Any]:
    """Return customizable appearance & automation preferences for PC Studio and Android/PWA."""
    return {
        "theme_mode": "dark",          # "dark" | "oled" | "midnight" | "cyber" | "emerald"
        "accent_color": "#2dd4bf",
        "card_style": "glass",         # "glass" | "solid" | "neon"
        "device_layout": "auto",       # "auto" | "phone" | "tablet"
        "compact_mode": False,
        "show_clock": True,
        "show_gauges": True,
        "show_spotify_widget": True,
        "show_lyrics": True,
        "show_quick_deck": True,
        "haptic_feedback": True,
        "keep_screen_on": True,
        "spotify_auto_mute": True,
        "game_hud_auto_page": True,
        "notify_on_task_done": True,
        "github_repo": "pulsedeck/PulseDeck",
        "auto_update_check": True,
    }


def _btn(
    btn_id: str,
    row: int,
    col: int,
    label: str,
    icon: str,
    color: str,
    action_type: str,
    action_value: str,
    subtitle: str = "",
) -> dict[str, Any]:
    return {
        "id": btn_id,
        "row": row,
        "col": col,
        "label": label,
        "subtitle": subtitle,
        "icon": icon,
        "color": color,
        "action_type": action_type,
        "action_value": action_value,
    }


def default_pages() -> list[dict[str, Any]]:
    """Create default Steam Deck / Stream Deck style button pages."""
    return [
        {
            "id": "stream",
            "name": "Stream & Deck",
            "rows": 3,
            "cols": 4,
            "buttons": [
                _btn("btn_webcam", 0, 0, "Webcam", "📹", "#e11d48", "webcam", "open", "PC Cam App"),
                _btn("btn_mic_mute", 0, 1, "Mic Mute", "🎙️", "#2563eb", "hotkey", "ctrl+shift+m", "Discord / OBS"),
                _btn("btn_playpause", 0, 2, "Play / Pause", "⏯️", "#059669", "media", "playpause", "Medien"),
                _btn("btn_snip", 0, 3, "Screenshot", "📸", "#7c3aed", "hotkey", "win+shift+s", "Snipping"),
                _btn("btn_voldown", 1, 0, "Leiser", "🔉", "#334155", "media", "volumedown", "Audio -"),
                _btn("btn_volup", 1, 1, "Lauter", "🔊", "#334155", "media", "volumeup", "Audio +"),
                _btn("btn_mute", 1, 2, "Ton Aus", "🔇", "#dc2626", "media", "volumemute", "Master Mute"),
                _btn("btn_next", 1, 3, "Nächster", "⏭️", "#0d9488", "media", "nexttrack", "Track +"),
                _btn("btn_obs_rec", 2, 0, "Aufnahme", "⏺️", "#b91c1c", "hotkey", "f9", "OBS Record"),
                _btn("btn_obs_stream", 2, 1, "Live Stream", "📡", "#9333ea", "hotkey", "f10", "OBS Stream"),
                _btn("btn_scene_next", 2, 2, "Deafen", "🎧", "#4f46e5", "hotkey", "ctrl+shift+d", "Discord"),
                _btn("btn_desktop", 2, 3, "Desktop", "🖥️", "#1e293b", "hotkey", "win+d", "Minimieren"),
            ],
        },
        {
            "id": "apps",
            "name": "Apps & System",
            "rows": 3,
            "cols": 4,
            "buttons": [
                _btn("btn_browser", 0, 0, "Browser", "🌐", "#0284c7", "url", "https://www.google.com", "Web öffnen"),
                _btn("btn_taskmgr", 0, 1, "Task-Mgr", "📊", "#0f766e", "hotkey", "ctrl+shift+esc", "Leistung"),
                _btn("btn_terminal", 0, 2, "PowerShell", "💻", "#1d4ed8", "app", "powershell.exe", "Terminal"),
                _btn("btn_explorer", 0, 3, "Explorer", "📁", "#ca8a04", "app", "explorer.exe", "Dateien"),
                _btn("btn_calc", 1, 0, "Rechner", "🧮", "#475569", "app", "calc.exe", "Windows"),
                _btn("btn_clip", 1, 1, "Zwischenabl.", "📋", "#6d28d9", "hotkey", "win+v", "Verlauf"),
                _btn("btn_prev", 1, 2, "Zurück", "⏮️", "#0d9488", "media", "prevtrack", "Track -"),
                _btn("btn_alttab", 1, 3, "Fenster", "🪟", "#3b82f6", "hotkey", "alt+tab", "Wechseln"),
                _btn("btn_lock", 2, 0, "PC Sperren", "🔒", "#b45309", "command", "rundll32.exe user32.dll,LockWorkStation", "Lock"),
                _btn("btn_webcam2", 2, 1, "Webcam", "📹", "#e11d48", "webcam", "open", "PC Cam App"),
                _btn("btn_page1", 2, 2, "Deck 1", "⬅️", "#334155", "page", "stream", "Stream & Deck"),
                _btn("btn_close", 2, 3, "Schließen", "❌", "#991b1b", "hotkey", "alt+f4", "Aktives Fenster"),
            ],
        },
    ]


def default_config() -> dict[str, Any]:
    """Build a fresh default PulseDeck configuration."""
    return {
        "app_name": "PulseDeck",
        "https_port": 8443,
        "http_port": 8444,
        "webcam_ipc_port": 8445,
        "require_token": False,
        "pair_token": secrets.token_urlsafe(6),
        "preferred_ip": "",
        "auto_open_webcam_app": True,
        "webcam": default_webcam_settings(),
        "preferences": default_preferences(),
        "pages": default_pages(),
    }


class ConfigManager:
    """Thread-safe JSON config store for PulseDeck."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_CONFIG_PATH
        self._data = default_config()
        self.load()

    @property
    def data(self) -> dict[str, Any]:
        """Return a deep copy of current configuration."""
        return copy.deepcopy(self._data)

    def load(self) -> dict[str, Any]:
        """Load configuration from disk or initialize defaults."""
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                merged = default_config()
                merged.update({k: v for k, v in loaded.items() if k not in ("webcam", "preferences")})
                if isinstance(loaded.get("webcam"), dict):
                    merged["webcam"].update(loaded["webcam"])
                if isinstance(loaded.get("preferences"), dict):
                    merged["preferences"].update(loaded["preferences"])
                if isinstance(loaded.get("pages"), list) and loaded["pages"]:
                    merged["pages"] = loaded["pages"]
                self._data = merged
            except (OSError, json.JSONDecodeError):
                self._data = default_config()
        else:
            self.save()
        return self.data

    def save(self) -> None:
        """Persist configuration atomically to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp_path.replace(self.path)

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Merge top-level configuration fields and save."""
        for key, value in patch.items():
            if key == "webcam" and isinstance(value, dict):
                self._data.setdefault("webcam", default_webcam_settings()).update(value)
            elif key == "preferences" and isinstance(value, dict):
                self._data.setdefault("preferences", default_preferences()).update(value)
            else:
                self._data[key] = value
        self.save()
        return self.data

    def update_preferences(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Update synced UI/behavior preferences and persist."""
        self._data.setdefault("preferences", default_preferences()).update(patch)
        self.save()
        return copy.deepcopy(self._data["preferences"])

    def update_webcam(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Update webcam settings and persist."""
        self._data.setdefault("webcam", default_webcam_settings()).update(patch)
        self.save()
        return copy.deepcopy(self._data["webcam"])

    def set_pages(self, pages: list[dict[str, Any]]) -> dict[str, Any]:
        """Replace deck pages and persist."""
        self._data["pages"] = copy.deepcopy(pages)
        self.save()
        return self.data

    def find_button(self, button_id: str) -> dict[str, Any] | None:
        """Find a button across all pages by ID."""
        for page in self._data.get("pages", []):
            for btn in page.get("buttons", []):
                if btn.get("id") == button_id:
                    return copy.deepcopy(btn)
        return None

    def add_or_update_button(
        self,
        button: dict[str, Any],
        page_id: str | None = None,
        row: int | None = None,
        col: int | None = None,
    ) -> dict[str, Any]:
        """Save a button and auto-create 'Seite 2' (+ navigation button) when target page is full."""
        pages = self._data.get("pages", [])
        if not pages:
            pages = default_pages()
            self._data["pages"] = pages

        res = add_button_with_auto_pagination(
            pages, button=button, target_page_id=page_id, row=row, col=col
        )
        self.save()
        return res


def _next_auto_page_number(pages: list[dict[str, Any]]) -> int:
    used = {str(p.get("name", "")).strip().lower() for p in pages}
    n = 2
    while f"seite {n}" in used:
        n += 1
    return n


def add_button_with_auto_pagination(
    pages: list[dict[str, Any]],
    button: dict[str, Any],
    target_page_id: str | None = None,
    row: int | None = None,
    col: int | None = None,
) -> dict[str, Any]:
    """Place button into target page, or auto-create 'Seite N' + link button if full."""
    page_by_id = {str(p.get("id")): p for p in pages}
    cur = page_by_id.get(str(target_page_id or ""), pages[0])

    def _clean_btn(src: dict[str, Any], r: int, c: int, fallback_id: str | None = None) -> dict[str, Any]:
        return {
            "id": str(src.get("id") or fallback_id or f"btn_{uuid.uuid4().hex[:8]}"),
            "row": r,
            "col": c,
            "label": str(src.get("label") or "Button").strip()[:24],
            "subtitle": str(src.get("subtitle") or "").strip()[:32],
            "icon": str(src.get("icon") or "⚡").strip()[:6],
            "icon_path": str(src.get("icon_path") or "").strip(),
            "color": str(src.get("color") or "#2563eb").strip(),
            "action_type": str(src.get("action_type") or "hotkey").strip().lower(),
            "action_value": str(src.get("action_value") or "").strip(),
        }

    # Explicit slot override when row & col provided
    if row is not None and col is not None:
        rows = max(1, int(cur.get("rows", 3)))
        cols = max(1, int(cur.get("cols", 4)))
        r = max(0, min(rows - 1, int(row)))
        c = max(0, min(cols - 1, int(col)))
        btns = list(cur.get("buttons", []))
        existing = next((b for b in btns if int(b.get("row", -1)) == r and int(b.get("col", -1)) == c), None)
        saved = _clean_btn(button, r, c, existing.get("id") if existing else None)
        cur["buttons"] = [b for b in btns if not (int(b.get("row", -1)) == r and int(b.get("col", -1)) == c)] + [saved]
        return {"button": saved, "page_id": cur["id"], "created_page": None}

    created_page: dict[str, Any] | None = None
    visited: set[str] = set()

    while True:
        visited.add(str(cur.get("id")))
        rows = max(1, int(cur.get("rows", 3)))
        cols = max(1, int(cur.get("cols", 4)))
        btns = list(cur.get("buttons", []))
        occupied = {(int(b.get("row", -1)), int(b.get("col", -1))) for b in btns}

        free = next(((r, c) for r in range(rows) for c in range(cols) if (r, c) not in occupied), None)
        if free is not None:
            saved = _clean_btn(button, free[0], free[1])
            btns.append(saved)
            cur["buttons"] = btns
            return {"button": saved, "page_id": cur["id"], "created_page": created_page}

        # Page is full -> follow existing next overflow page if linked, else create Seite 2 / N
        next_pid = str(cur.get("next_page_id") or "")
        if not next_pid or next_pid not in page_by_id:
            for b in btns:
                if b.get("action_type") == "page":
                    cand_id = str(b.get("action_value") or "")
                    cand = page_by_id.get(cand_id)
                    if cand and cand_id not in visited and cand.get("parent_page_id") == cur.get("id"):
                        next_pid = cand_id
                        break

        if next_pid and next_pid in page_by_id and next_pid not in visited:
            cur = page_by_id[next_pid]
            continue

        # Create a brand new overflow page ("Seite 2", "Seite 3", ...)
        page_num = _next_auto_page_number(pages)
        new_name = f"Seite {page_num}"
        new_id = f"page_{page_num}_{uuid.uuid4().hex[:4]}"
        new_page: dict[str, Any] = {
            "id": new_id,
            "name": new_name,
            "rows": rows,
            "cols": cols,
            "parent_page_id": cur["id"],
            "buttons": [],
        }

        # Keep last slot (rows-1, cols-1) on full page for the "Seite 2" link button;
        # move any non-page button that occupied that corner to slot (0, 0) on the new page!
        nav_r, nav_c = rows - 1, cols - 1
        displaced = next((b for b in btns if int(b.get("row", -1)) == nav_r and int(b.get("col", -1)) == nav_c), None)
        cur_btns = [b for b in btns if not (int(b.get("row", -1)) == nav_r and int(b.get("col", -1)) == nav_c)]
        cur_btns.append(
            {
                "id": f"btn_next_{new_id}",
                "row": nav_r,
                "col": nav_c,
                "label": new_name,
                "subtitle": "Nächste Seite",
                "icon": "➡️",
                "icon_path": "",
                "color": "#0f766e",
                "action_type": "page",
                "action_value": new_id,
            }
        )
        cur["buttons"] = cur_btns
        cur["next_page_id"] = new_id

        new_btns: list[dict[str, Any]] = []
        if displaced and not (displaced.get("action_type") == "page" and displaced.get("action_value") == new_id):
            moved = dict(displaced)
            moved["row"] = 0
            moved["col"] = 0
            new_btns.append(moved)

        if rows * cols > 1:
            new_btns.append(
                {
                    "id": f"btn_prev_{cur['id']}_{new_id}",
                    "row": nav_r,
                    "col": nav_c,
                    "label": str(cur.get("name") or "Zurück")[:18],
                    "subtitle": "Zurück",
                    "icon": "⬅️",
                    "icon_path": "",
                    "color": "#334155",
                    "action_type": "page",
                    "action_value": cur["id"],
                }
            )
        new_page["buttons"] = new_btns

        cur_idx = pages.index(cur)
        pages.insert(cur_idx + 1, new_page)
        page_by_id[new_id] = new_page
        created_page = new_page
        cur = new_page


def rebalance_page_overflow(pages: list[dict[str, Any]], page_id: str) -> list[dict[str, Any]]:
    """Move any out-of-bounds buttons (e.g. after shrinking grid rows/cols) to overflow Seite 2."""
    target = next((p for p in pages if p.get("id") == page_id), None)
    if not target:
        return pages
    rows = max(1, int(target.get("rows", 3)))
    cols = max(1, int(target.get("cols", 4)))
    kept: list[dict[str, Any]] = []
    overflow: list[dict[str, Any]] = []
    for b in target.get("buttons", []):
        r, c = int(b.get("row", 0)), int(b.get("col", 0))
        if 0 <= r < rows and 0 <= c < cols:
            kept.append(b)
        else:
            overflow.append(b)
    if overflow:
        target["buttons"] = kept
        for extra in overflow:
            add_button_with_auto_pagination(pages, extra, target_page_id=page_id)
    return pages
