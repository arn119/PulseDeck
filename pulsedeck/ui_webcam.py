"""PySide6 PC Webcam Receiver, Lag-Free Canvas, Virtual-Cam & Driver Installer Manager."""

from __future__ import annotations

import asyncio
import datetime
import json
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

from aiohttp import ClientSession, WSMsgType
from PySide6.QtCore import QObject, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from pulsedeck.config import BUNDLE_ROOT, DATA_ROOT, default_webcam_settings
from pulsedeck.virtual_cam import VirtualCamController, ensure_native_vcam_registered, launch_obs_winget_installer

ASSETS_DIR = BUNDLE_ROOT / "assets"
SNAPSHOT_DIR = DATA_ROOT / "snapshots"

WEBCAM_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #06080b;
    color: #e2e8f0;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#ControlPanel {
    background-color: #0b101b;
    border-left: 1px solid rgba(255, 255, 255, 0.08);
}
QComboBox {
    background-color: #111827;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 5px 10px;
    color: #f8fafc;
}
QPushButton {
    background-color: #182235;
    border: 1px solid #2b3952;
    border-radius: 8px;
    padding: 7px 10px;
    color: #f8fafc;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #24334d;
}
QPushButton#StreamBtn {
    background-color: #7c3aed;
    border-color: #a78bfa;
}
QPushButton#StartBtn {
    background-color: #be123c;
    border-color: #fb7185;
}
QPushButton#PrimaryBtn {
    background-color: #2563eb;
    border-color: #60a5fa;
}
QPushButton#DemoBtn {
    background-color: #0f766e;
    border-color: #2dd4bf;
}
QLabel#Section {
    font-weight: 700;
    color: #38bdf8;
    margin-top: 6px;
}
"""


class WebcamSignals(QObject):
    """Signals marshaling frames, settings, and IPC wakeups to the Qt thread."""

    frame_available = Signal()
    status_received = Signal(dict)
    settings_received = Signal(dict)
    show_requested = Signal()


class VideoCanvasWidget(QWidget):
    """Zero-allocation hardware-scaled QImage video surface."""

    def __init__(self, placeholder: str = "") -> None:
        super().__init__()
        self._image: QImage | None = None
        self._placeholder = placeholder
        self.setMinimumSize(320, 220)

    def set_image(self, image: QImage | None) -> None:
        self._image = image
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#000000"))
        if self._image is None or self._image.isNull():
            painter.setPen(QColor("#94a3b8"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._placeholder)
            return

        # Keep FastTransformation during live playback to avoid 30-50ms CPU scaling lag
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        img_w = self._image.width()
        img_h = self._image.height()
        if img_w <= 0 or img_h <= 0:
            return
        scale = min(self.width() / img_w, self.height() / img_h)
        draw_w = int(img_w * scale)
        draw_h = int(img_h * scale)
        x = (self.width() - draw_w) // 2
        y = (self.height() - draw_h) // 2
        painter.drawImage(QRect(x, y, draw_w, draw_h), self._image)


class ViewerWsClient:
    """Background asyncio client connected to PulseDeck host /ws/viewer with latest-frame conflation."""

    def __init__(self, http_port: int, signals: WebcamSignals) -> None:
        self.http_port = http_port
        self.signals = signals
        self._loop: asyncio.AbstractEventLoop | None = None
        self._ws: Any = None
        self._stop = False
        self._frame_lock = threading.Lock()
        self._pending_jpeg: bytes | None = None
        self._notified = False
        self._thread = threading.Thread(target=self._run, name="PulseDeckWebcamWS", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop = True
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(lambda: None)

    def pop_latest_frame(self) -> bytes | None:
        """Atomically take the newest unrendered frame, dropping stale intermediate frames."""
        with self._frame_lock:
            jpeg = self._pending_jpeg
            self._pending_jpeg = None
            self._notified = False
            return jpeg

    def send_json(self, payload: dict[str, Any]) -> None:
        if not self._loop or self._loop.is_closed() or not self._ws or self._ws.closed:
            return
        asyncio.run_coroutine_threadsafe(self._ws.send_str(json.dumps(payload)), self._loop)

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._connect_loop())
        finally:
            loop.close()

    async def _connect_loop(self) -> None:
        url = f"http://127.0.0.1:{self.http_port}/ws/viewer"
        while not self._stop:
            try:
                async with ClientSession() as session:
                    async with session.ws_connect(url, max_msg_size=8 * 1024 * 1024, heartbeat=20) as ws:
                        self._ws = ws
                        self.signals.status_received.emit({"host_connected": True})
                        async for msg in ws:
                            if self._stop:
                                break
                            if msg.type == WSMsgType.BINARY:
                                emit_now = False
                                with self._frame_lock:
                                    self._pending_jpeg = msg.data
                                    if not self._notified:
                                        self._notified = True
                                        emit_now = True
                                if emit_now:
                                    self.signals.frame_available.emit()
                            elif msg.type == WSMsgType.TEXT:
                                try:
                                    data = json.loads(msg.data)
                                except json.JSONDecodeError:
                                    continue
                                mtype = data.get("type")
                                if mtype == "init":
                                    self.signals.settings_received.emit(data.get("settings", {}))
                                    self.signals.status_received.emit(data)
                                elif mtype == "webcam_settings":
                                    self.signals.settings_received.emit(data.get("settings", {}))
                                elif mtype == "status":
                                    self.signals.status_received.emit(data)
            except Exception:
                self.signals.status_received.emit({"host_connected": False, "webcam_active": False, "fps": 0.0})
            self._ws = None
            await asyncio.sleep(1.2)


class IpcWakeListener:
    """Listens on localhost TCP so pressing Webcam on the phone raises this window."""

    def __init__(self, port: int, signals: WebcamSignals) -> None:
        self.port = port
        self.signals = signals
        self._stop = False
        self._sock: socket.socket | None = None
        self._thread = threading.Thread(target=self._run, name="PulseDeckWebcamIPC", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop = True
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass

    def _run(self) -> None:
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", self.port))
            srv.listen(5)
            srv.settimeout(1.0)
            self._sock = srv
        except OSError:
            return

        while not self._stop:
            try:
                conn, _ = srv.accept()
                with conn:
                    data = conn.recv(64).decode("utf-8", errors="ignore").strip()
                    if data == "SHOW":
                        self.signals.show_requested.emit()
            except socket.timeout:
                continue
            except OSError:
                break


class DriverInstallerDialog(QDialog):
    """Installations-Manager für DirectShow Virtual Camera (Discord / Teams / Zoom)."""

    def __init__(self, parent: QWidget, vcam: VirtualCamController) -> None:
        super().__init__(parent)
        self.vcam = vcam
        self.setWindowTitle("PulseDeck Virtual-Cam Installations-Manager")
        self.setMinimumSize(540, 420)
        self.setStyleSheet(WEBCAM_STYLESHEET)

        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.setContentsMargins(18, 18, 18, 18)

        head = QLabel("🎥 Virtual Webcam für Discord, Teams & Zoom")
        head.setStyleSheet("font-size: 16px; font-weight: 800; color: #f8fafc;")
        lay.addWidget(head)

        info = QLabel(
            "PulseDeck bringt jetzt seinen eigenen DirectShow-Treiber („PulseDeck Camera“) mit — "
            "genau wie Camo Studio funktioniert deine Handy-Webcam damit direkt in Discord, Zoom, Teams & Chrome "
            "komplett OHNE OBS Studio!\n\n"
            "Optional kannst du bei Bedarf zusätzlich OBS Virtual Camera installieren."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #cbd5e1;")
        lay.addWidget(info)

        self.status_box = QLabel()
        self.status_box.setWordWrap(True)
        self.status_box.setStyleSheet(
            "background:#0f172a; border:1px solid #334155; border-radius:10px; padding:10px; color:#e2e8f0;"
        )
        lay.addWidget(self.status_box)

        btn_row = QHBoxLayout()
        install_pd_btn = QPushButton("📷 PulseDeck Camera direkt aktivieren")
        install_pd_btn.setObjectName("PrimaryBtn")
        install_pd_btn.clicked.connect(self._on_install_pulsedeck_cam)
        install_obs_btn = QPushButton("⬇ OBS per winget (Optional)")
        install_obs_btn.clicked.connect(self._on_install_obs)
        refresh_btn = QPushButton("🔄 Prüfen")
        refresh_btn.clicked.connect(self._refresh)
        btn_row.addWidget(install_pd_btn)
        btn_row.addWidget(install_obs_btn)
        btn_row.addWidget(refresh_btn)
        lay.addLayout(btn_row)

        steps = QLabel(
            "So nutzt du PulseDeck direkt in Discord (wie Camo Studio):\n"
            "1. Unten „🎥 Virtual-Cam aktiv“ anhaken (standardmäßig aktiv!).\n"
            "2. In Discord → Einstellungen → Sprach- & Video → Kamera „PulseDeck Camera“ wählen.\n"
            "3. Fertig! Funktioniert sogar gleichzeitig neben laufendem OBS ohne Konflikt."
        )
        steps.setWordWrap(True)
        steps.setStyleSheet("color: #94a3b8; font-size: 12px;")
        lay.addWidget(steps)

        close_btn = QPushButton("Schließen")
        close_btn.clicked.connect(self.accept)
        lay.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
        self._refresh()

    def _on_install_pulsedeck_cam(self) -> None:
        res = ensure_native_vcam_registered(force=True)
        self._refresh()
        if res.get("ok"):
            self.status_box.setText(self.status_box.text() + f"\n\n✅ PulseDeck Camera aktiviert ({res.get('dll_path', '')})")
        else:
            self.status_box.setText(f"❌ Fehler beim Aktivieren: {res.get('error', 'Unbekannt')}")

    def _on_install_obs(self) -> None:
        ok = launch_obs_winget_installer()
        if ok:
            self.status_box.setText(
                "⏳ winget-Setup gestartet (PowerShell-Fenster prüfen & ggf. Administratorrechte bestätigen).\n"
                "Klicke danach auf „🔄 Prüfen“."
            )
        else:
            self.status_box.setText("❌ PowerShell/winget konnte nicht gestartet werden.")

    def _refresh(self) -> None:
        d = self.vcam.refresh_drivers()
        pd_txt = "✅ Aktiv (Direkt in Discord / Zoom / Teams)" if d.get("has_pulsedeck_cam") else "❌ Nicht registriert"
        obs_txt = "✅ Installiert" if d["has_obs_virtual_cam"] else "Optional / Nicht installiert"
        devs = ", ".join(d["detected_devices"]) if d["detected_devices"] else "Keine DirectShow Virtual-Cams gefunden"
        self.status_box.setText(
            f"PulseDeck Camera (wie Camo Studio): {pd_txt}\n"
            f"OBS Virtual Camera: {obs_txt}\n"
            f"Erkannte Video-Geräte: {devs}\n"
            f"Aktiver Modus: {'Direkte Discord/System Virtual-Cam' if d['ready_for_discord'] else 'Demo-Modus'}"
        )


class DiscordDemoDialog(QDialog):
    """Live-Demo Vorschau, wie Discord / Video-Apps den NV12 Virtual-Cam Stream empfangen."""

    def __init__(self, parent: QWidget, vcam: VirtualCamController) -> None:
        super().__init__(parent)
        self.vcam = vcam
        self.setWindowTitle("Discord Virtual-Cam Demo-Vorschau")
        self.setMinimumSize(600, 440)
        self.setStyleSheet(WEBCAM_STYLESHEET)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(QLabel("App-Kameraquelle:"))
        combo = QComboBox()
        if vcam.drivers.get("has_pulsedeck_cam"):
            combo.addItem("PulseDeck Camera (Direkt in Discord / Teams / Zoom aktiv!)")
        if vcam.drivers.get("has_obs_virtual_cam"):
            combo.addItem("OBS Virtual Camera (System-Treiber erkannt)")
        combo.addItem("PulseDeck Virtual Camera (Demo — NV12 Shared Memory)")
        top.addWidget(combo, stretch=1)
        lay.addLayout(top)

        self.canvas = VideoCanvasWidget("Warte auf aktiven Kamera-Stream für Virtual-Cam Demo…")
        lay.addWidget(self.canvas, stretch=1)

        self.meta_lbl = QLabel("Format: NV12 | 0 Frames")
        self.meta_lbl.setStyleSheet("font-family: Consolas, monospace; color: #2dd4bf;")
        lay.addWidget(self.meta_lbl)
        self._last_meta_t = 0.0

    def push_preview(self, img: QImage | None) -> None:
        if not self.isVisible():
            return
        if img is not None:
            self.canvas.set_image(img)
        now = time.monotonic()
        if now - self._last_meta_t >= 0.35:
            self._last_meta_t = now
            st = self.vcam.status()
            w, h = st.get("resolution", (0, 0))
            self.meta_lbl.setText(
                f"Modus: {st['mode'].upper()} | Format: NV12 | {w}×{h} | {st['fps']} FPS | Frames: {st['frames_pushed']}"
            )


def _load_icon() -> QIcon:
    for name in ("phonebox.ico", "pulsedeck.ico", "icon_512.png"):
        path = ASSETS_DIR / name
        if path.exists():
            return QIcon(str(path))
    return QIcon()


class WebcamWindow(QMainWindow):
    """Separate PC Webcam Receiver, Low-Latency Renderer, and Virtual-Cam Control Window."""

    def __init__(self, http_port: int = 8444, ipc_port: int = 8445) -> None:
        super().__init__()
        self.http_port = http_port
        self.ipc_port = ipc_port
        self._settings = default_webcam_settings()
        self._latest_jpeg: bytes | None = None
        self._syncing_ui = False
        self._stream_mode = False

        self.vcam = VirtualCamController()
        self._demo_dialog: DiscordDemoDialog | None = None

        self.setWindowTitle("PulseDeck Webcam — Lag-Free WLAN Kamera & Virtual-Cam Studio")
        self.setWindowIcon(_load_icon())
        self.resize(1140, 700)
        self.setStyleSheet(WEBCAM_STYLESHEET)

        self.signals = WebcamSignals()
        self.signals.frame_available.connect(self._consume_latest_frame)
        self.signals.status_received.connect(self._on_status)
        self.signals.settings_received.connect(self._apply_settings_to_ui)
        self.signals.show_requested.connect(self._bring_to_front)

        self._build_ui()

        self.ws_client = ViewerWsClient(http_port=self.http_port, signals=self.signals)
        self.ws_client.start()
        self.ipc = IpcWakeListener(port=self.ipc_port, signals=self.signals)
        self.ipc.start()

        self._vcam_timer = QTimer(self)
        self._vcam_timer.setInterval(700)
        self._vcam_timer.timeout.connect(self._refresh_vcam_badge)
        self._vcam_timer.start()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        stage = QWidget()
        stage_layout = QVBoxLayout(stage)
        stage_layout.setContentsMargins(0, 0, 0, 0)
        stage_layout.setSpacing(0)

        self.video_canvas = VideoCanvasWidget(
            "Warte auf Handy-Kamera über WLAN…\n\nTippe in PulseDeck auf 📹 Webcam\noder klicke rechts auf „Handy-Kamera Start“."
        )
        self.video_canvas.mouseDoubleClickEvent = lambda _e: self._toggle_stream_mode()  # type: ignore[method-assign]
        stage_layout.addWidget(self.video_canvas, stretch=1)

        self.status_bar_widget = QFrame()
        self.status_bar_widget.setStyleSheet("background:#0b101b; border-top:1px solid rgba(255,255,255,0.08);")
        sbox = QHBoxLayout(self.status_bar_widget)
        sbox.setContentsMargins(12, 6, 12, 6)
        self.conn_lbl = QLabel("● Verbinde mit PulseDeck Host…")
        self.fps_lbl = QLabel("0.0 FPS | --")
        self.fps_lbl.setStyleSheet("font-family: Consolas, monospace; color: #94a3b8;")
        sbox.addWidget(self.conn_lbl)
        sbox.addStretch()
        sbox.addWidget(self.fps_lbl)
        stage_layout.addWidget(self.status_bar_widget)

        main_layout.addWidget(stage, stretch=1)

        # Scrollable Sidebar for smaller laptops
        self.control_panel = QFrame()
        self.control_panel.setObjectName("ControlPanel")
        self.control_panel.setFixedWidth(365)
        panel_outer = QVBoxLayout(self.control_panel)
        panel_outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        cbox = QVBoxLayout(inner)
        cbox.setContentsMargins(14, 14, 16, 14)
        cbox.setSpacing(8)

        title = QLabel("📹 Kamera-Steuerung")
        title.setStyleSheet("font-size: 17px; font-weight: 800; color: #f8fafc;")
        cbox.addWidget(title)

        top_btns = QHBoxLayout()
        start_btn = QPushButton("📱 Handy-Kamera Start")
        start_btn.setObjectName("StartBtn")
        start_btn.clicked.connect(lambda: self.ws_client.send_json({"type": "webcam_start"}))
        stop_btn = QPushButton("⏹ Stop")
        stop_btn.clicked.connect(lambda: self.ws_client.send_json({"type": "webcam_stop"}))
        top_btns.addWidget(start_btn)
        top_btns.addWidget(stop_btn)
        cbox.addLayout(top_btns)

        cbox.addWidget(self._section_label("Handy-Kamera (WLAN)"))

        row_face = QHBoxLayout()
        row_face.addWidget(QLabel("Linse:"))
        self.facing_combo = QComboBox()
        self.facing_combo.addItem("Rückkamera", "environment")
        self.facing_combo.addItem("Frontkamera (Selfie)", "user")
        self.facing_combo.currentIndexChanged.connect(self._emit_settings)
        row_face.addWidget(self.facing_combo, stretch=1)
        cbox.addLayout(row_face)

        row_res = QHBoxLayout()
        row_res.addWidget(QLabel("Auflösung:"))
        self.res_combo = QComboBox()
        for r in ("480p", "720p", "1080p"):
            self.res_combo.addItem(r, r)
        self.res_combo.currentIndexChanged.connect(self._emit_settings)
        row_res.addWidget(self.res_combo, stretch=1)
        cbox.addLayout(row_res)

        row_fps = QHBoxLayout()
        row_fps.addWidget(QLabel("Bildrate:"))
        self.fps_combo = QComboBox()
        for f in (15, 24, 30, 60):
            self.fps_combo.addItem(f"{f} FPS", f)
        self.fps_combo.currentIndexChanged.connect(self._emit_settings)
        row_fps.addWidget(self.fps_combo, stretch=1)
        cbox.addLayout(row_fps)

        self.zoom_lbl, self.zoom_slider = self._make_slider("Digital-Zoom", 10, 40, 10)
        cbox.addWidget(self.zoom_lbl)
        cbox.addWidget(self.zoom_slider)

        toggles = QHBoxLayout()
        self.torch_chk = QCheckBox("🔦 Licht")
        self.torch_chk.toggled.connect(self._emit_settings)
        self.pause_chk = QCheckBox("⏸ Einfrieren")
        self.pause_chk.toggled.connect(self._emit_settings)
        toggles.addWidget(self.torch_chk)
        toggles.addWidget(self.pause_chk)
        cbox.addLayout(toggles)

        cbox.addWidget(self._section_label("Bild & Ausrichtung"))

        orient = QHBoxLayout()
        self.mirror_chk = QCheckBox("Spiegeln")
        self.mirror_chk.toggled.connect(self._emit_settings)
        self.flip_chk = QCheckBox("Kopfstand")
        self.flip_chk.toggled.connect(self._emit_settings)
        orient.addWidget(self.mirror_chk)
        orient.addWidget(self.flip_chk)
        cbox.addLayout(orient)

        row_rot = QHBoxLayout()
        row_rot.addWidget(QLabel("Rotation:"))
        self.rot_combo = QComboBox()
        for deg in (0, 90, 180, 270):
            self.rot_combo.addItem(f"{deg}°", deg)
        self.rot_combo.currentIndexChanged.connect(self._emit_settings)
        row_rot.addWidget(self.rot_combo, stretch=1)
        cbox.addLayout(row_rot)

        self.bright_lbl, self.bright_slider = self._make_slider("Helligkeit", 40, 180, 100)
        cbox.addWidget(self.bright_lbl)
        cbox.addWidget(self.bright_slider)

        self.contrast_lbl, self.contrast_slider = self._make_slider("Kontrast", 40, 180, 100)
        cbox.addWidget(self.contrast_lbl)
        cbox.addWidget(self.contrast_slider)

        self.sat_lbl, self.sat_slider = self._make_slider("Sättigung", 0, 200, 100)
        cbox.addWidget(self.sat_lbl)
        cbox.addWidget(self.sat_slider)

        reset_btn = QPushButton("↺ Bildwerte zurücksetzen")
        reset_btn.clicked.connect(self._reset_image_controls)
        cbox.addWidget(reset_btn)

        # Virtual Cam for Discord / Teams / Chrome (native Camo-style DirectShow camera!)
        cbox.addWidget(self._section_label("Virtual Cam (Discord / Teams / Zoom)"))

        self.vcam_chk = QCheckBox("🎥 PulseDeck Camera aktiv (Direkt in Discord)")
        self.vcam_chk.setChecked(True)
        self.vcam_chk.toggled.connect(self._toggle_vcam)
        cbox.addWidget(self.vcam_chk)

        row_vmode = QHBoxLayout()
        row_vmode.addWidget(QLabel("Ausgabe:"))
        self.vcam_mode_combo = QComboBox()
        self.vcam_mode_combo.addItem("Auto (PulseDeck Camera direkt — wie Camo)", "auto")
        self.vcam_mode_combo.addItem("PulseDeck Camera (Nur Direkt-Treiber)", "pulsedeck")
        self.vcam_mode_combo.addItem("OBS Virtual Camera (Legacy-Modus)", "obs_direct")
        self.vcam_mode_combo.addItem("Nur Demo-Vorschau", "demo")
        self.vcam_mode_combo.currentIndexChanged.connect(self._on_vcam_mode_changed)
        row_vmode.addWidget(self.vcam_mode_combo, stretch=1)
        cbox.addLayout(row_vmode)

        self.vcam_status_lbl = QLabel()
        self.vcam_status_lbl.setWordWrap(True)
        self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #94a3b8;")
        cbox.addWidget(self.vcam_status_lbl)

        vcam_row = QHBoxLayout()
        demo_btn = QPushButton("🧪 Demo-Vorschau")
        demo_btn.setObjectName("DemoBtn")
        demo_btn.clicked.connect(self._open_demo_preview)
        inst_btn = QPushButton("📦 Treiber-Setup")
        inst_btn.clicked.connect(self._open_installer_manager)
        vcam_row.addWidget(demo_btn)
        vcam_row.addWidget(inst_btn)
        cbox.addLayout(vcam_row)

        # Auto-start native PulseDeck Virtual Camera immediately when Webcam window opens
        self.vcam.start()

        cbox.addWidget(self._section_label("Streaming & OBS"))

        stream_btn = QPushButton("🎬 Stream-Modus (Rahmenlos)")
        stream_btn.setObjectName("StreamBtn")
        stream_btn.clicked.connect(self._toggle_stream_mode)
        cbox.addWidget(stream_btn)

        obs_row = QHBoxLayout()
        obs_view_btn = QPushButton("📋 OBS Browser-URL")
        obs_view_btn.clicked.connect(lambda: self._copy_url(f"http://127.0.0.1:{self.http_port}/cam/view"))
        obs_mjpeg_btn = QPushButton("📋 MJPEG URL")
        obs_mjpeg_btn.clicked.connect(lambda: self._copy_url(f"http://127.0.0.1:{self.http_port}/cam/stream"))
        obs_row.addWidget(obs_view_btn)
        obs_row.addWidget(obs_mjpeg_btn)
        cbox.addLayout(obs_row)

        snap_btn = QPushButton("📸 Snapshot speichern")
        snap_btn.clicked.connect(self._save_snapshot)
        cbox.addWidget(snap_btn)

        cbox.addStretch()
        scroll.setWidget(inner)
        panel_outer.addWidget(scroll)
        main_layout.addWidget(self.control_panel)
        self._refresh_vcam_badge()

    @staticmethod
    def _section_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("Section")
        return lbl

    def _make_slider(self, name: str, lo: int, hi: int, default: int) -> tuple[QLabel, QSlider]:
        lbl = QLabel(f"{name}: {default / 100:.2f}×" if "Zoom" in name else f"{name}: {default}%")
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(default)
        slider.valueChanged.connect(self._emit_settings)
        return lbl, slider

    def _update_slider_labels(self) -> None:
        self.zoom_lbl.setText(f"Digital-Zoom: {self.zoom_slider.value() / 10:.1f}×")
        self.bright_lbl.setText(f"Helligkeit: {self.bright_slider.value()}%")
        self.contrast_lbl.setText(f"Kontrast: {self.contrast_slider.value()}%")
        self.sat_lbl.setText(f"Sättigung: {self.sat_slider.value()}%")

    def _emit_settings(self) -> None:
        self._update_slider_labels()
        if self._syncing_ui:
            return
        patch = {
            "facing": self.facing_combo.currentData(),
            "resolution": self.res_combo.currentData(),
            "fps": self.fps_combo.currentData(),
            "zoom": round(self.zoom_slider.value() / 10.0, 1),
            "torch": self.torch_chk.isChecked(),
            "paused": self.pause_chk.isChecked(),
            "mirror": self.mirror_chk.isChecked(),
            "flip": self.flip_chk.isChecked(),
            "rotate": self.rot_combo.currentData(),
            "brightness": round(self.bright_slider.value() / 100.0, 2),
            "contrast": round(self.contrast_slider.value() / 100.0, 2),
            "saturation": round(self.sat_slider.value() / 100.0, 2),
        }
        self._settings.update(patch)
        self.ws_client.send_json({"type": "webcam_settings", "settings": patch})

    def _apply_settings_to_ui(self, settings: dict[str, Any]) -> None:
        if not settings:
            return
        self._syncing_ui = True
        self._settings.update(settings)
        self.facing_combo.setCurrentIndex(max(0, self.facing_combo.findData(settings.get("facing", "environment"))))
        self.res_combo.setCurrentIndex(max(0, self.res_combo.findData(settings.get("resolution", "720p"))))
        self.fps_combo.setCurrentIndex(max(0, self.fps_combo.findData(int(settings.get("fps", 30)))))
        self.zoom_slider.setValue(int(round(float(settings.get("zoom", 1.0)) * 10)))
        self.torch_chk.setChecked(bool(settings.get("torch", False)))
        self.pause_chk.setChecked(bool(settings.get("paused", False)))
        self.mirror_chk.setChecked(bool(settings.get("mirror", False)))
        self.flip_chk.setChecked(bool(settings.get("flip", False)))
        self.rot_combo.setCurrentIndex(max(0, self.rot_combo.findData(int(settings.get("rotate", 0)))))
        self.bright_slider.setValue(int(round(float(settings.get("brightness", 1.0)) * 100)))
        self.contrast_slider.setValue(int(round(float(settings.get("contrast", 1.0)) * 100)))
        self.sat_slider.setValue(int(round(float(settings.get("saturation", 1.0)) * 100)))
        self._update_slider_labels()
        self._syncing_ui = False

    def _reset_image_controls(self) -> None:
        self._syncing_ui = True
        self.zoom_slider.setValue(10)
        self.mirror_chk.setChecked(False)
        self.flip_chk.setChecked(False)
        self.rot_combo.setCurrentIndex(0)
        self.bright_slider.setValue(100)
        self.contrast_slider.setValue(100)
        self.sat_slider.setValue(100)
        self._syncing_ui = False
        self._emit_settings()

    def _toggle_vcam(self, checked: bool) -> None:
        if checked:
            self.vcam.start()
        else:
            self.vcam.stop()
        self.ws_client.send_json({"type": "vcam_owner", "active": checked})
        self._refresh_vcam_badge()

    def _on_vcam_mode_changed(self) -> None:
        mode = self.vcam_mode_combo.currentData() or "auto"
        self.vcam.set_output_mode(mode)
        self._refresh_vcam_badge()

    def _refresh_vcam_badge(self) -> None:
        st = self.vcam.status()
        if not st["enabled"]:
            if st.get("has_pulsedeck"):
                self.vcam_status_lbl.setText("PulseDeck Camera bereit (Haken oben aktivieren → direkt in Discord)")
                self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #38bdf8;")
            elif st.get("obs_running"):
                self.vcam_status_lbl.setText(
                    "OBS Studio läuft — in OBS „Browser-Quelle“ (http://127.0.0.1:8444/cam/view) nutzen."
                )
                self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #fbbf24;")
            elif st["has_obs"]:
                self.vcam_status_lbl.setText("OBS Virtual Camera installiert (OBS zu lassen → in Discord nutzbar)")
                self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #38bdf8;")
            else:
                self.vcam_status_lbl.setText("Kein Treiber aktiv → Klicke „Treiber-Setup“ für PulseDeck Camera")
                self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #fbbf24;")
            return

        if st["mode"] == "pulsedeck":
            self.vcam_status_lbl.setText(
                f"● LIVE in Discord / Teams: „PulseDeck Camera“ ({st['fps']} FPS · Kein OBS nötig!)"
            )
            self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #34d399; font-weight: 700;")
        elif st["mode"] == "obs":
            self.vcam_status_lbl.setText(
                f"● LIVE für Discord: OBS Virtual Camera ({st['fps']} FPS)"
            )
            self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #34d399; font-weight: 700;")
        elif st["mode"] == "obs_yielded":
            self.vcam_status_lbl.setText(
                "● OBS Studio aktiv: Lock freigegeben (kein Fehler in OBS!) → nutze Browser-URL in OBS"
            )
            self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #fbbf24; font-weight: 700;")
        else:
            self.vcam_status_lbl.setText(f"● DEMO-MODUS aktiv ({st['fps']} FPS, {st['frames_pushed']} NV12 Frames)")
            self.vcam_status_lbl.setStyleSheet("font-size: 11px; color: #2dd4bf; font-weight: 700;")

    def _consume_latest_frame(self) -> None:
        jpeg_bytes = self.ws_client.pop_latest_frame()
        if not jpeg_bytes:
            return
        self._latest_jpeg = jpeg_bytes
        if self.vcam.enabled:
            self.vcam.push_jpeg(jpeg_bytes)

        qimg = QImage.fromData(jpeg_bytes, "JPEG")
        if qimg.isNull():
            return
        self.video_canvas.set_image(qimg)
        if self._demo_dialog and self._demo_dialog.isVisible():
            self._demo_dialog.push_preview(qimg)
        fps_part = self.fps_lbl.text().split("|")[0].strip()
        vcam_part = f" | VCam {self.vcam.fps:.1f} FPS" if self.vcam.enabled else ""
        self.fps_lbl.setText(f"{fps_part}{vcam_part} | {qimg.width()}×{qimg.height()}")

    def _open_demo_preview(self) -> None:
        if not self.vcam_chk.isChecked():
            self.vcam_chk.setChecked(True)
        if not self._demo_dialog:
            self._demo_dialog = DiscordDemoDialog(self, self.vcam)
        self._demo_dialog.show()
        self._demo_dialog.raise_()

    def _open_installer_manager(self) -> None:
        dlg = DriverInstallerDialog(self, self.vcam)
        dlg.exec()
        self._refresh_vcam_badge()

    def _on_status(self, data: dict[str, Any]) -> None:
        if data.get("host_connected") is False:
            self.conn_lbl.setText("● PulseDeck Host nicht erreichbar (warte auf Start…)")
            self.conn_lbl.setStyleSheet("color: #f87171; font-weight: 700;")
            return
        if data.get("host_connected") is True:
            self.ws_client.send_json({"type": "vcam_owner", "active": self.vcam.enabled})
        phone_ok = bool(data.get("phone_connected", False))
        cam_live = bool(data.get("webcam_active", False))
        fps = data.get("fps", 0.0)
        if cam_live:
            self.conn_lbl.setText("● LIVE — Handy-Kamera streamt lag-free")
            self.conn_lbl.setStyleSheet("color: #34d399; font-weight: 700;")
        elif phone_ok:
            self.conn_lbl.setText("● Handy verbunden — Kamera bereit")
            self.conn_lbl.setStyleSheet("color: #38bdf8; font-weight: 700;")
        else:
            self.conn_lbl.setText("● Host verbunden — Warte auf Handy")
            self.conn_lbl.setStyleSheet("color: #fbbf24; font-weight: 700;")

        dim = self.fps_lbl.text().split("|")[-1].strip() if "|" in self.fps_lbl.text() else "--"
        self.fps_lbl.setText(f"{fps} FPS | {dim}")

    def _toggle_stream_mode(self) -> None:
        self._stream_mode = not self._stream_mode
        self.control_panel.setVisible(not self._stream_mode)
        self.status_bar_widget.setVisible(not self._stream_mode)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, self._stream_mode)
        self.show()

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape and self._stream_mode:
            self._toggle_stream_mode()
            return
        super().keyPressEvent(event)

    def _copy_url(self, url: str) -> None:
        QApplication.clipboard().setText(url)
        self.conn_lbl.setText(f"● URL kopiert: {url}")

    def _save_snapshot(self) -> None:
        if not self._latest_jpeg:
            return
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out = SNAPSHOT_DIR / f"pulsedeck_cam_{stamp}.jpg"
        out.write_bytes(self._latest_jpeg)
        self.conn_lbl.setText(f"● Snapshot gespeichert: {out.name}")

    def _bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._vcam_timer.stop()
        self.vcam.stop()
        self.ws_client.stop()
        self.ipc.stop()
        event.accept()


def run_webcam_app(http_port: int = 8444, ipc_port: int = 8445) -> int:
    """Launch the standalone PulseDeck Webcam PC Receiver window."""
    from pulsedeck.webcam_process import ping_webcam_app

    if ping_webcam_app(ipc_port=ipc_port, command="SHOW"):
        return 0
    app = QApplication.instance() or QApplication(sys.argv)
    win = WebcamWindow(http_port=http_port, ipc_port=ipc_port)
    win.show()
    return app.exec()
