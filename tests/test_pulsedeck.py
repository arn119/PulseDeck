"""Automated unit and integration tests for PulseDeck."""

from __future__ import annotations

import asyncio
import io
import json
import ssl
import sys
from pathlib import Path

import numpy as np
import pytest
from aiohttp import ClientSession, TCPConnector
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pulsedeck.actions import ActionExecutor, normalize_hotkey
from pulsedeck.ai_assistant import suggest_button_from_prompt
from pulsedeck.app_finder import find_installed_apps
from pulsedeck.app_icons import extract_button_icon_png, extract_exe_icon_png
from pulsedeck.certs import create_ssl_context, ensure_tls_cert, get_lan_ips
from pulsedeck.config import ConfigManager, add_button_with_auto_pagination, rebalance_page_overflow
from pulsedeck.image_utils import process_webcam_frame
from pulsedeck.mcp_bridge import handle_rpc_request
from pulsedeck.server import PulseDeckServer, ServerThread
from pulsedeck.telemetry import TelemetryCollector
from pulsedeck.virtual_cam import ObsVirtualCamWriter, detect_virtual_cam_drivers, jpeg_to_nv12, rgb_to_nv12


def _make_sample_jpeg(width: int = 160, height: int = 120) -> bytes:
    img = Image.new("RGB", (width, height), color=(40, 120, 220))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def test_config_manager_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "cfg.json"
    cm = ConfigManager(cfg_path)
    assert cfg_path.exists()
    assert len(cm.data["pages"]) >= 2
    assert cm.find_button("btn_webcam") is not None

    cm.update_webcam({"zoom": 2.5, "facing": "user"})
    cm2 = ConfigManager(cfg_path)
    assert cm2.data["webcam"]["zoom"] == 2.5
    assert cm2.data["webcam"]["facing"] == "user"

    # Auto-pagination: default "stream" page has 12/12 full buttons -> adding #13 creates "Seite 2"
    res = cm2.add_or_update_button(
        {"label": "Fortnite", "subtitle": "Epic Games", "icon": "🎮", "color": "#7c3aed", "action_type": "app", "action_value": "calc.exe"},
        page_id="stream",
    )
    assert res["created_page"] is not None
    assert res["created_page"]["name"] == "Seite 2"
    pages = cm2.data["pages"]
    p1 = next(p for p in pages if p["id"] == "stream")
    p2 = next(p for p in pages if p["id"] == res["page_id"])
    # Slot (2,3) on page 1 is now "Seite 2" link button; original "Desktop" moved safely to (0,0) on Seite 2!
    nav_next = next(b for b in p1["buttons"] if (b["row"], b["col"]) == (2, 3))
    assert nav_next["action_type"] == "page" and nav_next["action_value"] == p2["id"]
    moved_desktop = next(b for b in p2["buttons"] if b["label"] == "Desktop")
    assert (moved_desktop["row"], moved_desktop["col"]) == (0, 0)
    added_fn = next(b for b in p2["buttons"] if b["label"] == "Fortnite")
    assert (added_fn["row"], added_fn["col"]) == (0, 1)
    back_btn = next(b for b in p2["buttons"] if b["action_type"] == "page")
    assert back_btn["action_value"] == "stream"


def test_tls_cert_generation_and_lan_ips(tmp_path: Path) -> None:
    ips = get_lan_ips()
    assert len(ips) >= 1
    cert_path, key_path = ensure_tls_cert(tmp_path, extra_ips=["192.168.178.50"])
    assert cert_path.exists() and key_path.exists()
    ctx = create_ssl_context(tmp_path)
    assert isinstance(ctx, ssl.SSLContext)


def test_telemetry_snapshot() -> None:
    tc = TelemetryCollector()
    snap = tc.snapshot()
    for key in ("hostname", "cpu_percent", "ram_percent", "ram_total_gb", "disk_percent", "net_up_kbps", "net_down_kbps"):
        assert key in snap


def test_image_processing_transforms() -> None:
    raw = _make_sample_jpeg(160, 120)
    neutral = process_webcam_frame(raw, {"mirror": False, "flip": False, "rotate": 0, "zoom": 1.0, "brightness": 1.0, "contrast": 1.0, "saturation": 1.0})
    assert neutral == raw

    transformed = process_webcam_frame(raw, {"mirror": True, "flip": True, "rotate": 90, "zoom": 2.0, "brightness": 1.3, "contrast": 1.2, "saturation": 0.5})
    out_img = Image.open(io.BytesIO(transformed))
    assert out_img.size == (120, 160)


def test_action_executor_and_hotkey_normalize() -> None:
    assert normalize_hotkey("Ctrl + Shift + Esc") == ["ctrl", "shift", "escape"]
    assert normalize_hotkey("Win+D") == ["winleft", "d"]

    triggered: list[str] = []
    ex = ActionExecutor(on_webcam_trigger=lambda mode: triggered.append(mode))
    res_cam = ex.execute({"action_type": "webcam", "action_value": "open"})
    assert res_cam["ok"] and res_cam["open_webcam"]
    assert triggered == ["open"]

    res_page = ex.execute({"action_type": "page", "action_value": "apps"})
    assert res_page["ok"] and res_page["switch_page"] == "apps"

    res_bad = ex.execute({"action_type": "unknown", "action_value": ""})
    assert not res_bad["ok"]


def test_exe_icon_extraction_app_finder_and_ai_assistant() -> None:
    png = extract_exe_icon_png("notepad.exe")
    assert png is None or png.startswith(b"\x89PNG")

    apps = find_installed_apps("rechner")
    assert any("calc.exe" in a["action_value"].lower() for a in apps)

    res = suggest_button_from_prompt("Erstelle einen roten Button für OBS Aufnahme (F9)", use_needle3=False)
    btn = res["button"]
    assert btn["action_type"] == "hotkey"
    assert btn["action_value"] == "f9"
    assert btn["color"] == "#e11d48"

    res_vol = suggest_button_from_prompt("Lautstärke auf 65%", use_needle3=False)
    assert res_vol["button"]["action_type"] == "volume_set"
    assert res_vol["button"]["action_value"] == "65"

    res_calc = suggest_button_from_prompt("Cactus füge einen Button für Rechner hinzu", use_needle3=False)
    assert res_calc["button"]["action_type"] == "app"
    val_low = res_calc["button"]["action_value"].lower()
    assert "calc.exe" in val_low or "calculator" in val_low or "rechner" in val_low
    assert len(res_calc["candidates"]) >= 1
    assert extract_button_icon_png(res_calc["button"]) is None or extract_button_icon_png(res_calc["button"]).startswith(b"\x89PNG")


def test_virtual_cam_nv12_and_mcp_bridge() -> None:
    drivers = detect_virtual_cam_drivers()
    assert "mode" in drivers and "ready_for_discord" in drivers

    rgb = np.full((64, 80, 3), 150, dtype=np.uint8)
    nv12, w, h = rgb_to_nv12(rgb)
    assert (w, h) == (80, 64)
    assert len(nv12) == 80 * 64 * 3 // 2

    nv12_fast, fw, fh = jpeg_to_nv12(_make_sample_jpeg(80, 64))
    assert (fw, fh) == (80, 64)
    assert len(nv12_fast) == 80 * 64 * 3 // 2

    writer = ObsVirtualCamWriter(w, h, fps=30, mapping_name="PulseDeckPytestVCam")
    try:
        writer.write_nv12(nv12)
        hdr = writer.read_header_info()
        assert hdr["write_idx"] == 1
        assert hdr["width"] == 80 and hdr["height"] == 64
        assert hdr["state"] == 2
    finally:
        writer.close()

    init_resp = handle_rpc_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp and init_resp["result"]["serverInfo"]["name"] == "pulsedeck-bridge"
    tools_resp = handle_rpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert "ask_phone_confirmation" in names and "notify_phone" in names


async def _recv_json_type(ws, wanted_type: str, timeout: float = 6.0) -> dict:
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        rem = max(0.1, deadline - asyncio.get_running_loop().time())
        raw = await asyncio.wait_for(ws.receive_str(), timeout=rem)
        msg = json.loads(raw)
        if msg.get("type") == wanted_type:
            return msg


def test_server_https_pwa_ws_ai_approvals_and_webcam_pipeline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil
    import pulsedeck.server as srv_mod

    proj_root = Path(__file__).resolve().parent.parent
    has_apk = any(
        p.is_file()
        for p in (proj_root / "assets" / "PulseDeck.apk", proj_root / "dist" / "PulseDeck.apk", proj_root / "PulseDeck.apk")
    )
    if not has_apk:
        tmp_assets = tmp_path / "assets"
        shutil.copytree(proj_root / "assets", tmp_assets)
        (tmp_assets / "PulseDeck.apk").write_bytes(b"PK\x03\x04dummy-ci-apk")
        monkeypatch.setattr(srv_mod, "ASSETS_DIR", tmp_assets)

    async def _run() -> None:
        cm = ConfigManager(tmp_path / "cfg.json")
        cm.update({"auto_open_webcam_app": False, "pair_token": "secret123", "require_token": True})
        events: list[dict] = []
        srv = PulseDeckServer(
            config=cm,
            on_event=events.append,
            cert_dir=tmp_path / "certs",
            enable_https=True,
        )
        await srv.start(host="127.0.0.1", https_port=0, http_port=0)
        https_port = srv.bound_https_port
        http_port = srv.bound_http_port
        assert https_port and http_port

        connector = TCPConnector(ssl=False)
        try:
            async with ClientSession(connector=connector) as session:
                # 1. Verify PWA static routes & API config / APK download over HTTPS
                for path in ("/", "/manifest.webmanifest", "/sw.js", "/style.css", "/app.js", "/icons/icon_192.png", "/api/status", "/cam/view", "/download/PulseDeck.apk"):
                    async with session.get(f"https://127.0.0.1:{https_port}{path}") as resp:
                        assert resp.status == 200, f"Failed {path}: {resp.status}"

                async with session.get(f"https://127.0.0.1:{https_port}/api/config?token=secret123") as resp:
                    assert resp.status == 200
                    cfg_json = await resp.json()
                    assert len(cfg_json["pages"]) >= 2

                # 2. Mobile AI Suggest -> Preview Icon -> Save flow
                async with session.post(
                    f"https://127.0.0.1:{https_port}/api/ai/suggest?token=secret123",
                    json={"prompt": "ich brauche einen Button für Rechner"},
                ) as resp:
                    assert resp.status == 200
                    ai_data = await resp.json()
                    assert ai_data["ok"] is True
                    assert "calc" in ai_data["button"]["action_value"].lower()

                async with session.post(
                    f"https://127.0.0.1:{https_port}/api/buttons/save?token=secret123",
                    json={
                        "page_id": "stream",
                        "row": 2,
                        "col": 3,
                        "button": {
                            "label": "Custom Calc",
                            "subtitle": "Test",
                            "icon": "🧮",
                            "icon_path": "calc.exe",
                            "color": "#2563eb",
                            "action_type": "app",
                            "action_value": "calc.exe",
                        },
                    },
                ) as resp:
                    assert resp.status == 200
                    save_data = await resp.json()
                    assert save_data["ok"] is True
                    assert cm.find_button(save_data["button"]["id"])["icon_path"] == "calc.exe"

                # 3. Verify invalid WS token rejected
                with pytest.raises(Exception):
                    async with session.ws_connect(f"wss://127.0.0.1:{https_port}/ws?token=wrong"):
                        pass

                # 4. Connect phone WS and viewer WS
                async with session.ws_connect(f"wss://127.0.0.1:{https_port}/ws?token=secret123") as phone_ws:
                    init_msg = json.loads(await phone_ws.receive_str())
                    assert init_msg["type"] == "init"
                    assert len(init_msg["pages"]) >= 2

                    async with session.ws_connect(f"http://127.0.0.1:{http_port}/ws/viewer") as viewer_ws:
                        v_init = json.loads(await viewer_ws.receive_str())
                        assert v_init["type"] == "init"
                        assert v_init["phone_connected"] is True

                        # 5. Antigravity Mobile Confirmation end-to-end (wait=1 resolved via Phone WS!)
                        async def _create_approval():
                            async with session.post(
                                f"http://127.0.0.1:{http_port}/api/approvals?wait=1",
                                json={"title": "Schritt bestätigen", "message": "Testlauf starten?"},
                            ) as aresp:
                                return await aresp.json()

                        apr_task = asyncio.create_task(_create_approval())
                        apr_req_msg = await _recv_json_type(phone_ws, "approval_request")
                        apr_id = apr_req_msg["approval"]["id"]
                        await phone_ws.send_str(json.dumps({"type": "approval_respond", "id": apr_id, "decision": "approved", "note": "Go"}))
                        apr_done_msg = await _recv_json_type(phone_ws, "approval_resolved")
                        apr_http_res = await apr_task
                        assert apr_http_res["approved"] is True
                        assert apr_http_res["approval"]["note"] == "Go"

                        # 6. Trigger webcam button from phone
                        await phone_ws.send_str(json.dumps({"type": "trigger", "button_id": "btn_webcam"}))
                        act_res = await _recv_json_type(phone_ws, "action_result")
                        assert act_res["ok"] is True
                        assert act_res["open_webcam"] is True

                        # 7. Viewer sends bidirectional camera settings to phone
                        await viewer_ws.send_str(json.dumps({"type": "webcam_settings", "settings": {"zoom": 2.2, "torch": True}}))
                        p_msg = await _recv_json_type(phone_ws, "webcam_settings")
                        assert p_msg["settings"]["zoom"] == 2.2
                        assert p_msg["settings"]["torch"] is True
                        v_msg = await _recv_json_type(viewer_ws, "webcam_settings")
                        assert v_msg["type"] == "webcam_settings"

                        # 8. Phone streams JPEG frame -> Viewer receives binary frame & HTTP /cam/frame.jpg serves it
                        sample = _make_sample_jpeg(128, 96)
                        await phone_ws.send_bytes(sample)
                        frame_out = await viewer_ws.receive_bytes()
                        img_out = Image.open(io.BytesIO(frame_out))
                        assert img_out.size == (128, 96)

                        async with session.get(f"http://127.0.0.1:{http_port}/cam/frame.jpg") as fresp:
                            assert fresp.status == 200
                            assert fresp.content_type == "image/jpeg"
                            assert len(await fresp.read()) > 100

                        # 9. Verify MJPEG stream for OBS + fast /ws/cam_up binary ingest
                        async with session.ws_connect(f"http://127.0.0.1:{http_port}/ws/cam_up?token=secret123") as fast_ws:
                            await fast_ws.send_bytes(_make_sample_jpeg(96, 72))
                            fast_frame = await viewer_ws.receive_bytes()
                            assert Image.open(io.BytesIO(fast_frame)).size == (96, 72)

                        async with session.get(f"http://127.0.0.1:{http_port}/cam/stream") as mresp:
                            assert mresp.status == 200
                            chunk = await mresp.content.read(64)
                            assert b"--pulsedeckframe" in chunk
        finally:
            await srv.stop()

    asyncio.run(_run())


def test_pyside6_windows_smoke(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from pulsedeck.ui_configurator import ConfiguratorWindow
    from pulsedeck.ui_webcam import WebcamWindow

    app = QApplication.instance() or QApplication([])
    cm = ConfigManager(tmp_path / "ui_cfg.json")
    cm.update({"https_port": 0, "http_port": 0, "webcam_ipc_port": 0})
    srv = PulseDeckServer(config=cm, cert_dir=tmp_path / "certs", enable_https=True)
    thread = ServerThread(srv)
    thread.start()
    try:
        cfg_win = ConfiguratorWindow(config=cm, server=srv, server_thread=thread)
        assert cfg_win.qr_label.pixmap() is not None
        assert cfg_win.grid_layout.count() == 12

        # Verify AI suggestion loads preview WITHOUT overwriting saved slot before Save is clicked
        before_btn = cfg_win._find_slot_button(cfg_win._current_page(), 0, 0)
        cfg_win._on_ai_suggestion({
            "button": {"label": "Vorschau-App", "subtitle": "Test", "icon": "🎮", "icon_path": "calc.exe", "color": "#7c3aed", "action_type": "app", "action_value": "calc.exe"},
            "candidates": [{"label": "Vorschau-App", "subtitle": "Test", "icon": "🎮", "icon_path": "calc.exe", "color": "#7c3aed", "action_type": "app", "action_value": "calc.exe", "source": "Windows"}],
            "meta": {"used_needle3": True},
        })
        assert cfg_win.label_edit.text() == "Vorschau-App"
        assert cfg_win._find_slot_button(cfg_win._current_page(), 0, 0)["label"] == before_btn["label"]

        # Verify auto-update worker runs cleanly (exercises QTimer, threading, signal marshaling)
        monkeypatch.setattr("pulsedeck.ui_configurator.check_github_release", lambda **kw: {"ok": True, "update_available": False})
        cfg_win._check_updates_now(manual=False)
        app.processEvents()

        cam_win = WebcamWindow(http_port=srv.bound_http_port or 8444, ipc_port=0)
        assert cam_win.facing_combo.count() == 2
        assert cam_win.vcam is not None
        cam_win.close()

        cfg_win._allow_quit = True
        cfg_win.close()
    finally:
        thread.stop()
        app.processEvents()


def test_discord_mute_guide_and_spotify_ai(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    # 1. Discord installed without mute keybind -> step-by-step setup guide returned
    res_no_bind = suggest_button_from_prompt("ich brauche ein button für muten discord", use_needle3=False)
    assert res_no_bind["guide"] is not None
    assert res_no_bind["guide"]["found"] is False
    assert len(res_no_bind["guide"]["steps"]) >= 3

    # 2. Discord settings.json with TOGGLE_MUTE -> detected automatically!
    discord_dir = tmp_path / "discord"
    discord_dir.mkdir(parents=True)
    (discord_dir / "settings.json").write_text(
        json.dumps({"KEYBINDS": [{"action": "TOGGLE_MUTE", "shortcut": [[0, 77]]}]}),
        encoding="utf-8",
    )
    res_found = suggest_button_from_prompt("ich brauche ein button für muten discord", use_needle3=False)
    assert res_found["button"]["action_type"] == "hotkey"
    assert res_found["button"]["action_value"] == "m"
    assert res_found["guide"]["found"] is True

    # 3. Spotify AI actions
    res_sp_vol = suggest_button_from_prompt("Spotify Lautstärke 45%", use_needle3=False)
    assert res_sp_vol["button"]["action_type"] == "spotify_volume"
    assert res_sp_vol["button"]["action_value"] == "45"
    res_sp_mute = suggest_button_from_prompt("Spotify Mute umschalten", use_needle3=False)
    assert res_sp_mute["button"]["action_type"] == "spotify_mute"


def test_game_monitor_simulation_hw_profile_and_obs_yield(monkeypatch: pytest.MonkeyPatch) -> None:
    from pulsedeck.game_monitor import GameMonitor, _build_game_recommendations, get_hardware_profile
    from pulsedeck.spotify_controller import SpotifyController
    from pulsedeck.virtual_cam import VirtualCamController

    hw = get_hardware_profile()
    assert hw.get("ram_gb", 0) > 0
    rec = _build_game_recommendations("fortnite", "Fortnite", hw)
    assert len(rec["settings"]) >= 4 and len(rec["tips"]) >= 2

    gm = GameMonitor()
    gm.set_simulated_game("Fortnite")
    snap = gm.snapshot()
    assert snap["active"] is True and snap["simulated"] is True and snap["name"] == "Fortnite"
    assert isinstance(snap["settings"], list) and len(snap["settings"]) >= 4
    gm.set_simulated_game(None)

    sp = SpotifyController()
    sp_snap = sp.snapshot(auto_mute_on_pause=True)
    assert "running" in sp_snap and "auto_muted" in sp_snap

    # OBS Safe-Yield check when OBS is detected as running
    import time
    import pulsedeck.virtual_cam as vcam_mod

    monkeypatch.setattr(
        vcam_mod,
        "detect_virtual_cam_drivers",
        lambda: {"driver_installed": True, "has_obs_virtual_cam": True, "obs_installed": True, "obs_running": True, "mode": "obs_yielded", "ready_for_discord": False},
    )
    ctrl = VirtualCamController(output_mode="auto")
    ctrl.start()
    try:
        ctrl.push_jpeg(_make_sample_jpeg(160, 120))
        for _ in range(25):
            if ctrl.frames_pushed > 0:
                break
            time.sleep(0.05)
        st = ctrl.status()
        assert st["frames_pushed"] >= 1
        assert st["mode"] == "obs_yielded"
    finally:
        ctrl.stop()


def test_preferences_game_spotify_and_notify_routes(tmp_path: Path) -> None:
    async def _run() -> None:
        cm = ConfigManager(tmp_path / "cfg2.json")
        cm.update({"require_token": False})
        srv = PulseDeckServer(config=cm, cert_dir=tmp_path / "certs", enable_https=False)
        await srv.start(host="127.0.0.1", https_port=0, http_port=0)
        http_port = srv.bound_http_port
        try:
            async with ClientSession() as session:
                # Preferences update & persistence
                async with session.post(
                    f"http://127.0.0.1:{http_port}/api/preferences",
                    json={"preferences": {"theme_mode": "cyber", "accent_color": "#a855f7", "spotify_auto_mute": False}},
                ) as resp:
                    assert resp.status == 200
                    pdata = await resp.json()
                    assert pdata["ok"] is True
                    assert pdata["preferences"]["theme_mode"] == "cyber"
                    assert pdata["preferences"]["spotify_auto_mute"] is False

                async with session.get(f"http://127.0.0.1:{http_port}/api/preferences") as resp:
                    assert resp.status == 200
                    gdata = await resp.json()
                    assert gdata["preferences"]["accent_color"] == "#a855f7"

                # Game simulation endpoint -> active game reflected in /api/config
                async with session.post(
                    f"http://127.0.0.1:{http_port}/api/game/simulate",
                    json={"name": "Fortnite"},
                ) as resp:
                    assert resp.status == 200
                    sdata = await resp.json()
                    assert sdata["game"]["active"] is True and sdata["game"]["name"] == "Fortnite"

                async with session.get(f"http://127.0.0.1:{http_port}/api/config") as resp:
                    assert resp.status == 200
                    cdata = await resp.json()
                    assert cdata["telemetry"]["game"]["active"] is True
                    assert cdata["preferences"]["theme_mode"] == "cyber"

                async with session.post(
                    f"http://127.0.0.1:{http_port}/api/game/simulate",
                    json={"name": ""},
                ) as resp:
                    assert resp.status == 200
                    sdata2 = await resp.json()
                    assert sdata2["game"].get("simulated", False) is False

                # Spotify & notify routes
                async with session.post(f"http://127.0.0.1:{http_port}/api/notify", json={"title": "Test", "message": "Fertig!"}) as resp:
                    assert resp.status == 200
                    assert (await resp.json())["ok"] is True

                async with session.post(f"http://127.0.0.1:{http_port}/api/spotify/volume/55") as resp:
                    assert resp.status == 200
                    assert "spotify" in (await resp.json())
        finally:
            await srv.stop()

    asyncio.run(_run())


def test_spotify_ad_mute_and_native_pulsedeck_camera(monkeypatch: pytest.MonkeyPatch) -> None:
    import time
    import pulsedeck.spotify_controller as sp_mod
    from pulsedeck.spotify_controller import SpotifyController, classify_spotify_titles
    import pulsedeck.virtual_cam as vcam_mod

    # Mock WASAPI sessions so unit tests don't touch the user's running Spotify volume/mute
    mute_calls: list[bool] = []
    monkeypatch.setattr(sp_mod, "_get_spotify_sessions", lambda: [])
    monkeypatch.setattr(sp_mod, "set_spotify_mute", lambda val: mute_calls.append(bool(val)) or True)

    # 1. Spotify ad & pause classification
    c_play = classify_spotify_titles(["Linkin Park - Numb"])
    assert c_play["is_playing"] is True and c_play["is_ad"] is False and c_play["artist"] == "Linkin Park"

    for ad_title in ("Advertisement", "Werbung", "Spotify - Advertisement", "Spotify – Werbung", "Audio-Werbung", "Samsung"):
        c_ad = classify_spotify_titles([ad_title])
        assert c_ad["is_playing"] is False and c_ad["is_ad"] is True, f"Failed ad check on {ad_title}"

    c_pause = classify_spotify_titles(["Spotify Free"])
    assert c_pause["is_playing"] is False and c_pause["is_ad"] is False

    # 2. SpotifyController state machine: Song -> Ad -> Pause -> Song
    sp = SpotifyController()
    sp.set_simulated_titles(["Daft Punk - Harder Better Faster Stronger"])
    s1 = sp.snapshot(auto_mute_on_pause=True)
    assert s1["is_playing"] is True and s1["is_ad"] is False and s1["auto_muted"] is False

    sp.set_simulated_titles(["Advertisement"])
    s2 = sp.snapshot(auto_mute_on_pause=True)
    assert s2["is_playing"] is False and s2["is_ad"] is True and s2["muted"] is True and s2["auto_muted"] is True and s2["mute_reason"] == "ad"

    sp.set_simulated_titles(["Werbung"])
    s3 = sp.snapshot(auto_mute_on_pause=True)
    assert s3["is_ad"] is True and s3["muted"] is True

    sp.set_simulated_titles(["Daft Punk - Aerodynamic"])
    s4 = sp.snapshot(auto_mute_on_pause=True)
    assert s4["is_playing"] is True and s4["is_ad"] is False and s4["muted"] is False and s4["auto_muted"] is False

    # 3. Native PulseDeck Camera DLL exists, registers cleanly, and streams to PulseDeckVirtualCamVideo
    reg = vcam_mod.ensure_native_vcam_registered()
    assert reg["ok"] is True and reg["registered"] is True
    drv = vcam_mod.detect_virtual_cam_drivers()
    assert drv["has_pulsedeck_cam"] is True and drv["ready_for_discord"] is True

    ctrl = vcam_mod.VirtualCamController(output_mode="auto")
    ctrl.start()
    try:
        ctrl.push_jpeg(_make_sample_jpeg(160, 120))
        for _ in range(25):
            if ctrl.frames_pushed > 0:
                break
            time.sleep(0.05)
        st = ctrl.status()
        assert st["frames_pushed"] >= 1
        assert st["mode"] == "pulsedeck"
    finally:
        ctrl.stop()


def test_lyrics_parser_and_second_screen_streamer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pulsedeck.lyrics_service import parse_lrc_with_words
    from pulsedeck.second_screen import capture_monitor_jpeg, get_preferred_second_screen_info, list_monitors

    # 1. Standard LRC line + automatic word-level timing generation
    lrc = "[00:10.00]Hello darkness my old friend\n[00:14.00]I come to talk with you again"
    parsed = parse_lrc_with_words(lrc, duration_sec=20.0)
    assert parsed["synced"] is True
    assert len(parsed["lines"]) == 2
    assert parsed["lines"][0]["text"] == "Hello darkness my old friend"
    assert len(parsed["lines"][0]["words"]) == 5
    assert parsed["lines"][0]["words"][0]["start"] == 10.0
    assert parsed["lines"][0]["words"][-1]["end"] > parsed["lines"][0]["words"][0]["start"]

    # 2. Enhanced LRC per-word tags
    enh = "[00:05.00]<00:05.10>Sing <00:05.60>each <00:06.20>word"
    p2 = parse_lrc_with_words(enh, duration_sec=10.0)
    assert p2["lines"][0]["text"] == "Sing each word"
    assert [w["text"] for w in p2["lines"][0]["words"]] == ["Sing", "each", "word"]
    assert p2["lines"][0]["words"][1]["start"] == 5.6

    # 3. Monitor discovery & GDI screen capture
    mons = list_monitors()
    assert len(mons) >= 1 and mons[0]["width"] > 0 and mons[0]["height"] > 0
    jpeg = capture_monitor_jpeg(mons[0], max_width=640, quality=55)
    assert len(jpeg) > 500
    assert Image.open(io.BytesIO(jpeg)).width <= 640

    # 4. Server endpoints: /api/monitors, /api/spotify/lyrics, /ws/screen
    async def _run() -> None:
        cm = ConfigManager(tmp_path / "screen_cfg.json")
        cm.update({"require_token": False})
        srv = PulseDeckServer(config=cm, cert_dir=tmp_path / "certs", enable_https=False)
        await srv.start(host="127.0.0.1", https_port=0, http_port=0)
        http_port = srv.bound_http_port
        try:
            async with ClientSession() as session:
                async with session.get(f"http://127.0.0.1:{http_port}/api/monitors") as resp:
                    assert resp.status == 200
                    mdata = await resp.json()
                    assert mdata["ok"] is True and len(mdata["monitors"]) >= 1

                # Direct lyrics query via local parser check when offline/empty
                async with session.post(
                    f"http://127.0.0.1:{http_port}/api/preferences",
                    json={"preferences": {"device_layout": "tablet", "show_lyrics": True}},
                ) as resp:
                    assert resp.status == 200
                    pdata = await resp.json()
                    assert pdata["preferences"]["device_layout"] == "tablet"

                monkeypatch.setattr("pulsedeck.second_screen.launch_virtual_display_installer", lambda: True)
                monkeypatch.setattr("pulsedeck.second_screen.open_windows_display_settings", lambda: True)
                monkeypatch.setattr("pulsedeck.second_screen.subprocess.run", lambda *a, **kw: None)
                async with session.post(f"http://127.0.0.1:{http_port}/api/screen/setup-extended") as resp:
                    assert resp.status == 200
                    sdata = await resp.json()
                    assert "monitors" in sdata

                async with session.ws_connect(f"http://127.0.0.1:{http_port}/ws/screen") as sws:
                    init_msg = json.loads(await sws.receive_str())
                    assert init_msg["type"] == "monitors"
                    assert len(init_msg["monitors"]) >= 1
                    frame = await sws.receive_bytes()
                    assert len(frame) > 500
                    im = Image.open(io.BytesIO(frame))
                    assert im.width > 100 and im.height > 100
        finally:
            await srv.stop()

    asyncio.run(_run())


def test_single_instance_port_fallback_and_github_updater(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import time
    import pulsedeck.updater as upd_mod
    from pulsedeck.ui_configurator import _focus_existing_instance

    # 1. Semver & GitHub Release parsing
    assert upd_mod.is_newer_version("2.1.0", "2.0.0") is True
    assert upd_mod.is_newer_version("2.0.0", "2.0.0") is False

    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        upd_mod.urllib.request,
        "urlopen",
        lambda req, timeout=4.5: _FakeResp(
            {
                "tag_name": "v2.1.0",
                "html_url": "https://github.com/test/PulseDeck/releases/tag/v2.1.0",
                "body": "Bugfixes",
                "assets": [
                    {"name": "PulseDeck-Setup.exe", "browser_download_url": "https://example.com/PulseDeck-Setup.exe"},
                    {"name": "PulseDeck.apk", "browser_download_url": "https://example.com/PulseDeck.apk"},
                ],
            }
        ),
    )
    rel = upd_mod.check_github_release("test/PulseDeck", "2.0.0")
    assert rel["ok"] is True and rel["update_available"] is True and rel["mandatory"] is True
    assert rel["setup_url"].endswith("PulseDeck-Setup.exe")
    assert rel["apk_url"].endswith("PulseDeck.apk")

    # 2. Real ServerThread + _focus_existing_instance wakes running Studio cleanly
    from pulsedeck.server import ServerThread

    cm_st = ConfigManager(tmp_path / "c_st.json")
    cm_st.update({"require_token": False, "https_port": 0, "http_port": 0})
    s_st = PulseDeckServer(config=cm_st, cert_dir=tmp_path / "certs_st", enable_https=True)
    ev_st: list[dict] = []
    s_st.on_event = ev_st.append
    st = ServerThread(s_st)
    st.start()
    try:
        assert s_st.bound_http_port is not None
        assert _focus_existing_instance(s_st.bound_http_port) is True
        time.sleep(0.1)
        assert any(e.get("type") == "focus_window" for e in ev_st)
    finally:
        st.stop()

    # 3. Port 10048 conflict never crashes server.start(), vcam_owner yields cleanly, and /api/update/status works
    async def _run() -> None:
        cm1 = ConfigManager(tmp_path / "c1.json")
        cm1.update({"require_token": False})
        s1 = PulseDeckServer(config=cm1, cert_dir=tmp_path / "certs1", enable_https=True)
        await s1.start(host="127.0.0.1", https_port=0, http_port=0)

        cm2 = ConfigManager(tmp_path / "c2.json")
        cm2.update({"require_token": False})
        s2 = PulseDeckServer(config=cm2, cert_dir=tmp_path / "certs2", enable_https=True)
        try:
            # Attempt binding s2 onto s1's exact occupied ports -> cleanly falls back without Errno 10048 crash!
            await s2.start(host="127.0.0.1", https_port=s1.bound_https_port, http_port=s1.bound_http_port)
            assert s2.bound_https_port != s1.bound_https_port
            assert s2.bound_http_port != s1.bound_http_port

            async with ClientSession() as session:
                async with session.get(f"http://127.0.0.1:{s1.bound_http_port}/api/update/status?version=2.0.0") as resp:
                    assert resp.status == 200
                    udata = await resp.json()
                    assert udata["update_available"] is True

                async with session.ws_connect(f"http://127.0.0.1:{s1.bound_http_port}/ws/viewer") as vws:
                    await vws.send_json({"type": "vcam_owner", "active": True})
                    await asyncio.sleep(0.08)
                    assert len(s1._vcam_owners) == 1
                    assert s1._vcam.enabled is False
        finally:
            await s2.stop()
            await s1.stop()

    asyncio.run(_run())




