"""PySide6 PC Studio 2.0 for PulseDeck: Modern Nav-Rail Glass UI, Game Optimizer, Spotify Control & Phone Customizer."""

from __future__ import annotations

import copy
import io
import os
import secrets
import sys
import threading
import uuid
import webbrowser
from typing import Any

import qrcode
from PySide6.QtCore import QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from pulsedeck.ai_assistant import is_cactus_available, suggest_button_from_prompt
from pulsedeck.app_icons import extract_button_icon_png
from pulsedeck.certs import get_lan_ips
from pulsedeck.config import (
    BUNDLE_ROOT,
    ConfigManager,
    add_button_with_auto_pagination,
    rebalance_page_overflow,
)
from pulsedeck.game_monitor import apply_game_setup_recommendations, get_hardware_profile
from pulsedeck.second_screen import (
    get_preferred_second_screen_info,
    launch_virtual_display_installer,
    open_windows_display_settings,
)
from pulsedeck.server import PulseDeckServer, ServerThread
from pulsedeck.spotify_controller import set_spotify_volume, toggle_spotify_mute
from pulsedeck.updater import (
    APP_VERSION,
    DEFAULT_GITHUB_REPO,
    check_github_release,
    download_and_launch_installer,
    run_pulse_uninstaller,
)
from pulsedeck.webcam_process import launch_or_focus_webcam_app

ASSETS_DIR = BUNDLE_ROOT / "assets"

ICON_PRESETS = [
    "📹", "🎙️", "⏯️", "📸", "🔊", "🔉", "🔇", "⏭️",
    "⏮️", "⏺️", "📡", "🎧", "🖥️", "🌐", "💻", "📁",
    "🎮", "🔥", "⚡", "📋", "🔒", "🪟", "❌", "⭐", "🎵",
]

COLOR_PRESETS = [
    "#e11d48", "#2563eb", "#059669", "#7c3aed",
    "#0d9488", "#ca8a04", "#dc2626", "#4f46e5",
    "#0284c7", "#9333ea", "#334155", "#1e293b",
]

ACCENT_CHOICES = [
    ("#2dd4bf", "Türkis"),
    ("#7c3aed", "Violett"),
    ("#38bdf8", "Blau"),
    ("#f43f5e", "Rose"),
    ("#10b981", "Spotify Grün"),
    ("#f59e0b", "Amber"),
]

ACTION_TYPES = [
    ("hotkey", "Tastenkürzel (Hotkey)"),
    ("app", "Programm / Spiel starten"),
    ("media", "Medien- / Lautstärketaste"),
    ("spotify_volume", "Spotify Lautstärke (%)"),
    ("spotify_mute", "Spotify Stummschaltung"),
    ("volume_set", "PC Lautstärke festsetzen (%)"),
    ("url", "Webseite / URL öffnen"),
    ("command", "PowerShell-Befehl"),
    ("text", "Text eingeben (Makro)"),
    ("webcam", "Webcam-App öffnen"),
    ("page", "Deck-Seite wechseln"),
]


def _hex_rgba(hex_color: str, alpha: float) -> str:
    c = QColor(hex_color)
    if not c.isValid():
        c = QColor("#334155")
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha:.2f})"


def _build_stylesheet(prefs: dict[str, Any]) -> str:
    theme = str(prefs.get("theme_mode", "dark"))
    accent = str(prefs.get("accent_color", "#2dd4bf"))
    if not QColor(accent).isValid():
        accent = "#2dd4bf"
    palette_themes = {
        "oled": ("#000000", "#05070a", "#0a0d12"),
        "midnight": ("#070d1d", "#0b1328", "#101933"),
        "cyber": ("#090414", "#120826", "#1a0c38"),
        "emerald": ("#04130f", "#061e17", "#0a2a21"),
    }
    bg_main, bg_rail, bg_card = palette_themes.get(theme, ("#06080b", "#0a0e15", "#0e141f"))
    pad = "5px 10px" if prefs.get("compact_mode") else "7px 14px"

    return f"""
QMainWindow, QWidget {{
    background-color: {bg_main};
    color: #eef2f6;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}}
QFrame#NavRail {{
    background-color: {bg_rail};
    border-right: 1px solid rgba(255, 255, 255, 0.08);
}}
QFrame#TopBar {{
    background-color: {bg_rail};
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}}
QFrame#Card {{
    background-color: {bg_card};
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 15px;
}}
QFrame#GuideBanner {{
    background-color: rgba(124, 58, 237, 0.14);
    border: 1px solid rgba(167, 139, 250, 0.45);
    border-radius: 12px;
}}
QLineEdit, QComboBox, QSpinBox, QListWidget {{
    background-color: {bg_main};
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 9px;
    padding: 6px 10px;
    color: #f8fafc;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border-color: {accent};
}}
QPushButton {{
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    padding: {pad};
    color: #eef2f6;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: rgba(255, 255, 255, 0.12);
    border-color: rgba(255, 255, 255, 0.25);
}}
QPushButton#NavBtn {{
    text-align: left;
    padding: 10px 14px;
    border-radius: 11px;
    border: 1px solid transparent;
    background-color: transparent;
    color: #94a3b8;
    font-size: 13.5px;
    font-weight: 600;
}}
QPushButton#NavBtn:hover {{
    background-color: rgba(255, 255, 255, 0.06);
    color: #f8fafc;
}}
QPushButton#NavBtn:checked {{
    background-color: {_hex_rgba(accent, 0.18)};
    border-color: {_hex_rgba(accent, 0.55)};
    color: #ffffff;
}}
QPushButton#Primary {{
    background-color: {_hex_rgba(accent, 0.85)};
    border-color: {accent};
    color: #041014;
    font-weight: 700;
}}
QPushButton#Primary:hover {{
    background-color: {accent};
}}
QPushButton#AiBtn {{
    background-color: #6d28d9;
    border-color: #a78bfa;
    color: #ffffff;
}}
QPushButton#AiBtn:hover {{
    background-color: #5b21b6;
}}
QPushButton#WebcamBtn {{
    background-color: #be123c;
    border-color: #fb7185;
    color: #ffffff;
}}
QPushButton#Danger {{
    background-color: #7f1d1d;
    border-color: #ef4444;
}}
QLabel#SectionTitle {{
    font-size: 15px;
    font-weight: 700;
    color: #f8fafc;
}}
QLabel#Muted {{
    color: #8a94a3;
    font-size: 12px;
}}
QLabel#AccentText {{
    color: {accent};
    font-weight: 700;
}}
"""


class ServerEventBridge(QObject):
    """Marshals background server events safely onto the Qt main thread."""

    event_received = Signal(dict)


class AiSuggestWorker(QThread):
    """Runs Cactus Needle 3 + Discord/App inspection off the UI thread."""

    finished_ok = Signal(dict)
    finished_err = Signal(str)

    def __init__(self, prompt: str) -> None:
        super().__init__()
        self.prompt = prompt

    def run(self) -> None:
        try:
            res = suggest_button_from_prompt(self.prompt, use_needle3=True)
            self.finished_ok.emit(res)
        except Exception as exc:
            self.finished_err.emit(str(exc))


def _load_app_icon() -> QIcon:
    for name in ("phonebox.ico", "pulsedeck.ico", "icon_512.png"):
        path = ASSETS_DIR / name
        if path.exists():
            return QIcon(str(path))
    return QIcon()


def _make_qr_pixmap(url: str, size: int = 192) -> QPixmap:
    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#06080b", back_color="#ffffff").convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qimg = QImage.fromData(buf.getvalue(), "PNG")
    return QPixmap.fromImage(qimg).scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )


class HotkeyCaptureButton(QPushButton):
    """Interactive shortcut recorder widget for Windows hotkey combos."""

    hotkey_captured = Signal(str)

    def __init__(self) -> None:
        super().__init__("🎙 Aufnehmen")
        self._listening = False
        self.setToolTip("Klicken und gewünschte Tastenkombination drücken")
        self.clicked.connect(self._toggle_listen)

    def _toggle_listen(self) -> None:
        self._listening = not self._listening
        self.setText("⌨ Drücke Tasten…" if self._listening else "🎙 Aufnehmen")
        if self._listening:
            self.setFocus()

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if not self._listening:
            super().keyPressEvent(event)
            return

        key = event.key()
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta):
            return

        mods: list[str] = []
        m = event.modifiers()
        if m & Qt.KeyboardModifier.ControlModifier:
            mods.append("ctrl")
        if m & Qt.KeyboardModifier.AltModifier:
            mods.append("alt")
        if m & Qt.KeyboardModifier.ShiftModifier:
            mods.append("shift")
        if m & Qt.KeyboardModifier.MetaModifier:
            mods.append("win")

        key_name = QKeySequence(key).toString().lower().replace(" ", "")
        if key_name:
            combo = "+".join([*mods, key_name])
            self.hotkey_captured.emit(combo)
        self._listening = False
        self.setText("🎙 Aufnehmen")


class ConfiguratorWindow(QMainWindow):
    """PulseDeck Studio 2.0 — Modern Multi-View Desktop Configurator & Control Hub."""

    def __init__(self, config: ConfigManager, server: PulseDeckServer, server_thread: ServerThread) -> None:
        super().__init__()
        self.config = config
        self.server = server
        self.server_thread = server_thread
        self._pages: list[dict[str, Any]] = copy.deepcopy(self.config.data.get("pages", []))
        self._current_page_idx = 0
        self._selected_pos = (0, 0)
        self._selected_color = "#2563eb"
        self._allow_quit = False
        self._ai_worker: AiSuggestWorker | None = None
        self._syncing_prefs = False
        self._spot_slider_dragging = False

        self.setWindowTitle("PulseDeck Studio 2.0 — Stream Deck, Game-HUD, Spotify & WLAN Webcam")
        self.setWindowIcon(_load_app_icon())
        self.resize(1320, 830)
        self._apply_theme_from_config()

        self.bridge = ServerEventBridge()
        self.bridge.event_received.connect(self._on_server_event)
        self.server.on_event = lambda ev: self.bridge.event_received.emit(ev)

        self._build_ui()
        self._setup_tray()
        self._refresh_page_selector()
        self._refresh_grid()
        self._load_selected_button_into_editor()
        self._refresh_pairing_panel()
        self._load_prefs_into_ui()
        self._refresh_game_tab(self.server.game_monitor.snapshot())
        self._refresh_spotify_tab(self.server.spotify.snapshot(bool(self.config.data.get("preferences", {}).get("spotify_auto_mute", True))))
        if (
            self.config.data.get("preferences", {}).get("auto_update_check", True)
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
        ):
            QTimer.singleShot(2500, lambda: self._check_updates_now(manual=False))

    def _apply_theme_from_config(self) -> None:
        prefs = self.config.data.get("preferences", {})
        self.setStyleSheet(_build_stylesheet(prefs))

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        outer_h = QHBoxLayout(root)
        outer_h.setContentsMargins(0, 0, 0, 0)
        outer_h.setSpacing(0)

        # ---- Left Navigation Rail ----
        rail = QFrame()
        rail.setObjectName("NavRail")
        rail.setFixedWidth(220)
        rail_v = QVBoxLayout(rail)
        rail_v.setContentsMargins(14, 16, 14, 16)
        rail_v.setSpacing(8)

        brand_row = QHBoxLayout()
        logo_lbl = QLabel()
        ico = _load_app_icon()
        if not ico.isNull():
            logo_lbl.setPixmap(ico.pixmap(30, 30))
        brand_txt = QLabel("PulseDeck 2.0")
        brand_txt.setStyleSheet("font-size: 18px; font-weight: 800; color: #ffffff;")
        brand_row.addWidget(logo_lbl)
        brand_row.addWidget(brand_txt)
        brand_row.addStretch()
        rail_v.addLayout(brand_row)

        sub_brand = QLabel("Stream Deck · Game-HUD · Cam")
        sub_brand.setObjectName("Muted")
        rail_v.addWidget(sub_brand)
        rail_v.addSpacing(10)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        nav_items = [
            (0, "🎛️  Stream Deck"),
            (1, "🎮  Game-HUD & Setup"),
            (2, "🎵  Spotify & Audio"),
            (3, "📹  Webcam & OBS"),
            (4, "🖥️  2. Bildschirm (Tablet)"),
            (5, "⚙️  Design, QR & KI"),
        ]
        self.nav_buttons: list[QPushButton] = []
        for idx, title in nav_items:
            btn = QPushButton(title)
            btn.setObjectName("NavBtn")
            btn.setCheckable(True)
            if idx == 0:
                btn.setChecked(True)
            btn.clicked.connect(lambda _c=False, i=idx, t=title: self._switch_view(i, t))
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            rail_v.addWidget(btn)

        rail_v.addStretch()

        self.phone_badge = QLabel("📱 0 Handy(s)")
        self.phone_badge.setWordWrap(True)
        self.phone_badge.setStyleSheet(
            "background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 10px; padding: 8px 10px; color: #94a3b8;"
        )
        rail_v.addWidget(self.phone_badge)

        self.rail_game_lbl = QLabel("🎮 Kein Spiel aktiv")
        self.rail_game_lbl.setWordWrap(True)
        self.rail_game_lbl.setStyleSheet(
            "background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 7px 10px; font-size: 12px; color: #94a3b8;"
        )
        rail_v.addWidget(self.rail_game_lbl)

        self.rail_spot_lbl = QLabel("🎵 Spotify inaktiv")
        self.rail_spot_lbl.setWordWrap(True)
        self.rail_spot_lbl.setStyleSheet(
            "background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 7px 10px; font-size: 12px; color: #94a3b8;"
        )
        rail_v.addWidget(self.rail_spot_lbl)

        outer_h.addWidget(rail)

        # ---- Right Main Area (Header + Stack) ----
        right_col = QWidget()
        right_v = QVBoxLayout(right_col)
        right_v.setContentsMargins(0, 0, 0, 0)
        right_v.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("TopBar")
        top_h = QHBoxLayout(topbar)
        top_h.setContentsMargins(20, 12, 20, 12)
        self.view_title_lbl = QLabel("🎛️  Stream Deck")
        self.view_title_lbl.setStyleSheet("font-size: 18px; font-weight: 800; color: #ffffff;")
        top_h.addWidget(self.view_title_lbl)

        top_h.addSpacing(12)
        self.tele_summary_lbl = QLabel("CPU: --%  |  RAM: --%  |  Audio: --%")
        self.tele_summary_lbl.setStyleSheet("font-family: Consolas, monospace; color: #94a3b8;")
        top_h.addWidget(self.tele_summary_lbl)
        top_h.addStretch()

        notify_btn = QPushButton("🔔 Handy benachrichtigen")
        notify_btn.clicked.connect(self._test_phone_approval)
        open_web_btn = QPushButton("🌐 Web-App")
        open_web_btn.clicked.connect(self._open_local_browser)
        open_cam_btn = QPushButton("📹 Webcam Studio")
        open_cam_btn.setObjectName("WebcamBtn")
        open_cam_btn.clicked.connect(self._open_webcam_app)
        top_h.addWidget(notify_btn)
        top_h.addWidget(open_web_btn)
        top_h.addWidget(open_cam_btn)
        right_v.addWidget(topbar)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_deck_page())
        self.stack.addWidget(self._build_game_page())
        self.stack.addWidget(self._build_spotify_page())
        self.stack.addWidget(self._build_webcam_page())
        self.stack.addWidget(self._build_second_screen_page())
        self.stack.addWidget(self._build_settings_qr_page())
        right_v.addWidget(self.stack, stretch=1)

        outer_h.addWidget(right_col, stretch=1)

    def _switch_view(self, idx: int, title: str) -> None:
        self.stack.setCurrentIndex(idx)
        self.view_title_lbl.setText(title)

    # ---------------- View 0: Stream Deck + Cactus Needle 3 ----------------
    def _build_deck_page(self) -> QWidget:
        page_w = QWidget()
        lay = QVBoxLayout(page_w)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(12)

        # Page Controls Bar
        pbar = QFrame()
        pbar.setObjectName("Card")
        pb_h = QHBoxLayout(pbar)
        pb_h.setContentsMargins(14, 10, 14, 10)
        pb_h.addWidget(QLabel("Seite:"))
        self.page_combo = QComboBox()
        self.page_combo.setMinimumWidth(160)
        self.page_combo.currentIndexChanged.connect(self._on_page_changed)
        pb_h.addWidget(self.page_combo)

        pb_h.addWidget(QLabel("Reihen:"))
        self.rows_spin = QSpinBox()
        self.rows_spin.setRange(2, 6)
        self.rows_spin.valueChanged.connect(self._on_grid_dims_changed)
        pb_h.addWidget(self.rows_spin)

        pb_h.addWidget(QLabel("Spalten:"))
        self.cols_spin = QSpinBox()
        self.cols_spin.setRange(2, 8)
        self.cols_spin.valueChanged.connect(self._on_grid_dims_changed)
        pb_h.addWidget(self.cols_spin)

        add_p = QPushButton("+ Seite")
        add_p.clicked.connect(self._add_page)
        ren_p = QPushButton("Umbenennen")
        ren_p.clicked.connect(self._rename_page)
        del_p = QPushButton("- Seite")
        del_p.clicked.connect(self._delete_page)
        pb_h.addStretch()
        pb_h.addWidget(add_p)
        pb_h.addWidget(ren_p)
        pb_h.addWidget(del_p)
        lay.addWidget(pbar)

        # Grid Card
        grid_card = QFrame()
        grid_card.setObjectName("Card")
        grid_v = QVBoxLayout(grid_card)
        grid_v.setContentsMargins(14, 12, 14, 14)
        grid_title = QLabel("Touch-Deck (Tasten anklicken zum Bearbeiten · Auto-Seite 2 wenn voll)")
        grid_title.setObjectName("SectionTitle")
        grid_v.addWidget(grid_title)
        self.grid_widget = QWidget()
        self.grid_layout = QGridLayout(self.grid_widget)
        self.grid_layout.setSpacing(10)
        grid_v.addWidget(self.grid_widget, stretch=1)
        lay.addWidget(grid_card, stretch=3)

        # Cactus Needle 3 Smart KI Bar
        ai_card = QFrame()
        ai_card.setObjectName("Card")
        ai_v = QVBoxLayout(ai_card)
        ai_v.setContentsMargins(14, 10, 14, 10)
        ai_v.setSpacing(8)
        ai_row = QHBoxLayout()
        needle_badge = "Cactus Needle 3" if is_cactus_available() else "Hybrid"
        ai_lbl = QLabel(f"🌵 KI-Studio ({needle_badge}):")
        ai_lbl.setStyleSheet("color: #c4b5fd; font-weight: 700;")
        self.ai_prompt_edit = QLineEdit()
        self.ai_prompt_edit.setPlaceholderText("z. B. „ich brauche einen Button um Discord zu muten“ oder „Fortnite starten“")
        self.ai_prompt_edit.returnPressed.connect(self._run_ai_button_create)
        self.ai_gen_btn = QPushButton("✨ Suchen & Vorschlagen")
        self.ai_gen_btn.setObjectName("AiBtn")
        self.ai_gen_btn.clicked.connect(self._run_ai_button_create)
        ai_row.addWidget(ai_lbl)
        ai_row.addWidget(self.ai_prompt_edit, stretch=1)
        ai_row.addWidget(self.ai_gen_btn)
        ai_v.addLayout(ai_row)

        chips = QHBoxLayout()
        for label, prompt in [
            ("🎙️ Discord Mute", "ich brauche ein button für muten discord"),
            ("🎮 Fortnite", "ich brauche ein button um fortnite zu starten"),
            ("🔉 Spotify Leiser", "spotify leiser machen"),
            ("⏺️ OBS Rec F9", "Erstelle einen roten Button für OBS Aufnahme (F9)"),
        ]:
            cb = QPushButton(label)
            cb.setStyleSheet("padding: 4px 10px; font-size: 11.5px; border-radius: 999px;")
            cb.clicked.connect(lambda _c=False, p=prompt: (self.ai_prompt_edit.setText(p), self._run_ai_button_create()))
            chips.addWidget(cb)
        chips.addStretch()
        ai_v.addLayout(chips)
        lay.addWidget(ai_card)

        # Cactus Setup Guide Banner (shown when Discord keybind missing / app not found)
        self.guide_frame = QFrame()
        self.guide_frame.setObjectName("GuideBanner")
        g_lay = QVBoxLayout(self.guide_frame)
        g_lay.setContentsMargins(14, 10, 14, 10)
        g_head = QHBoxLayout()
        self.guide_title_lbl = QLabel("Anleitung")
        self.guide_title_lbl.setStyleSheet("font-weight: 800; color: #ddd6fe;")
        g_close = QPushButton("✕")
        g_close.setFixedSize(26, 26)
        g_close.clicked.connect(lambda: self.guide_frame.setVisible(False))
        g_head.addWidget(self.guide_title_lbl)
        g_head.addStretch()
        g_head.addWidget(g_close)
        g_lay.addLayout(g_head)
        self.guide_body_lbl = QLabel("")
        self.guide_body_lbl.setWordWrap(True)
        self.guide_body_lbl.setStyleSheet("color: #e2e8f0; font-size: 12.5px;")
        g_lay.addWidget(self.guide_body_lbl)
        self.guide_frame.setVisible(False)
        lay.addWidget(self.guide_frame)

        # Button Editor Card
        editor_card = QFrame()
        editor_card.setObjectName("Card")
        ed_v = QVBoxLayout(editor_card)
        ed_v.setContentsMargins(14, 12, 14, 12)
        ed_v.setSpacing(8)

        ed_head = QHBoxLayout()
        self.editor_title = QLabel("Button bearbeiten (Reihe 1, Spalte 1)")
        self.editor_title.setObjectName("SectionTitle")
        self.ai_preview_hint = QLabel("")
        self.ai_preview_hint.setObjectName("AccentText")
        ed_head.addWidget(self.editor_title)
        ed_head.addStretch()
        ed_head.addWidget(self.ai_preview_hint)
        ed_v.addLayout(ed_head)

        self.candidates_row_widget = QWidget()
        cand_h = QHBoxLayout(self.candidates_row_widget)
        cand_h.setContentsMargins(0, 0, 0, 0)
        cand_h.addWidget(QLabel("Gefundene App / Treffer:"))
        self.ai_candidates_combo = QComboBox()
        self.ai_candidates_combo.currentIndexChanged.connect(self._on_candidate_selected)
        cand_h.addWidget(self.ai_candidates_combo, stretch=1)
        self.candidates_row_widget.setVisible(False)
        ed_v.addWidget(self.candidates_row_widget)

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(7)

        form.addWidget(QLabel("Beschriftung:"), 0, 0)
        self.label_edit = QLineEdit()
        form.addWidget(self.label_edit, 0, 1)

        form.addWidget(QLabel("Untertitel:"), 0, 2)
        self.subtitle_edit = QLineEdit()
        form.addWidget(self.subtitle_edit, 0, 3)

        form.addWidget(QLabel("Icon / Bild:"), 1, 0)
        icon_row = QHBoxLayout()
        self.icon_preview_lbl = QLabel("⚡")
        self.icon_preview_lbl.setFixedSize(30, 30)
        self.icon_preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_preview_lbl.setStyleSheet("background:rgba(255,255,255,0.06); border-radius:6px;")
        self.icon_edit = QLineEdit()
        self.icon_edit.setMaximumWidth(60)
        self.icon_combo = QComboBox()
        self.icon_combo.addItem("Emoji…", "")
        for ico in ICON_PRESETS:
            self.icon_combo.addItem(ico, ico)
        self.icon_combo.currentIndexChanged.connect(self._on_icon_preset)
        icon_row.addWidget(self.icon_preview_lbl)
        icon_row.addWidget(self.icon_edit)
        icon_row.addWidget(self.icon_combo, stretch=1)
        form.addLayout(icon_row, 1, 1)

        form.addWidget(QLabel("Farbe:"), 1, 2)
        color_row = QHBoxLayout()
        self.color_btn = QPushButton("Farbe wählen")
        self.color_btn.clicked.connect(self._pick_color)
        self.color_preset = QComboBox()
        self.color_preset.addItem("Schnellwahl…", "")
        for c in COLOR_PRESETS:
            self.color_preset.addItem(c, c)
        self.color_preset.currentIndexChanged.connect(self._on_color_preset)
        color_row.addWidget(self.color_btn)
        color_row.addWidget(self.color_preset, stretch=1)
        form.addLayout(color_row, 1, 3)

        form.addWidget(QLabel("Aktionstyp:"), 2, 0)
        self.action_type_combo = QComboBox()
        for key, title in ACTION_TYPES:
            self.action_type_combo.addItem(title, key)
        self.action_type_combo.currentIndexChanged.connect(self._on_action_type_changed)
        form.addWidget(self.action_type_combo, 2, 1)

        form.addWidget(QLabel("Aktionswert:"), 2, 2)
        val_row = QHBoxLayout()
        self.action_value_edit = QLineEdit()
        self.capture_hotkey_btn = HotkeyCaptureButton()
        self.capture_hotkey_btn.hotkey_captured.connect(lambda combo: self.action_value_edit.setText(combo))
        self.browse_app_btn = QPushButton("Datei…")
        self.browse_app_btn.clicked.connect(self._browse_app_file)
        self.preset_value_combo = QComboBox()
        self.preset_value_combo.currentIndexChanged.connect(self._on_preset_value)
        val_row.addWidget(self.action_value_edit, stretch=1)
        val_row.addWidget(self.capture_hotkey_btn)
        val_row.addWidget(self.browse_app_btn)
        val_row.addWidget(self.preset_value_combo)
        form.addLayout(val_row, 2, 3)

        form.addWidget(QLabel("Bild-/EXE-Pfad:"), 3, 0)
        ip_row = QHBoxLayout()
        self.icon_path_edit = QLineEdit()
        self.icon_path_edit.setPlaceholderText("Optional: .exe / .ico / .png für echtes Bild (z. B. FortniteBootstrapper.exe)")
        self.icon_path_edit.textChanged.connect(lambda: self._refresh_editor_icon_preview())
        b_ico = QPushButton("Bild…")
        b_ico.clicked.connect(self._browse_icon_file)
        ip_row.addWidget(self.icon_path_edit, stretch=1)
        ip_row.addWidget(b_ico)
        form.addLayout(ip_row, 3, 1, 1, 3)

        ed_v.addLayout(form)

        bbar = QHBoxLayout()
        self.save_btn = QPushButton("💾 Aktuellen Slot speichern")
        self.save_btn.setObjectName("Primary")
        self.save_btn.clicked.connect(self._save_current_button)
        self.save_auto_btn = QPushButton("➕ Freien Slot / Auto-Seite 2")
        self.save_auto_btn.setObjectName("AiBtn")
        self.save_auto_btn.clicked.connect(self._save_to_next_free_or_new_page)
        test_btn = QPushButton("▶ Aktion testen")
        test_btn.clicked.connect(self._test_current_button)
        clear_btn = QPushButton("🗑 Slot leeren")
        clear_btn.setObjectName("Danger")
        clear_btn.clicked.connect(self._clear_current_button)
        bbar.addWidget(self.save_btn)
        bbar.addWidget(self.save_auto_btn)
        bbar.addWidget(test_btn)
        bbar.addStretch()
        bbar.addWidget(clear_btn)
        ed_v.addLayout(bbar)
        lay.addWidget(editor_card, stretch=2)
        return page_w

    # ---------------- View 1: Game-HUD & Hardware Setup Optimizer ----------------
    def _build_game_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        hw = get_hardware_profile()
        hw_card = QFrame()
        hw_card.setObjectName("Card")
        hw_v = QVBoxLayout(hw_card)
        hw_v.setContentsMargins(16, 14, 16, 14)
        hw_t = QLabel("🖥️ Dein erkanntes PC-Setup")
        hw_t.setObjectName("SectionTitle")
        self.hw_info_lbl = QLabel(
            f"CPU: {hw['cpu']} ({hw['cores']} Kerne / {hw['threads']} Threads)\n"
            f"GPU: {hw['gpu']}  |  RAM: {hw['ram_gb']} GB  |  Display: {hw['display_w']}×{hw['display_h']} @ {hw['display_hz']}Hz"
        )
        self.hw_info_lbl.setStyleSheet("font-family: Consolas, monospace; color: #cbd5e1;")
        hw_v.addWidget(hw_t)
        hw_v.addWidget(self.hw_info_lbl)
        lay.addWidget(hw_card)

        status_card = QFrame()
        status_card.setObjectName("Card")
        st_v = QVBoxLayout(status_card)
        st_v.setContentsMargins(16, 14, 16, 14)
        st_head = QHBoxLayout()
        self.game_title_lbl = QLabel("🎮 Live Spiel-Erkennung (Taskleiste & Auslastung)")
        self.game_title_lbl.setObjectName("SectionTitle")
        self.sim_btn = QPushButton("🧪 Fortnite Game-HUD simulieren")
        self.sim_btn.clicked.connect(self._toggle_game_simulation)
        st_head.addWidget(self.game_title_lbl)
        st_head.addStretch()
        st_head.addWidget(self.sim_btn)
        st_v.addLayout(st_head)

        self.game_stats_lbl = QLabel("Aktuell läuft kein Spiel — sobald ein Spiel startet, erscheint die Seite 🎮 automatisch auf deinem Handy.")
        self.game_stats_lbl.setWordWrap(True)
        self.game_stats_lbl.setStyleSheet("color: #cbd5e1;")
        st_v.addWidget(self.game_stats_lbl)
        lay.addWidget(status_card)

        rec_card = QFrame()
        rec_card.setObjectName("Card")
        rec_v = QVBoxLayout(rec_card)
        rec_v.setContentsMargins(16, 14, 16, 14)
        rec_v.setSpacing(10)
        rec_head = QHBoxLayout()
        rec_t = QLabel("🌵 Cactus Setup-Empfehlungen & Profi-Infos")
        rec_t.setObjectName("SectionTitle")
        self.apply_setup_btn = QPushButton("⚡ Beste Setup-Einstellungen übernehmen")
        self.apply_setup_btn.setObjectName("Primary")
        self.apply_setup_btn.clicked.connect(self._apply_active_game_setup)
        rec_head.addWidget(rec_t)
        rec_head.addStretch()
        rec_head.addWidget(self.apply_setup_btn)
        rec_v.addLayout(rec_head)

        self.game_rec_lbl = QLabel("Starte ein Spiel (oder klicke auf „Fortnite Game-HUD simulieren“), um die optimalen Einstellungen für dein Setup anzuzeigen.")
        self.game_rec_lbl.setWordWrap(True)
        self.game_rec_lbl.setStyleSheet("color: #e2e8f0; line-height: 1.4;")
        rec_v.addWidget(self.game_rec_lbl)
        lay.addWidget(rec_card, stretch=1)
        return w

    # ---------------- View 2: Spotify Audio & Auto-Mute ----------------
    def _build_spotify_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(12)

        t = QLabel("🎵 Spotify Live-Anzeige & Einzel-Lautstärke")
        t.setObjectName("SectionTitle")
        v.addWidget(t)

        self.spot_track_lbl = QLabel("Warte auf Spotify… (Starte Spotify, um Song & Lautstärke direkt zu steuern)")
        self.spot_track_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #34d399;")
        self.spot_track_lbl.setWordWrap(True)
        v.addWidget(self.spot_track_lbl)

        self.spot_state_lbl = QLabel("Status: Inaktiv")
        self.spot_state_lbl.setObjectName("Muted")
        v.addWidget(self.spot_state_lbl)

        ctrl = QHBoxLayout()
        b_prev = QPushButton("⏮ Zurück")
        b_prev.clicked.connect(lambda: self.server.actions.execute({"action_type": "media", "action_value": "prevtrack"}))
        b_play = QPushButton("⏯ Play / Pause")
        b_play.setObjectName("Primary")
        b_play.clicked.connect(lambda: self.server.actions.execute({"action_type": "media", "action_value": "playpause"}))
        b_next = QPushButton("⏭ Weiter")
        b_next.clicked.connect(lambda: self.server.actions.execute({"action_type": "media", "action_value": "nexttrack"}))
        b_mute = QPushButton("🔇 Spotify Mute / An")
        b_mute.clicked.connect(lambda: toggle_spotify_mute())
        ctrl.addWidget(b_prev)
        ctrl.addWidget(b_play)
        ctrl.addWidget(b_next)
        ctrl.addWidget(b_mute)
        v.addLayout(ctrl)

        vol_row = QHBoxLayout()
        vol_row.addWidget(QLabel("Spotify App-Lautstärke:"))
        self.spot_vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.spot_vol_slider.setRange(0, 100)
        self.spot_vol_slider.setValue(80)
        self.spot_vol_slider.sliderPressed.connect(lambda: setattr(self, "_spot_slider_dragging", True))
        self.spot_vol_slider.sliderReleased.connect(self._on_spotify_slider_released)
        self.spot_vol_slider.valueChanged.connect(self._on_spotify_slider_changed)
        self.spot_vol_val = QLabel("80%")
        self.spot_vol_val.setFixedWidth(44)
        vol_row.addWidget(self.spot_vol_slider, stretch=1)
        vol_row.addWidget(self.spot_vol_val)
        v.addLayout(vol_row)

        self.spot_automute_chk = QCheckBox(
            "🔇 Werbung & Pause in Spotify automatisch muten & bei Musik sofort entmuten"
        )
        self.spot_automute_chk.toggled.connect(lambda val: self._save_pref_patch({"spotify_auto_mute": bool(val)}))
        v.addWidget(self.spot_automute_chk)
        lay.addWidget(card)
        lay.addStretch()
        return w

    # ---------------- View 3: Webcam & OBS Virtual Cam Hub ----------------
    def _build_webcam_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)

        t = QLabel("📹 Handy-Webcam & Direkte Virtual-Cam (Discord / Teams / Zoom)")
        t.setObjectName("SectionTitle")
        v.addWidget(t)

        desc = QLabel(
            "Starte die Webcam-Empfänger-App für die WLAN-Handykamera (mit Auto-FPS, Digital-Zoom, Licht & Virtual-Cam).\n\n"
            "• Direkt in Discord, Zoom & Teams (wie Camo Studio — OHNE OBS!): PulseDeck registriert automatisch die eigene „PulseDeck Camera“.\n"
            "• Wähle in Discord → Einstellungen → Sprach- & Video → Kamera einfach „PulseDeck Camera“ aus.\n"
            "• Optional für OBS Studio: Füge bei Bedarf eine Browser-Quelle mit http://127.0.0.1:8444/cam/view hinzu (oder nutze „PulseDeck Camera“ als Videoaufnahmegerät)."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #cbd5e1;")
        v.addWidget(desc)

        btns = QHBoxLayout()
        launch_btn = QPushButton("📹 PC Webcam Studio öffnen")
        launch_btn.setObjectName("WebcamBtn")
        launch_btn.clicked.connect(self._open_webcam_app)
        c_obs = QPushButton("📋 OBS Browser-URL kopieren")
        c_obs.clicked.connect(self._copy_obs_browser_url)
        c_mjpeg = QPushButton("📋 MJPEG Stream-URL kopieren")
        c_mjpeg.clicked.connect(self._copy_mjpeg_url)
        btns.addWidget(launch_btn)
        btns.addWidget(c_obs)
        btns.addWidget(c_mjpeg)
        v.addLayout(btns)
        lay.addWidget(card)
        lay.addStretch()
        return w

    # ---------------- View 4: Tablet Second Screen & Virtual Display ----------------
    def _build_second_screen_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)

        t = QLabel("🖥️ Tablet als 2. Windows-Bildschirm (Erweitern & Touch)")
        t.setObjectName("SectionTitle")
        v.addWidget(t)

        desc = QLabel(
            "PulseDeck erkennt Tablets automatisch, zeigt auf Tablets ein erweitertes Dashboard (12 Tasten + Live-Lyrics) "
            "und streamt deinen PC-Bildschirm per WLAN mit Touch-Steuerung auf das Tablet.\n\n"
            "• Wenn Windows bereits 2 Monitore hat (oder du unten den Virtual Display Driver installierst & in Windows „Erweitern“ wählst), "
            "streamt PulseDeck exklusiv deinen 2. Monitor aufs Tablet!"
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #cbd5e1;")
        v.addWidget(desc)

        self.monitors_lbl = QLabel()
        self.monitors_lbl.setWordWrap(True)
        self.monitors_lbl.setStyleSheet(
            "background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.1); border-radius:10px; padding:10px;"
        )
        v.addWidget(self.monitors_lbl)

        row = QHBoxLayout()
        ref_btn = QPushButton("🔄 Monitore neu erkennen")
        ref_btn.clicked.connect(self._refresh_monitors_card)
        disp_btn = QPushButton("⚙️ Windows Anzeige (Erweitern)")
        disp_btn.setObjectName("Primary")
        disp_btn.clicked.connect(lambda: open_windows_display_settings())
        vdd_btn = QPushButton("⬇️ 2. Monitor-Treiber (VDD) installieren")
        vdd_btn.clicked.connect(self._install_virtual_display)
        row.addWidget(ref_btn)
        row.addWidget(disp_btn)
        row.addWidget(vdd_btn)
        v.addLayout(row)

        lay.addWidget(card)
        lay.addStretch()
        self._refresh_monitors_card()
        return w

    def _refresh_monitors_card(self) -> None:
        info = get_preferred_second_screen_info()
        lines = [f"• <b>{m['name']}</b> ({m['device']})" for m in info["monitors"]]
        ext_txt = (
            "✅ Erweiterter 2. Monitor aktiv — Tablet nutzt automatisch Monitor 2!"
            if info["has_extended_display"]
            else "ℹ️ Aktuell 1 Bildschirm erkannt (Spiegeln sofort bereit — für echten erweiterten 2. Desktop VDD installieren)."
        )
        self.monitors_lbl.setText("<br>".join(lines) + f"<br><br>{ext_txt}")

    def _install_virtual_display(self) -> None:
        ok = launch_virtual_display_installer()
        if ok:
            self._append_log("Virtual Display Driver Installer (winget) gestartet — nach Setup in Windows Anzeige auf 'Erweitern' stellen.")
        else:
            self._append_log("Konnte Virtual Display Driver Setup nicht starten.")

    # ---------------- View 5: Design Preferences, WLAN QR & Antigravity ----------------
    def _build_settings_qr_page(self) -> QWidget:
        w = QWidget()
        outer = QHBoxLayout(w)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(14)

        # Left column: QR Pairing + Antigravity Mobile Confirm/Notify + Log
        left = QVBoxLayout()
        left.setSpacing(12)

        pair_card = QFrame()
        pair_card.setObjectName("Card")
        pbox = QVBoxLayout(pair_card)
        pbox.setContentsMargins(14, 14, 14, 14)
        pbox.setSpacing(8)
        pt = QLabel("📶 WLAN-Kopplung (Handy & Android APK)")
        pt.setObjectName("SectionTitle")
        pbox.addWidget(pt)

        ip_r = QHBoxLayout()
        ip_r.addWidget(QLabel("WLAN IP:"))
        self.ip_combo = QComboBox()
        self.ip_combo.currentIndexChanged.connect(self._on_ip_changed)
        ip_r.addWidget(self.ip_combo, stretch=1)
        pbox.addLayout(ip_r)

        self.qr_label = QLabel()
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setStyleSheet("background:#ffffff; border-radius:12px; padding:8px;")
        pbox.addWidget(self.qr_label, alignment=Qt.AlignmentFlag.AlignCenter)

        self.url_edit = QLineEdit()
        self.url_edit.setReadOnly(True)
        pbox.addWidget(self.url_edit)

        pbtns = QHBoxLayout()
        cp = QPushButton("📋 URL")
        cp.clicked.connect(self._copy_pair_url)
        rg = QPushButton("🔄 Token")
        rg.clicked.connect(self._regen_token)
        apk = QPushButton("📲 APK QR")
        apk.setObjectName("Primary")
        apk.clicked.connect(self._show_apk_qr_dialog)
        pbtns.addWidget(cp)
        pbtns.addWidget(rg)
        pbtns.addWidget(apk)
        pbox.addLayout(pbtns)

        self.token_chk = QCheckBox("Token-Schutz für fremde WLANs aktivieren")
        self.token_chk.setChecked(bool(self.config.data.get("require_token", False)))
        self.token_chk.toggled.connect(self._on_token_toggle)
        pbox.addWidget(self.token_chk)

        self.auto_cam_chk = QCheckBox("PC-Webcam-App beim Handy-Klick automatisch öffnen")
        self.auto_cam_chk.setChecked(bool(self.config.data.get("auto_open_webcam_app", True)))
        self.auto_cam_chk.toggled.connect(lambda val: self.config.update({"auto_open_webcam_app": bool(val)}))
        pbox.addWidget(self.auto_cam_chk)

        ab_row = QHBoxLayout()
        apr_btn = QPushButton("🔔 Bestätigung testen")
        apr_btn.clicked.connect(self._test_phone_approval)
        nt_btn = QPushButton("📨 Info ans Handy")
        nt_btn.clicked.connect(self._test_phone_notify)
        ab_row.addWidget(apr_btn)
        ab_row.addWidget(nt_btn)
        pbox.addLayout(ab_row)
        left.addWidget(pair_card)

        log_card = QFrame()
        log_card.setObjectName("Card")
        lbox = QVBoxLayout(log_card)
        lbox.setContentsMargins(14, 12, 14, 12)
        lt = QLabel("⚡ Aktivitäts-Protokoll")
        lt.setObjectName("SectionTitle")
        lbox.addWidget(lt)
        self.log_list = QListWidget()
        lbox.addWidget(self.log_list)
        left.addWidget(log_card, stretch=1)
        outer.addLayout(left, stretch=1)

        # Right column: Individual PC & Android Customization
        cust_scroll = QScrollArea()
        cust_scroll.setWidgetResizable(True)
        cust_scroll.setFrameShape(QFrame.Shape.NoFrame)
        cust_card = QFrame()
        cust_card.setObjectName("Card")
        cbox = QVBoxLayout(cust_card)
        cbox.setContentsMargins(16, 14, 16, 14)
        cbox.setSpacing(10)

        ct = QLabel("🎨 App-Design & Einstellungen (PC + Android synchron)")
        ct.setObjectName("SectionTitle")
        cbox.addWidget(ct)

        t_row = QHBoxLayout()
        t_row.addWidget(QLabel("Hintergrund-Design:"))
        self.pref_theme_combo = QComboBox()
        self.pref_theme_combo.addItem("Dark Glass (Standard)", "dark")
        self.pref_theme_combo.addItem("Pure OLED Schwarz", "oled")
        self.pref_theme_combo.addItem("Midnight Blau", "midnight")
        self.pref_theme_combo.addItem("Neon Cyber", "cyber")
        self.pref_theme_combo.addItem("Emerald Dark", "emerald")
        self.pref_theme_combo.currentIndexChanged.connect(self._on_pref_ui_changed)
        t_row.addWidget(self.pref_theme_combo, stretch=1)
        cbox.addLayout(t_row)

        cs_row = QHBoxLayout()
        cs_row.addWidget(QLabel("Handy Kachel-Stil:"))
        self.pref_card_combo = QComboBox()
        self.pref_card_combo.addItem("Glassmorphism", "glass")
        self.pref_card_combo.addItem("Solid Dunkel", "solid")
        self.pref_card_combo.addItem("Neon Glow", "neon")
        self.pref_card_combo.currentIndexChanged.connect(self._on_pref_ui_changed)
        cs_row.addWidget(self.pref_card_combo, stretch=1)
        cbox.addLayout(cs_row)

        dv_row = QHBoxLayout()
        dv_row.addWidget(QLabel("Geräte-Layout:"))
        self.pref_device_combo = QComboBox()
        self.pref_device_combo.addItem("Auto-Erkennung (Handy / Tablet)", "auto")
        self.pref_device_combo.addItem("Immer Tablet-Ansicht (Erweitert)", "tablet")
        self.pref_device_combo.addItem("Immer Handy-Ansicht (Kompakt)", "phone")
        self.pref_device_combo.currentIndexChanged.connect(self._on_pref_ui_changed)
        dv_row.addWidget(self.pref_device_combo, stretch=1)
        cbox.addLayout(dv_row)

        cbox.addWidget(QLabel("Akzentfarbe (PC & Handy):"))
        acc_row = QHBoxLayout()
        for hex_c, name in ACCENT_CHOICES:
            ab = QPushButton(name)
            ab.setStyleSheet(f"background-color: {hex_c}; color: #041014; font-weight: 700; border-radius: 8px; padding: 5px 8px;")
            ab.clicked.connect(lambda _c=False, hc=hex_c: self._save_pref_patch({"accent_color": hc}))
            acc_row.addWidget(ab)
        cbox.addLayout(acc_row)

        self.pref_compact_chk = QCheckBox("Kompakter Modus (mehr Platz auf kleineren Screens)")
        self.pref_clock_chk = QCheckBox("Handy Dashboard: Live-Digitaluhr anzeigen")
        self.pref_gauges_chk = QCheckBox("Handy Dashboard: CPU / RAM / Disk / Audio Ringe")
        self.pref_spotify_chk = QCheckBox("Handy/Tablet Dashboard: Live Spotify Karte & Regler")
        self.pref_lyrics_chk = QCheckBox("Spotify Live-Lyrics (Zeile & Wort synchron anzeigen)")
        self.pref_quick_chk = QCheckBox("Handy Dashboard: Schnellzugriffs-Tasten (6 Handy / 12 Tablet)")
        self.pref_haptic_chk = QCheckBox("Handy: Vibration / haptisches Feedback")
        self.pref_wakelock_chk = QCheckBox("Android App: Bildschirm beim Steuern wach halten")
        self.pref_game_chk = QCheckBox("Dynamische 🎮 Game-HUD Seite automatisch bei Spielstart")
        self.pref_spot_mute_chk = QCheckBox("Spotify bei Werbung & Pause automatisch muten & entmuten")
        self.pref_notify_chk = QCheckBox("Antigravity Benachrichtigung ans Handy bei Aufgaben-Abschluss")

        for chk in (
            self.pref_compact_chk,
            self.pref_clock_chk,
            self.pref_gauges_chk,
            self.pref_spotify_chk,
            self.pref_lyrics_chk,
            self.pref_quick_chk,
            self.pref_haptic_chk,
            self.pref_wakelock_chk,
            self.pref_game_chk,
            self.pref_spot_mute_chk,
            self.pref_notify_chk,
        ):
            chk.toggled.connect(self._on_pref_ui_changed)
            cbox.addWidget(chk)

        upd_row = QHBoxLayout()
        upd_row.addWidget(QLabel("GitHub Auto-Update Repo:"))
        self.pref_repo_edit = QLineEdit()
        self.pref_repo_edit.setPlaceholderText("arn119/PulseDeck")
        self.pref_repo_edit.editingFinished.connect(
            lambda: self._save_pref_patch({"github_repo": self.pref_repo_edit.text().strip() or DEFAULT_GITHUB_REPO})
        )
        upd_btn = QPushButton("🔄 Updates prüfen")
        upd_btn.setObjectName("Primary")
        upd_btn.clicked.connect(lambda: self._check_updates_now(manual=True))
        upd_row.addWidget(self.pref_repo_edit, stretch=1)
        upd_row.addWidget(upd_btn)
        cbox.addLayout(upd_row)

        uninst_btn = QPushButton("🗑️ PulseDeck & Virtual-Cam deinstallieren")
        uninst_btn.setObjectName("Danger")
        uninst_btn.clicked.connect(self._uninstall_pulsedeck)
        cbox.addWidget(uninst_btn)

        cbox.addStretch()
        cust_scroll.setWidget(cust_card)
        outer.addWidget(cust_scroll, stretch=1)
        return w

    # ---------------- Preferences Sync ----------------
    def _load_prefs_into_ui(self) -> None:
        self._syncing_prefs = True
        prefs = self.config.data.get("preferences", {})
        self.pref_theme_combo.setCurrentIndex(max(0, self.pref_theme_combo.findData(prefs.get("theme_mode", "dark"))))
        self.pref_card_combo.setCurrentIndex(max(0, self.pref_card_combo.findData(prefs.get("card_style", "glass"))))
        self.pref_device_combo.setCurrentIndex(max(0, self.pref_device_combo.findData(prefs.get("device_layout", "auto"))))
        self.pref_compact_chk.setChecked(bool(prefs.get("compact_mode", False)))
        self.pref_clock_chk.setChecked(bool(prefs.get("show_clock", True)))
        self.pref_gauges_chk.setChecked(bool(prefs.get("show_gauges", True)))
        self.pref_spotify_chk.setChecked(bool(prefs.get("show_spotify_widget", True)))
        self.pref_lyrics_chk.setChecked(bool(prefs.get("show_lyrics", True)))
        self.pref_quick_chk.setChecked(bool(prefs.get("show_quick_deck", True)))
        self.pref_haptic_chk.setChecked(bool(prefs.get("haptic_feedback", True)))
        self.pref_wakelock_chk.setChecked(bool(prefs.get("keep_screen_on", True)))
        self.pref_game_chk.setChecked(bool(prefs.get("game_hud_auto_page", True)))
        auto_m = bool(prefs.get("spotify_auto_mute", True))
        self.pref_spot_mute_chk.setChecked(auto_m)
        self.spot_automute_chk.blockSignals(True)
        self.spot_automute_chk.setChecked(auto_m)
        self.spot_automute_chk.blockSignals(False)
        self.pref_notify_chk.setChecked(bool(prefs.get("notify_on_task_done", True)))
        if hasattr(self, "pref_repo_edit"):
            self.pref_repo_edit.setText(str(prefs.get("github_repo") or DEFAULT_GITHUB_REPO))
        self._syncing_prefs = False

    def _on_pref_ui_changed(self) -> None:
        if self._syncing_prefs:
            return
        patch = {
            "theme_mode": self.pref_theme_combo.currentData() or "dark",
            "card_style": self.pref_card_combo.currentData() or "glass",
            "device_layout": self.pref_device_combo.currentData() or "auto",
            "compact_mode": self.pref_compact_chk.isChecked(),
            "show_clock": self.pref_clock_chk.isChecked(),
            "show_gauges": self.pref_gauges_chk.isChecked(),
            "show_spotify_widget": self.pref_spotify_chk.isChecked(),
            "show_lyrics": self.pref_lyrics_chk.isChecked(),
            "show_quick_deck": self.pref_quick_chk.isChecked(),
            "haptic_feedback": self.pref_haptic_chk.isChecked(),
            "keep_screen_on": self.pref_wakelock_chk.isChecked(),
            "game_hud_auto_page": self.pref_game_chk.isChecked(),
            "spotify_auto_mute": self.pref_spot_mute_chk.isChecked(),
            "notify_on_task_done": self.pref_notify_chk.isChecked(),
        }
        self._save_pref_patch(patch)

    def _save_pref_patch(self, patch: dict[str, Any]) -> None:
        self.config.update_preferences(patch)
        self._apply_theme_from_config()
        self._load_prefs_into_ui()
        self.server.broadcast_config_sync()

    # ---------------- Spotify & Game Controls ----------------
    def _on_spotify_slider_changed(self, val: int) -> None:
        self.spot_vol_val.setText(f"{val}%")
        if self._spot_slider_dragging:
            set_spotify_volume(val)

    def _on_spotify_slider_released(self) -> None:
        self._spot_slider_dragging = False
        set_spotify_volume(self.spot_vol_slider.value())

    def _toggle_game_simulation(self) -> None:
        cur = self.server.game_monitor.snapshot()
        if cur.get("simulated"):
            self.server.game_monitor.set_simulated_game(None)
            self.sim_btn.setText("🧪 Fortnite Game-HUD simulieren")
        else:
            self.server.game_monitor.set_simulated_game("Fortnite")
            self.sim_btn.setText("⏹ Simulation beenden")
        self._refresh_game_tab(self.server.game_monitor.snapshot())

    def _apply_active_game_setup(self) -> None:
        snap = self.server.game_monitor.snapshot()
        gid = str(snap.get("id") or "fortnite")
        res = apply_game_setup_recommendations(gid, snap.get("hardware"))
        msg = res.get("message") or res.get("error") or "Fertig"
        self._append_log(f"Game-Setup ({gid}): {msg}")
        QMessageBox.information(self, "Setup-Optimierung", msg)

    def _refresh_game_tab(self, game: dict[str, Any]) -> None:
        if not game.get("active"):
            self.rail_game_lbl.setText("🎮 Kein Spiel aktiv")
            self.rail_game_lbl.setStyleSheet(
                "background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 7px 10px; font-size: 12px; color: #94a3b8;"
            )
            self.game_stats_lbl.setText(
                "Aktuell kein aktives Spiel in Taskleiste/Prozessen erkannt. Sobald du ein Spiel startest, schaltet sich die Seite 🎮 auf deinem Handy automatisch frei."
            )
            return

        sim_tag = " [SIMULATION]" if game.get("simulated") else ""
        self.rail_game_lbl.setText(f"🎮 {game.get('name', 'Spiel')} aktiv{sim_tag}")
        self.rail_game_lbl.setStyleSheet(
            "background: rgba(124,58,237,0.22); border: 1px solid rgba(167,139,250,0.55); border-radius: 10px; padding: 7px 10px; font-size: 12px; color: #ede9fe; font-weight: 700;"
        )
        secs = int(game.get("session_sec", 0))
        mins, rem = divmod(secs, 60)
        fg_txt = "Im Vordergrund" if game.get("in_foreground") else "Taskleiste / Hintergrund"
        self.game_stats_lbl.setText(
            f"Spiel: {game.get('name')} ({game.get('exe', '')}) · {fg_txt}\n"
            f"Auslastung: CPU {game.get('cpu_percent', 0)}% · RAM {game.get('ram_mb', 0)} MB · Spielzeit {mins:02d}:{rem:02d}"
        )
        lines = [f"<b>{game.get('summary', '')}</b><br>"]
        for s in game.get("settings", []):
            lines.append(f"• <b>{s['name']}:</b> {s['value']}<br>")
        lines.append("<br><b>Tipps:</b><br>")
        for tip in game.get("tips", []):
            lines.append(f"{tip}<br>")
        self.game_rec_lbl.setText("".join(lines))

    def _refresh_spotify_tab(self, sp: dict[str, Any]) -> None:
        if not sp.get("running"):
            self.rail_spot_lbl.setText("🎵 Spotify aus")
            self.spot_track_lbl.setText("Spotify läuft aktuell nicht.")
            self.spot_state_lbl.setText("Status: Beendet")
            return

        track = sp.get("track") or "Spotify"
        playing = bool(sp.get("is_playing"))
        is_ad = bool(sp.get("is_ad"))
        muted = bool(sp.get("muted"))
        auto_m = bool(sp.get("auto_muted"))
        pos = float(sp.get("position_sec") or 0)
        dur = float(sp.get("duration_sec") or 0)
        ts_str = f" · {int(pos)//60:02d}:{int(pos)%60:02d} / {int(dur)//60:02d}:{int(dur)%60:02d}" if dur > 0 else ""
        if is_ad:
            self.rail_spot_lbl.setText("🔇 Werbung gemutet" if muted else "📢 Spotify Werbung")
            self.spot_track_lbl.setText("🔇 Werbung erkannt — Spotify stummgeschaltet")
            self.spot_state_lbl.setText(f"Status: Werbung ({track}) · Auto-Mute {'AKTIV 🔇' if muted else 'AUS'}")
        elif playing:
            self.rail_spot_lbl.setText(f"🎵 {track[:26]}")
            self.spot_track_lbl.setText(f"▶ {track}")
            self.spot_state_lbl.setText(f"Status: Musik läuft{ts_str}" + (" (Stumm)" if muted else ""))
        else:
            self.rail_spot_lbl.setText("⏸ Spotify pausiert" + (" 🔇" if muted else ""))
            self.spot_track_lbl.setText(f"⏸ Pausiert — {track}")
            self.spot_state_lbl.setText(f"Status: Pausiert{ts_str}" + (" · Automatisch gemutet 🔇" if auto_m else (" · Stumm" if muted else "")))

        if not self._spot_slider_dragging and sp.get("volume_percent") is not None:
            self.spot_vol_slider.blockSignals(True)
            self.spot_vol_slider.setValue(int(sp["volume_percent"]))
            self.spot_vol_slider.blockSignals(False)
            self.spot_vol_val.setText(f"{sp['volume_percent']}%")

    # ---------------- Tray & Window Lifecycle ----------------
    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = None
            return
        self.tray = QSystemTrayIcon(_load_app_icon(), self)
        self.tray.setToolTip("PulseDeck Studio 2.0")
        menu = QMenu()
        act_show = QAction("Konfigurator öffnen", self)
        act_show.triggered.connect(self._restore_window)
        act_cam = QAction("Webcam-App öffnen", self)
        act_cam.triggered.connect(self._open_webcam_app)
        act_quit = QAction("Beenden", self)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_show)
        menu.addAction(act_cam)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self._restore_window() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray.show()

    def _restore_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self) -> None:
        self._allow_quit = True
        self.close()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self.tray and not self._allow_quit:
            self.hide()
            self.tray.showMessage(
                "PulseDeck Studio läuft weiter",
                "Server & Live-Erkennung bleiben im Hintergrund aktiv.",
                QSystemTrayIcon.MessageIcon.Information,
                2200,
            )
            event.ignore()
            return
        self.server_thread.stop()
        if self.tray:
            self.tray.hide()
        event.accept()

    # ---------------- Deck Page & Button Management ----------------
    def _current_page(self) -> dict[str, Any]:
        if not self._pages:
            self._pages = copy.deepcopy(self.config.data.get("pages", []))
        self._current_page_idx = max(0, min(self._current_page_idx, len(self._pages) - 1))
        return self._pages[self._current_page_idx]

    def _refresh_page_selector(self) -> None:
        self.page_combo.blockSignals(True)
        self.page_combo.clear()
        for page in self._pages:
            self.page_combo.addItem(page.get("name", page.get("id", "Seite")), page.get("id"))
        self.page_combo.setCurrentIndex(self._current_page_idx)
        self.page_combo.blockSignals(False)

        page = self._current_page()
        self.rows_spin.blockSignals(True)
        self.cols_spin.blockSignals(True)
        self.rows_spin.setValue(int(page.get("rows", 3)))
        self.cols_spin.setValue(int(page.get("cols", 4)))
        self.rows_spin.blockSignals(False)
        self.cols_spin.blockSignals(False)

    def _on_page_changed(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._pages):
            return
        self._current_page_idx = idx
        self._selected_pos = (0, 0)
        self._refresh_page_selector()
        self._refresh_grid()
        self._load_selected_button_into_editor()

    def _on_grid_dims_changed(self) -> None:
        page = self._current_page()
        page["rows"] = self.rows_spin.value()
        page["cols"] = self.cols_spin.value()
        rebalance_page_overflow(self._pages, str(page.get("id", "")))
        self.config.set_pages(self._pages)
        self.server.broadcast_config_sync()
        self._refresh_page_selector()
        self._refresh_grid()

    def _add_page(self) -> None:
        name, ok = QInputDialog.getText(self, "Neue Seite", "Name der neuen Deck-Seite:")
        if not ok or not name.strip():
            return
        pid = f"page_{uuid.uuid4().hex[:6]}"
        self._pages.append({"id": pid, "name": name.strip(), "rows": 3, "cols": 4, "buttons": []})
        self._current_page_idx = len(self._pages) - 1
        self.config.set_pages(self._pages)
        self.server.broadcast_config_sync()
        self._refresh_page_selector()
        self._refresh_grid()
        self._load_selected_button_into_editor()

    def _rename_page(self) -> None:
        page = self._current_page()
        name, ok = QInputDialog.getText(self, "Seite umbenennen", "Neuer Name:", text=page.get("name", ""))
        if not ok or not name.strip():
            return
        page["name"] = name.strip()
        self.config.set_pages(self._pages)
        self.server.broadcast_config_sync()
        self._refresh_page_selector()

    def _delete_page(self) -> None:
        if len(self._pages) <= 1:
            QMessageBox.information(self, "Hinweis", "Mindestens eine Seite muss erhalten bleiben.")
            return
        del self._pages[self._current_page_idx]
        self._current_page_idx = max(0, self._current_page_idx - 1)
        self.config.set_pages(self._pages)
        self.server.broadcast_config_sync()
        self._refresh_page_selector()
        self._refresh_grid()
        self._load_selected_button_into_editor()

    def _find_slot_button(self, page: dict[str, Any], row: int, col: int) -> dict[str, Any] | None:
        for btn in page.get("buttons", []):
            if int(btn.get("row", -1)) == row and int(btn.get("col", -1)) == col:
                return btn
        return None

    def _refresh_grid(self) -> None:
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        page = self._current_page()
        rows = int(page.get("rows", 3))
        cols = int(page.get("cols", 4))

        for r in range(rows):
            for c in range(cols):
                btn_data = self._find_slot_button(page, r, c)
                tile = QPushButton()
                tile.setMinimumSize(105, 82)
                is_selected = (r, c) == self._selected_pos
                if btn_data:
                    icon = btn_data.get("icon", "⚡")
                    label = btn_data.get("label", "Button")
                    sub = btn_data.get("subtitle", "")
                    color = btn_data.get("color", "#334155")
                    png = extract_button_icon_png(btn_data, size=48)
                    if png:
                        qim = QImage.fromData(png, "PNG")
                        if not qim.isNull():
                            tile.setIcon(QIcon(QPixmap.fromImage(qim)))
                            tile.setIconSize(QSize(26, 26))
                            tile.setText(f"{label}" + (f"\n{sub}" if sub else ""))
                        else:
                            tile.setText(f"{icon}\n{label}" + (f"\n{sub}" if sub else ""))
                    else:
                        tile.setText(f"{icon}\n{label}" + (f"\n{sub}" if sub else ""))
                    tint_top = _hex_rgba(color, 0.28)
                    tint_bot = _hex_rgba(color, 0.08)
                    border = "2px solid #2dd4bf" if is_selected else f"1px solid {_hex_rgba(color, 0.52)}"
                    tile.setStyleSheet(
                        f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {tint_top}, stop:1 {tint_bot}); "
                        f"border: {border}; border-radius: 14px; color: #eef2f6; font-weight: 600; padding: 6px; }}"
                        "QPushButton:hover { border-color: #eef2f6; }"
                    )
                else:
                    tile.setText("+\nLeer")
                    border = "2px solid #2dd4bf" if is_selected else "1px dashed rgba(255,255,255,0.12)"
                    tile.setStyleSheet(
                        f"QPushButton {{ background-color: rgba(255,255,255,0.02); border: {border}; border-radius: 14px; color: #5b6472; }}"
                    )
                tile.clicked.connect(lambda _checked=False, rr=r, cc=c: self._select_slot(rr, cc))
                self.grid_layout.addWidget(tile, r, c)

    def _select_slot(self, row: int, col: int) -> None:
        self._selected_pos = (row, col)
        self._refresh_grid()
        self._load_selected_button_into_editor()

    def _load_selected_button_into_editor(self) -> None:
        r, c = self._selected_pos
        self.editor_title.setText(f"Button bearbeiten (Reihe {r + 1}, Spalte {c + 1})")
        self.ai_preview_hint.setText("")
        self.candidates_row_widget.setVisible(False)
        btn = self._find_slot_button(self._current_page(), r, c)
        if btn:
            self.label_edit.setText(btn.get("label", ""))
            self.subtitle_edit.setText(btn.get("subtitle", ""))
            self.icon_edit.setText(btn.get("icon", "⚡"))
            self.icon_path_edit.setText(btn.get("icon_path", ""))
            self._selected_color = btn.get("color", "#2563eb")
            idx = self.action_type_combo.findData(btn.get("action_type", "hotkey"))
            self.action_type_combo.setCurrentIndex(max(0, idx))
            self.action_value_edit.setText(btn.get("action_value", ""))
        else:
            self.label_edit.clear()
            self.subtitle_edit.clear()
            self.icon_edit.setText("⚡")
            self.icon_path_edit.clear()
            self._selected_color = "#2563eb"
            self.action_type_combo.setCurrentIndex(0)
            self.action_value_edit.clear()
        self._update_color_btn_style()
        self._on_action_type_changed()
        self._refresh_editor_icon_preview()

    # ---------------- Cactus KI Suggest & Guide ----------------
    def _run_ai_button_create(self) -> None:
        prompt = self.ai_prompt_edit.text().strip()
        if not prompt:
            return
        self.ai_gen_btn.setEnabled(False)
        self.ai_gen_btn.setText("⏳ Suche & prüfe…")
        self._ai_worker = AiSuggestWorker(prompt)
        self._ai_worker.finished_ok.connect(self._on_ai_suggestion)
        self._ai_worker.finished_err.connect(self._on_ai_error)
        self._ai_worker.start()

    def _apply_candidate_to_editor(self, btn: dict[str, Any]) -> None:
        self.label_edit.setText(btn.get("label", "Button"))
        self.subtitle_edit.setText(btn.get("subtitle", ""))
        self.icon_edit.setText(btn.get("icon", "⚡"))
        self.icon_path_edit.setText(btn.get("icon_path", ""))
        self._selected_color = btn.get("color", "#2563eb")
        self._update_color_btn_style()
        idx = self.action_type_combo.findData(btn.get("action_type", "hotkey"))
        self.action_type_combo.setCurrentIndex(max(0, idx))
        self.action_value_edit.setText(btn.get("action_value", ""))
        self._refresh_editor_icon_preview()

    def _on_ai_suggestion(self, result: dict[str, Any]) -> None:
        self.ai_gen_btn.setEnabled(True)
        self.ai_gen_btn.setText("✨ Suchen & Vorschlagen")
        btn = result["button"]
        candidates = result.get("candidates") or []
        guide = result.get("guide")
        meta = result.get("meta", {})

        self.ai_candidates_combo.blockSignals(True)
        self.ai_candidates_combo.clear()
        for cand in candidates:
            title = f"{cand.get('icon', '⚡')} {cand.get('label', '')} [{cand.get('source', '')}] — {cand.get('action_value', '')[:45]}"
            self.ai_candidates_combo.addItem(title, cand)
        self.ai_candidates_combo.blockSignals(False)
        self.candidates_row_widget.setVisible(len(candidates) > 0)

        if isinstance(guide, dict) and guide.get("steps"):
            self.guide_title_lbl.setText(f"🌵 {guide.get('title', 'Hinweis')}")
            self.guide_body_lbl.setText("\n".join(str(s) for s in guide["steps"]))
            self.guide_frame.setVisible(True)
        else:
            self.guide_frame.setVisible(False)

        self._apply_candidate_to_editor(btn)
        self.ai_preview_hint.setText("⚡ Vorschau geladen — vor dem Speichern anpassbar")
        engine = "Needle 3 + Suche" if meta.get("used_needle3") else "Suche"
        self._append_log(f"Cactus KI ({engine}): „{btn.get('label')}“ geladen (noch nicht gespeichert)")

    def _on_candidate_selected(self) -> None:
        cand = self.ai_candidates_combo.currentData()
        if isinstance(cand, dict):
            self._apply_candidate_to_editor(cand)

    def _refresh_editor_icon_preview(self) -> None:
        draft = {
            "action_type": self.action_type_combo.currentData(),
            "action_value": self.action_value_edit.text().strip(),
            "icon_path": self.icon_path_edit.text().strip(),
            "label": self.label_edit.text().strip(),
        }
        png = extract_button_icon_png(draft, size=48)
        if png:
            qim = QImage.fromData(png, "PNG")
            if not qim.isNull():
                self.icon_preview_lbl.setPixmap(
                    QPixmap.fromImage(qim).scaled(26, 26, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )
                return
        self.icon_preview_lbl.setPixmap(QPixmap())
        self.icon_preview_lbl.setText(self.icon_edit.text().strip() or "⚡")

    def _on_ai_error(self, msg: str) -> None:
        self.ai_gen_btn.setEnabled(True)
        self.ai_gen_btn.setText("✨ Suchen & Vorschlagen")
        self._append_log(f"KI-Fehler: {msg}")

    def _update_color_btn_style(self) -> None:
        self.color_btn.setStyleSheet(
            f"background-color: {self._selected_color}; color: #ffffff; border: 1px solid #94a3b8; border-radius: 8px; padding: 7px 14px;"
        )

    def _pick_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._selected_color), self, "Button-Farbe wählen")
        if chosen.isValid():
            self._selected_color = chosen.name()
            self._update_color_btn_style()

    def _on_icon_preset(self) -> None:
        ico = self.icon_combo.currentData()
        if ico:
            self.icon_edit.setText(ico)
            self.icon_combo.setCurrentIndex(0)

    def _on_color_preset(self) -> None:
        col = self.color_preset.currentData()
        if col:
            self._selected_color = col
            self._update_color_btn_style()
            self.color_preset.setCurrentIndex(0)

    def _on_action_type_changed(self) -> None:
        atype = self.action_type_combo.currentData()
        self.capture_hotkey_btn.setVisible(atype == "hotkey")
        self.browse_app_btn.setVisible(atype == "app")

        self.preset_value_combo.blockSignals(True)
        self.preset_value_combo.clear()
        if atype == "media":
            self.preset_value_combo.setVisible(True)
            for label, val in [
                ("Vorlage…", ""),
                ("Play / Pause", "playpause"),
                ("Nächster Track", "nexttrack"),
                ("Vorheriger Track", "prevtrack"),
                ("Lauter", "volumeup"),
                ("Leiser", "volumedown"),
                ("Ton Stumm", "volumemute"),
            ]:
                self.preset_value_combo.addItem(label, val)
        elif atype == "page":
            self.preset_value_combo.setVisible(True)
            self.preset_value_combo.addItem("Seite wählen…", "")
            for p in self._pages:
                self.preset_value_combo.addItem(p.get("name", ""), p.get("id", ""))
        elif atype == "hotkey":
            self.preset_value_combo.setVisible(True)
            for label, val in [
                ("Vorlagen…", ""),
                ("Mic Mute (Ctrl+Shift+M)", "ctrl+shift+m"),
                ("Discord Deafen (Ctrl+Shift+D)", "ctrl+shift+d"),
                ("Screenshot (Win+Shift+S)", "win+shift+s"),
                ("Desktop zeigen (Win+D)", "win+d"),
                ("Task-Manager (Ctrl+Shift+Esc)", "ctrl+shift+esc"),
                ("OBS Aufnahme (F9)", "f9"),
                ("OBS Stream (F10)", "f10"),
            ]:
                self.preset_value_combo.addItem(label, val)
        else:
            self.preset_value_combo.setVisible(False)
        self.preset_value_combo.blockSignals(False)

    def _on_preset_value(self) -> None:
        val = self.preset_value_combo.currentData()
        if val:
            self.action_value_edit.setText(val)
            self.preset_value_combo.setCurrentIndex(0)

    def _browse_app_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Programm auswählen", "", "Programme (*.exe *.bat *.cmd *.lnk *.url);;Alle Dateien (*.*)")
        if path:
            self.action_value_edit.setText(path)
            if not self.icon_path_edit.text().strip():
                self.icon_path_edit.setText(path)

    def _browse_icon_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Icon / Anwendung wählen", "", "Icons & Programme (*.exe *.ico *.png *.jpg *.lnk);;Alle Dateien (*.*)")
        if path:
            self.icon_path_edit.setText(path)

    def _build_draft_button(self, existing: dict[str, Any] | None = None, row: int = 0, col: int = 0) -> dict[str, Any]:
        label = self.label_edit.text().strip() or "Button"
        atype = self.action_type_combo.currentData()
        avalue = self.action_value_edit.text().strip()
        if atype == "webcam" and not avalue:
            avalue = "open"
        btn_id = existing["id"] if existing else f"btn_{uuid.uuid4().hex[:8]}"
        return {
            "id": btn_id,
            "row": row,
            "col": col,
            "label": label,
            "subtitle": self.subtitle_edit.text().strip(),
            "icon": self.icon_edit.text().strip() or "⚡",
            "icon_path": self.icon_path_edit.text().strip(),
            "color": self._selected_color,
            "action_type": atype,
            "action_value": avalue,
        }

    def _save_to_next_free_or_new_page(self) -> None:
        page = self._current_page()
        new_btn = self._build_draft_button()
        res = add_button_with_auto_pagination(self._pages, new_btn, target_page_id=str(page.get("id")))
        self.config.set_pages(self._pages)
        self.server.broadcast_config_sync()
        self.ai_preview_hint.setText("")
        self.candidates_row_widget.setVisible(False)
        self.guide_frame.setVisible(False)
        self.ai_prompt_edit.clear()
        new_idx = next((i for i, p in enumerate(self._pages) if p.get("id") == res["page_id"]), self._current_page_idx)
        self._current_page_idx = new_idx
        self._selected_pos = (int(res["button"]["row"]), int(res["button"]["col"]))
        self._refresh_page_selector()
        self._refresh_grid()
        if res.get("created_page"):
            self._append_log(f"Deck voll → „{res['created_page']['name']}“ erstellt & „{new_btn['label']}“ hinzugefügt")
        else:
            self._append_log(f"Neu angelegt: {new_btn['icon']} {new_btn['label']}")

    def _save_current_button(self) -> None:
        page = self._current_page()
        r, c = self._selected_pos
        existing = self._find_slot_button(page, r, c)
        if self.ai_preview_hint.text() and existing is not None:
            self._save_to_next_free_or_new_page()
            return

        new_btn = self._build_draft_button(existing=existing, row=r, col=c)
        buttons = [b for b in page.get("buttons", []) if not (int(b.get("row", -1)) == r and int(b.get("col", -1)) == c)]
        buttons.append(new_btn)
        page["buttons"] = buttons
        self.config.set_pages(self._pages)
        self.server.broadcast_config_sync()
        self.ai_preview_hint.setText("")
        self.candidates_row_widget.setVisible(False)
        self.guide_frame.setVisible(False)
        self.ai_prompt_edit.clear()
        self._refresh_grid()
        self._append_log(f"Gespeichert & synchronisiert: {new_btn['icon']} {new_btn['label']}")

    def _clear_current_button(self) -> None:
        page = self._current_page()
        r, c = self._selected_pos
        page["buttons"] = [b for b in page.get("buttons", []) if not (int(b.get("row", -1)) == r and int(b.get("col", -1)) == c)]
        self.config.set_pages(self._pages)
        self.server.broadcast_config_sync()
        self._refresh_grid()
        self._load_selected_button_into_editor()
        self._append_log(f"Slot ({r + 1}, {c + 1}) geleert")

    def _test_current_button(self) -> None:
        btn = {
            "action_type": self.action_type_combo.currentData(),
            "action_value": self.action_value_edit.text().strip(),
        }
        res = self.server.actions.execute(btn)
        self._append_log(f"Test: {res.get('message') or res.get('error')}")

    # ---------------- QR Pairing & Server Events ----------------
    def _refresh_pairing_panel(self) -> None:
        ips = get_lan_ips()
        preferred = self.config.data.get("preferred_ip", "")
        self.ip_combo.blockSignals(True)
        self.ip_combo.clear()
        for ip in ips:
            self.ip_combo.addItem(ip, ip)
        if preferred and preferred in ips:
            self.ip_combo.setCurrentText(preferred)
        self.ip_combo.blockSignals(False)
        self._update_qr_code()

    def _on_ip_changed(self) -> None:
        ip = self.ip_combo.currentData()
        if ip:
            self.config.update({"preferred_ip": ip})
            self._update_qr_code()

    def _on_token_toggle(self, checked: bool) -> None:
        self.config.update({"require_token": bool(checked)})
        self._update_qr_code()

    def _regen_token(self) -> None:
        self.config.update({"pair_token": secrets.token_urlsafe(6)})
        self._update_qr_code()
        self._append_log("Neuer WLAN-Kopplungs-Token erstellt")

    def _current_pair_url(self) -> str:
        cfg = self.config.data
        ip = self.ip_combo.currentData() or get_lan_ips()[0]
        port = self.server.bound_https_port or int(cfg.get("https_port", 8443))
        if cfg.get("require_token", False):
            return f"https://{ip}:{port}/?token={cfg.get('pair_token', '')}"
        return f"https://{ip}:{port}/"

    def _update_qr_code(self) -> None:
        url = self._current_pair_url()
        self.url_edit.setText(url)
        self.qr_label.setPixmap(_make_qr_pixmap(url, 185))

    def _copy_pair_url(self) -> None:
        QApplication.clipboard().setText(self.url_edit.text())
        self._append_log("WLAN-URL in Zwischenablage kopiert")

    def _copy_obs_browser_url(self) -> None:
        port = self.server.bound_http_port or int(self.config.data.get("http_port", 8444))
        url = f"http://127.0.0.1:{port}/cam/view"
        QApplication.clipboard().setText(url)
        self._append_log(f"OBS Browser-Quelle kopiert: {url}")

    def _copy_mjpeg_url(self) -> None:
        port = self.server.bound_http_port or int(self.config.data.get("http_port", 8444))
        url = f"http://127.0.0.1:{port}/cam/stream"
        QApplication.clipboard().setText(url)
        self._append_log(f"MJPEG Stream-URL kopiert: {url}")

    def _show_apk_qr_dialog(self) -> None:
        ip = self.ip_combo.currentData() or get_lan_ips()[0]
        http_port = self.server.bound_http_port or int(self.config.data.get("http_port", 8444))
        apk_url = f"http://{ip}:{http_port}/download/PulseDeck.apk"
        dlg = QMessageBox(self)
        dlg.setWindowTitle("Android App (PulseDeck.apk) installieren")
        dlg.setText(f"Scanne diesen QR-Code oder öffne auf dem Android-Handy:\n{apk_url}")
        dlg.setIconPixmap(_make_qr_pixmap(apk_url, 220))
        dlg.exec()

    def _open_local_browser(self) -> None:
        cfg = self.config.data
        port = self.server.bound_https_port or int(cfg.get("https_port", 8443))
        token_qs = f"?token={cfg.get('pair_token', '')}" if cfg.get("require_token", False) else ""
        webbrowser.open(f"https://127.0.0.1:{port}/{token_qs}")

    def _open_webcam_app(self) -> None:
        cfg = self.config.data
        launch_or_focus_webcam_app(
            http_port=self.server.bound_http_port or int(cfg.get("http_port", 8444)),
            ipc_port=int(cfg.get("webcam_ipc_port", 8445)),
        )
        self._append_log("PC-Webcam-App geöffnet")

    def _test_phone_approval(self) -> None:
        self.server.send_approval_sync(
            "Antigravity Bestätigung (Test)",
            "Soll Antigravity mit dem nächsten Arbeitsschritt fortfahren?",
            source="Antigravity",
        )
        self._append_log("Bestätigungs-Anfrage ans Handy gesendet…")

    def _test_phone_notify(self) -> None:
        if self.server._loop and not self.server._loop.is_closed():
            import asyncio
            asyncio.run_coroutine_threadsafe(
                self.server._broadcast_json(
                    self.server.phone_sockets,
                    {"type": "toast_notify", "title": "Antigravity", "message": "Test-Benachrichtigung vom PC Studio!"},
                ),
                self.server._loop,
            )
            self._append_log("Benachrichtigung ans Handy gesendet")

    def _append_log(self, text: str) -> None:
        self.log_list.insertItem(0, text)
        while self.log_list.count() > 50:
            self.log_list.takeItem(self.log_list.count() - 1)

    def _on_server_event(self, ev: dict[str, Any]) -> None:
        etype = ev.get("type")
        if etype == "telemetry":
            t = ev["telemetry"]
            vol = f"{t['volume_percent']}%" if t.get("volume_percent") is not None else "--"
            mute_tag = " (Stumm)" if t.get("volume_muted") else ""
            cam_txt = f"Cam {t.get('webcam_fps', 0)} FPS" if t.get("webcam_active") else "Cam Bereit"
            self.tele_summary_lbl.setText(
                f"CPU {t['cpu_percent']}%  ·  RAM {t['ram_percent']}%  ·  Audio {vol}{mute_tag}  ·  {cam_txt}"
            )
            self._update_phone_badge(int(t.get("phone_count", 0)))
            if isinstance(t.get("game"), dict):
                self._refresh_game_tab(t["game"])
            if isinstance(t.get("spotify"), dict):
                self._refresh_spotify_tab(t["spotify"])
        elif etype in ("phone_connected", "phone_disconnected"):
            count = int(ev.get("phone_count", 0))
            self._update_phone_badge(count)
            verb = "verbunden" if etype == "phone_connected" else "getrennt"
            self._append_log(f"Handy {verb} ({ev.get('peer', '')})")
        elif etype == "button_triggered":
            btn = ev.get("button", {})
            res = ev.get("result", {})
            status = "OK" if res.get("ok") else res.get("error", "Fehler")
            self._append_log(f"Handy-Taste: {btn.get('icon', '')} {btn.get('label', '')} -> {status}")
        elif etype == "webcam_trigger":
            self._append_log("Handy hat Webcam-Modus aktiviert -> PC-Webcam-App gestartet")
        elif etype == "config_changed":
            self._pages = copy.deepcopy(self.config.data.get("pages", []))
            self._refresh_page_selector()
            self._refresh_grid()
            btn = ev.get("button", {})
            if btn:
                self._append_log(f"Vom Handy gespeichert: {btn.get('icon', '⚡')} {btn.get('label', '')}")
        elif etype == "preferences_changed":
            self._apply_theme_from_config()
            self._load_prefs_into_ui()
            self._append_log("Design / App-Einstellungen vom Handy übernommen")
        elif etype == "spotify_changed":
            sp = ev.get("spotify", {})
            if isinstance(sp, dict):
                self._refresh_spotify_tab(sp)
        elif etype == "approval_requested":
            apr = ev.get("approval", {})
            self._append_log(f"🔔 Bestätigung ans Handy: {apr.get('title', '')}")
        elif etype == "approval_resolved":
            apr = ev.get("approval", {})
            verdict = "✅ Bestätigt" if apr.get("status") == "approved" else "❌ Abgelehnt"
            note = f" ({apr.get('note')})" if apr.get("note") else ""
            self._append_log(f"{verdict}: {apr.get('title', '')}{note}")
        elif etype == "focus_window":
            self.showNormal()
            self.raise_()
            self.activateWindow()
        elif etype == "update_check_done":
            self._on_update_check_result(ev.get("result", {}), bool(ev.get("manual", False)))
        elif etype == "update_download_failed":
            err = str(ev.get("error") or "Unbekannter Fehler")
            self._append_log(f"Update-Download Fehler: {err}")
            cb = getattr(self, "_on_update_dl_fail_cb", None)
            if callable(cb):
                cb(err)
        elif etype == "quit_for_update":
            self._quit_app()
            QApplication.quit()

    def _check_updates_now(self, manual: bool = False) -> None:
        repo = str(self.config.data.get("preferences", {}).get("github_repo") or DEFAULT_GITHUB_REPO)

        def _worker() -> None:
            res = check_github_release(repo=repo, current_version=APP_VERSION)
            self.bridge.event_received.emit({"type": "update_check_done", "result": res, "manual": manual})

        threading.Thread(target=_worker, name="PulseDeckUpdater", daemon=True).start()

    def _on_update_check_result(self, res: dict[str, Any], manual: bool) -> None:
        if not res.get("ok"):
            if manual:
                QMessageBox.information(
                    self,
                    "Update-Prüfung",
                    f"Aktuelle Version: v{APP_VERSION}\nGitHub-Release noch nicht erreichbar ({res.get('error', 'Offline')}).",
                )
            return

        if not res.get("update_available"):
            if manual:
                QMessageBox.information(
                    self,
                    "Alles aktuell",
                    f"Du nutzt bereits die aktuellste PulseDeck Version (v{APP_VERSION}).",
                )
            return

        # Mandatory Update Dialog
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Pflicht-Update verfügbar: v{res.get('latest_version', '')}")
        dlg.setModal(True)
        dlg.setMinimumWidth(460)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)

        head = QLabel(f"🔄 Neues PulseDeck Pflicht-Update: v{res.get('latest_version', '')}")
        head.setStyleSheet("font-size: 16px; font-weight: 800; color: #2dd4bf;")
        lay.addWidget(head)

        info = QLabel(
            f"Deine Version: v{APP_VERSION} → Neu: v{res.get('latest_version', '')}\n\n"
            "Dieses Update muss installiert werden, damit PC Studio und Android-App kompatibel bleiben."
        )
        info.setWordWrap(True)
        lay.addWidget(info)

        if res.get("notes"):
            notes_lbl = QLabel(str(res["notes"])[:400])
            notes_lbl.setWordWrap(True)
            notes_lbl.setStyleSheet("background: rgba(255,255,255,0.05); padding: 8px; border-radius: 8px;")
            lay.addWidget(notes_lbl)

        status_lbl = QLabel("")
        lay.addWidget(status_lbl)

        inst_btn = QPushButton("⬇ Update herunterladen & installieren")
        inst_btn.setObjectName("Primary")
        lay.addWidget(inst_btn)

        def _start_install() -> None:
            setup_url = str(res.get("setup_url") or "")
            if not setup_url:
                webbrowser.open(str(res.get("html_url") or "https://github.com"))
                return
            inst_btn.setEnabled(False)
            inst_btn.setText("⏳ Lade Setup-Installer…")
            status_lbl.setText("Download läuft…")

            def _on_fail(err_msg: str) -> None:
                inst_btn.setEnabled(True)
                inst_btn.setText("⬇ Update herunterladen & installieren")
                status_lbl.setText(f"❌ Download fehlgeschlagen: {err_msg}")
                status_lbl.setStyleSheet("color: #f87171;")

            self._on_update_dl_fail_cb = _on_fail

            def _dl() -> None:
                try:
                    download_and_launch_installer(setup_url)
                    self.bridge.event_received.emit({"type": "quit_for_update"})
                except Exception as exc:
                    self.bridge.event_received.emit({"type": "update_download_failed", "error": str(exc)})

            threading.Thread(target=_dl, daemon=True).start()

        inst_btn.clicked.connect(_start_install)
        if dlg.exec() == QDialog.DialogCode.Rejected:
            # Mandatory: close app cleanly if user refuses mandatory update
            self._quit_app()
            QApplication.quit()

    def _uninstall_pulsedeck(self) -> None:
        ans = QMessageBox.question(
            self,
            "PulseDeck deinstallieren",
            "Möchtest du PulseDeck Studio, PulseDeck Webcam und den PulseDeck Camera Treiber wirklich deinstallieren?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        res = run_pulse_uninstaller()
        if res.get("mode") == "inno_uninstaller":
            self._quit_app()
            QApplication.quit()
        else:
            QMessageBox.information(self, "Deinstallation", str(res.get("message") or "Treiber & Cache entfernt."))

    def _update_phone_badge(self, count: int) -> None:
        if count > 0:
            self.phone_badge.setText(f"📱 {count} Handy(s) verbunden")
            self.phone_badge.setStyleSheet(
                "background: rgba(45, 212, 191, 0.16); color:#5eead4; border: 1px solid rgba(45, 212, 191, 0.45); border-radius:10px; padding:8px 10px; font-weight:700;"
            )
        else:
            self.phone_badge.setText("📱 0 Handy(s) verbunden")
            self.phone_badge.setStyleSheet(
                "background: rgba(255, 255, 255, 0.05); color:#8a94a3; border: 1px solid rgba(255, 255, 255, 0.1); border-radius:10px; padding:8px 10px; font-weight:600;"
            )


def _focus_existing_instance(http_port: int) -> bool:
    """If PulseDeck Studio is already running on http_port, bring it to foreground instead of crashing on bind."""
    import http.client

    try:
        conn = http.client.HTTPConnection("127.0.0.1", http_port, timeout=1.2)
        conn.request("GET", "/api/status")
        resp = conn.getresponse()
        resp.read()
        ok = resp.status == 200
        conn.close()
        if not ok:
            return False

        conn2 = http.client.HTTPConnection("127.0.0.1", http_port, timeout=1.2)
        conn2.request("POST", "/api/focus", body=b"{}", headers={"Content-Type": "application/json"})
        resp2 = conn2.getresponse()
        resp2.read()
        conn2.close()
        return resp2.status == 200
    except Exception:
        return False


def run_configurator() -> int:
    """Start the PulseDeck server thread and PySide6 PC Studio 2.0 window."""
    from pulsedeck.virtual_cam import ensure_native_vcam_registered

    config = ConfigManager()
    http_port = int(config.data.get("http_port", 8444))
    app = QApplication.instance() or QApplication(sys.argv)
    if _focus_existing_instance(http_port):
        return 0

    _studio_mutex = None
    if sys.platform == "win32":
        try:
            import ctypes
            _studio_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "PulseDeckStudioMutex")
        except Exception:
            _studio_mutex = None

    ensure_native_vcam_registered()
    app.setQuitOnLastWindowClosed(False)

    server = PulseDeckServer(config=config)
    server_thread = ServerThread(server)
    try:
        server_thread.start()
    except OSError as exc:
        QMessageBox.critical(None, "PulseDeck Startfehler", f"Server-Port konnte nicht gebunden werden:\n{exc}")
        return 1

    win = ConfiguratorWindow(config=config, server=server, server_thread=server_thread)
    win.show()
    return app.exec()
