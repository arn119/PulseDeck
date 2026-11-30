"""Async HTTPS + HTTP/WebSocket server for PulseDeck Phone PWA, Deck Control, and Webcam streaming."""

from __future__ import annotations

import asyncio
import json
import mimetypes
import socket
import ssl
import threading
import time
import uuid
from concurrent.futures.thread import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from aiohttp import WSMsgType, web

from pulsedeck.actions import ActionExecutor, set_system_volume
from pulsedeck.ai_assistant import suggest_button_from_prompt
from pulsedeck.app_finder import find_installed_apps
from pulsedeck.app_icons import extract_button_icon_png, extract_exe_icon_png
from pulsedeck.certs import create_ssl_context, get_lan_ips
from pulsedeck.config import BUNDLE_ROOT, DATA_ROOT, PROJECT_ROOT, ConfigManager
from pulsedeck.game_monitor import GameMonitor, apply_game_setup_recommendations
from pulsedeck.image_utils import process_webcam_frame
from pulsedeck.lyrics_service import get_lyrics_for_track
from pulsedeck.second_screen import (
    capture_monitor_jpeg,
    get_preferred_second_screen_info,
    handle_screen_input,
    launch_virtual_display_installer,
    open_windows_display_settings,
    setup_extended_second_screen,
)
from pulsedeck.spotify_controller import SpotifyController, set_spotify_mute, set_spotify_volume, toggle_spotify_mute
from pulsedeck.telemetry import TelemetryCollector
from pulsedeck.updater import APP_VERSION, DEFAULT_GITHUB_REPO, check_github_release
from pulsedeck.virtual_cam import VirtualCamController
from pulsedeck.webcam_process import launch_or_focus_webcam_app

WEB_DIR = BUNDLE_ROOT / "web"
ASSETS_DIR = BUNDLE_ROOT / "assets"
CERT_DIR = DATA_ROOT / "config" / "certs"


class PulseDeckServer:
    """Hosts the HTTPS Phone PWA, WebSocket bridge, and localhost OBS/Webcam endpoints."""

    def __init__(
        self,
        config: ConfigManager,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        web_dir: Path | None = None,
        cert_dir: Path | None = None,
        enable_https: bool = True,
    ) -> None:
        self.config = config
        self.on_event = on_event
        self.web_dir = Path(web_dir) if web_dir else WEB_DIR
        self.cert_dir = Path(cert_dir) if cert_dir else CERT_DIR
        self.enable_https = enable_https

        self.telemetry = TelemetryCollector()
        self.game_monitor = GameMonitor()
        self.spotify = SpotifyController()
        self.actions = ActionExecutor(on_webcam_trigger=self._handle_webcam_trigger)

        self.phone_sockets: set[web.WebSocketResponse] = set()
        self.viewer_sockets: set[web.WebSocketResponse] = set()
        self._vcam_owners: set[web.WebSocketResponse] = set()

        self.latest_raw_frame: bytes | None = None
        self.latest_processed_frame: bytes | None = None
        self.frame_seq = 0
        self.webcam_active = False
        self._fps_count = 0
        self._fps_last = time.monotonic()
        self.current_fps = 0.0
        self._viewer_send_task: asyncio.Task[Any] | None = None
        self._approvals: dict[str, dict[str, Any]] = {}
        self._approval_events: dict[str, asyncio.Event] = {}

        self._loop: asyncio.AbstractEventLoop | None = None
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="pulsedeck")
        self._runner: web.AppRunner | None = None
        self._https_site: web.TCPSite | None = None
        self._http_site: web.TCPSite | None = None
        self._telemetry_task: asyncio.Task[Any] | None = None
        self._spotify_task: asyncio.Task[Any] | None = None
        self._frame_cond: asyncio.Condition | None = None
        self.bound_https_port: int | None = None
        self.bound_http_port: int | None = None

        # Virtual cam controller: feeds phone JPEG frames into OBS Shared Memory / PulseDeck native cam
        vcam_mode = str(self.config.data.get("webcam", {}).get("output_mode", "auto"))
        self._vcam = VirtualCamController(output_mode=vcam_mode)

    def _emit_ui(self, event_type: str, **payload: Any) -> None:
        if self.on_event:
            try:
                self.on_event({"type": event_type, **payload})
            except Exception:
                pass

    def _handle_webcam_trigger(self, mode: str) -> None:
        cfg = self.config.data
        if cfg.get("auto_open_webcam_app", True):
            launch_or_focus_webcam_app(
                http_port=self.bound_http_port or int(cfg.get("http_port", 8444)),
                ipc_port=int(cfg.get("webcam_ipc_port", 8445)),
            )
        self.webcam_active = mode != "close"
        self._emit_ui("webcam_trigger", mode=mode)

    def _check_token(self, request: web.Request) -> bool:
        cfg = self.config.data
        if not cfg.get("require_token", True):
            return True
        expected = cfg.get("pair_token", "")
        if not expected:
            return True
        provided = request.query.get("token") or request.headers.get("X-PulseDeck-Token", "")
        return provided == expected

    def build_app(self) -> web.Application:
        """Create the aiohttp Application with all routes."""
        app = web.Application(client_max_size=16 * 1024 * 1024)
        app.router.add_get("/", self._handle_index)
        app.router.add_get("/manifest.webmanifest", self._handle_manifest)
        app.router.add_get("/sw.js", self._handle_sw)
        app.router.add_get("/style.css", self._handle_static_web)
        app.router.add_get("/app.js", self._handle_static_web)
        app.router.add_get("/icons/{name}", self._handle_icon)
        app.router.add_get("/ws", self._handle_phone_ws)
        app.router.add_get("/ws/cam_up", self._handle_cam_up_ws)
        app.router.add_get("/ws/screen", self._handle_screen_ws)
        app.router.add_get("/ws/viewer", self._handle_viewer_ws)
        app.router.add_get("/api/status", self._handle_status)
        app.router.add_get("/api/config", self._handle_api_config)
        app.router.add_get("/api/icons/preview", self._handle_icon_preview)
        app.router.add_get("/api/icons/{button_id}.png", self._handle_button_icon)
        app.router.add_get("/api/apps/search", self._handle_apps_search)
        app.router.add_post("/api/ai/suggest", self._handle_ai_suggest)
        app.router.add_post("/api/buttons/save", self._handle_button_save)
        app.router.add_get("/api/approvals", self._handle_approvals_list)
        app.router.add_post("/api/approvals", self._handle_approval_create)
        app.router.add_get("/api/approvals/{approval_id}", self._handle_approval_get)
        app.router.add_post("/api/approvals/{approval_id}/respond", self._handle_approval_respond)
        app.router.add_post("/api/notify", self._handle_notify)
        app.router.add_post("/api/volume/{level}", self._handle_api_volume)
        app.router.add_get("/api/preferences", self._handle_preferences_get)
        app.router.add_post("/api/preferences", self._handle_preferences_post)
        app.router.add_post("/api/spotify/volume/{level}", self._handle_spotify_volume)
        app.router.add_post("/api/spotify/mute", self._handle_spotify_mute)
        app.router.add_post("/api/spotify/action/{cmd}", self._handle_spotify_action)
        app.router.add_get("/api/spotify/lyrics", self._handle_spotify_lyrics)
        app.router.add_get("/api/monitors", self._handle_monitors_get)
        app.router.add_post("/api/screen/vdd-install", self._handle_vdd_install)
        app.router.add_post("/api/screen/display-settings", self._handle_display_settings)
        app.router.add_post("/api/screen/setup-extended", self._handle_screen_setup_extended)
        app.router.add_post("/api/focus", self._handle_focus_window)
        app.router.add_get("/api/update/status", self._handle_update_status)
        app.router.add_post("/api/game/apply-setup", self._handle_game_apply_setup)
        app.router.add_post("/api/game/simulate", self._handle_game_simulate)
        app.router.add_get("/cam/stream", self._handle_mjpeg_stream)
        app.router.add_get("/cam/view", self._handle_obs_view)
        app.router.add_get("/cam/frame.jpg", self._handle_single_frame)
        app.router.add_get("/download/PulseDeck.apk", self._handle_apk_download)
        return app

    async def start(self, host: str = "0.0.0.0", https_port: int | None = None, http_port: int | None = None) -> None:
        """Start HTTP and HTTPS server sites on the current asyncio loop."""
        self._loop = asyncio.get_running_loop()
        self._frame_cond = asyncio.Condition()
        cfg = self.config.data
        h_port = int(cfg.get("https_port", 8443)) if https_port is None else https_port
        p_port = int(cfg.get("http_port", 8444)) if http_port is None else http_port

        app = self.build_app()
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()

        if self.enable_https:
            extra_ips = [cfg["preferred_ip"]] if cfg.get("preferred_ip") else []
            ssl_ctx = create_ssl_context(self.cert_dir, extra_ips=extra_ips)
            try:
                self._https_site = web.TCPSite(self._runner, host=host, port=h_port, ssl_context=ssl_ctx)
                await self._https_site.start()
            except OSError:
                self._https_site = web.TCPSite(self._runner, host=host, port=0, ssl_context=ssl_ctx)
                await self._https_site.start()
            self.bound_https_port = self._extract_port(self._https_site, h_port)

        try:
            self._http_site = web.TCPSite(self._runner, host=host, port=p_port)
            await self._http_site.start()
        except OSError:
            self._http_site = web.TCPSite(self._runner, host=host, port=0)
            await self._http_site.start()
        self.bound_http_port = self._extract_port(self._http_site, p_port)

        self._telemetry_task = asyncio.create_task(self._telemetry_loop())
        self._spotify_task = asyncio.create_task(self._spotify_fast_loop())

        # Start Virtual Cam worker so phone frames go into OBS shared memory at full FPS
        vcam_mode = str(self.config.data.get("webcam", {}).get("output_mode", "auto"))
        self._vcam.output_mode = vcam_mode
        self._vcam.start()

        self._emit_ui(
            "server_started",
            https_port=self.bound_https_port,
            http_port=self.bound_http_port,
        )

    @staticmethod
    def _extract_port(site: web.TCPSite, fallback: int) -> int:
        try:
            sockets = site._server.sockets  # type: ignore[attr-defined]
            if sockets:
                return int(sockets[0].getsockname()[1])
        except Exception:
            pass
        return fallback

    async def stop(self) -> None:
        """Gracefully close websockets, tasks, and aiohttp runner."""
        for t in (self._telemetry_task, self._spotify_task):
            if t:
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass

        for ws in list(self.phone_sockets | self.viewer_sockets):
            try:
                await ws.close()
            except Exception:
                pass
        self.phone_sockets.clear()
        self.viewer_sockets.clear()

        if self._runner:
            await self._runner.cleanup()
            self._runner = None
        self.spotify.stop()
        self._vcam.stop()
        self._executor.shutdown(wait=False, cancel_futures=True)

    async def _spotify_fast_loop(self) -> None:
        """Fast 0.45s Spotify monitor so Advertisement & Pause get muted nearly instantaneously."""
        last_sig: tuple[Any, ...] | None = None
        while True:
            await asyncio.sleep(0.45)
            prefs = self.config.data.get("preferences", {})
            auto_mute = bool(prefs.get("spotify_auto_mute", True))
            loop = asyncio.get_running_loop()
            try:
                sp = await loop.run_in_executor(self._executor, self.spotify.snapshot, auto_mute)
            except Exception:
                continue
            sig = (sp.get("running"), sp.get("is_playing"), sp.get("is_ad"), sp.get("muted"), sp.get("track"))
            if sig != last_sig:
                last_sig = sig
                snap = self.telemetry.snapshot()
                snap["spotify"] = sp
                snap["game"] = self.game_monitor.snapshot() if getattr(self.game_monitor, "_simulated_game", None) else {"active": False}
                snap["webcam_active"] = self.webcam_active
                snap["webcam_fps"] = round(self.current_fps, 1)
                snap["phone_count"] = len(self.phone_sockets)
                self._emit_ui("spotify_changed", spotify=sp)
                if self.phone_sockets:
                    await self._broadcast_json(self.phone_sockets, {"type": "telemetry", "telemetry": snap})

    async def _telemetry_loop(self) -> None:
        while True:
            await asyncio.sleep(0.85)
            snap = self.telemetry.snapshot()
            snap["webcam_active"] = self.webcam_active
            snap["webcam_fps"] = round(self.current_fps, 1)
            snap["phone_count"] = len(self.phone_sockets)
            prefs = self.config.data.get("preferences", {})
            auto_mute = bool(prefs.get("spotify_auto_mute", True))
            loop = asyncio.get_running_loop()
            try:
                snap["spotify"] = await loop.run_in_executor(self._executor, self.spotify.snapshot, auto_mute)
            except Exception:
                snap["spotify"] = {"running": False}
            try:
                snap["game"] = await loop.run_in_executor(self._executor, self.game_monitor.snapshot)
            except Exception:
                snap["game"] = {"active": False}
            self._emit_ui("telemetry", telemetry=snap)
            if self.phone_sockets:
                await self._broadcast_json(self.phone_sockets, {"type": "telemetry", "telemetry": snap})
            if self.viewer_sockets:
                await self._broadcast_json(
                    self.viewer_sockets,
                    {
                        "type": "status",
                        "phone_connected": len(self.phone_sockets) > 0,
                        "webcam_active": self.webcam_active,
                        "fps": round(self.current_fps, 1),
                    },
                )

    async def _broadcast_json(self, sockets: set[web.WebSocketResponse], payload: dict[str, Any]) -> None:
        msg = json.dumps(payload, ensure_ascii=False)
        stale: list[web.WebSocketResponse] = []
        for ws in list(sockets):
            if ws.closed:
                stale.append(ws)
                continue
            try:
                await ws.send_str(msg)
            except Exception:
                stale.append(ws)
        for ws in stale:
            sockets.discard(ws)

    async def _broadcast_binary(self, sockets: set[web.WebSocketResponse], data: bytes) -> None:
        stale: list[web.WebSocketResponse] = []
        for ws in list(sockets):
            if ws.closed:
                stale.append(ws)
                continue
            try:
                await ws.send_bytes(data)
            except Exception:
                stale.append(ws)
        for ws in stale:
            sockets.discard(ws)

    def broadcast_config_sync(self) -> None:
        """Thread-safe trigger to push updated deck pages & settings to connected clients."""
        if not self._loop or self._loop.is_closed():
            return
        cfg = self.config.data
        payload = {
            "type": "config_update",
            "pages": self._enrich_pages_with_icons(cfg.get("pages", [])),
            "webcam": cfg.get("webcam", {}),
            "preferences": cfg.get("preferences", {}),
        }
        asyncio.run_coroutine_threadsafe(self._broadcast_json(self.phone_sockets, payload), self._loop)
        asyncio.run_coroutine_threadsafe(
            self._broadcast_json(self.viewer_sockets, {"type": "webcam_settings", "settings": cfg.get("webcam", {})}),
            self._loop,
        )

    def send_webcam_command_sync(self, command: str) -> None:
        """Thread-safe helper to request webcam start/stop on connected phones."""
        if not self._loop or self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(
            self._broadcast_json(self.phone_sockets, {"type": command}),
            self._loop,
        )

    async def _handle_index(self, request: web.Request) -> web.StreamResponse:
        # Redirect plain HTTP LAN phone requests to HTTPS so getUserMedia camera works
        if self.enable_https and not request.secure and request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
            https_port = self.bound_https_port or int(self.config.data.get("https_port", 8443))
            host_only = request.host.split(":")[0]
            qs = f"?{request.query_string}" if request.query_string else ""
            target = f"https://{host_only}:{https_port}/{qs}"
            html = (
                "<!doctype html><html><head><meta charset='utf-8'>"
                f"<meta http-equiv='refresh' content='0;url={target}'>"
                "<title>PulseDeck HTTPS Redirect</title></head>"
                "<body style='background:#0b1120;color:#e2e8f0;font-family:sans-serif;padding:2rem;'>"
                f"<h2>Weiterleitung zu HTTPS…</h2><p><a style='color:#38bdf8' href='{target}'>{target}</a></p>"
                "</body></html>"
            )
            return web.Response(text=html, content_type="text/html")

        index_file = self.web_dir / "index.html"
        if not index_file.is_file():
            return web.Response(text="PulseDeck web UI not found", status=404)
        return self._serve_file(index_file, content_type="text/html", headers={"Cache-Control": "no-cache"})

    def _serve_file(
        self,
        path: Path,
        content_type: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> web.Response:
        """Serve a small static/binary asset via web.Response (safe in frozen Windows EXEs)."""
        if not content_type:
            guessed, _ = mimetypes.guess_type(str(path))
            content_type = guessed or "application/octet-stream"
        data = path.read_bytes()
        return web.Response(body=data, content_type=content_type, headers=headers or {})

    async def _handle_manifest(self, _request: web.Request) -> web.Response:
        path = self.web_dir / "manifest.webmanifest"
        if not path.is_file():
            return web.Response(status=404)
        return self._serve_file(path, content_type="application/manifest+json")

    async def _handle_sw(self, _request: web.Request) -> web.Response:
        path = self.web_dir / "sw.js"
        if not path.is_file():
            return web.Response(status=404)
        return self._serve_file(path, content_type="application/javascript")

    async def _handle_static_web(self, request: web.Request) -> web.Response:
        name = request.path.lstrip("/")
        file_path = (self.web_dir / name).resolve()
        if not file_path.is_file() or file_path.parent != self.web_dir.resolve():
            return web.Response(status=404)
        ext_map = {".css": "text/css", ".js": "application/javascript", ".html": "text/html"}
        return self._serve_file(file_path, content_type=ext_map.get(file_path.suffix.lower()), headers={"Cache-Control": "no-cache"})

    async def _handle_icon(self, request: web.Request) -> web.Response:
        name = Path(request.match_info["name"]).name
        icon_path = ASSETS_DIR / name
        if not icon_path.is_file():
            return web.Response(status=404)
        return self._serve_file(icon_path, content_type="image/png" if icon_path.suffix.lower() == ".png" else None)

    def _enrich_pages_with_icons(self, pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Annotate app buttons that have extractable Windows .exe/.lnk/.ico icons."""
        enriched: list[dict[str, Any]] = []
        for page in pages:
            p_copy = dict(page)
            btns = []
            for btn in page.get("buttons", []):
                b_copy = dict(btn)
                if b_copy.get("action_type") == "app" and extract_button_icon_png(b_copy):
                    b_copy["has_exe_icon"] = True
                btns.append(b_copy)
            p_copy["buttons"] = btns
            enriched.append(p_copy)
        return enriched

    async def _handle_api_config(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        cfg = self.config.data
        snap = self.telemetry.snapshot()
        auto_mute = bool(cfg.get("preferences", {}).get("spotify_auto_mute", True))
        snap["spotify"] = self.spotify.snapshot(auto_mute)
        snap["game"] = self.game_monitor.snapshot()
        return web.json_response(
            {
                "app_name": cfg.get("app_name", "PulseDeck"),
                "http_port": self.bound_http_port or int(cfg.get("http_port", 8444)),
                "pages": self._enrich_pages_with_icons(cfg.get("pages", [])),
                "webcam": cfg.get("webcam", {}),
                "preferences": cfg.get("preferences", {}),
                "telemetry": snap,
                "approvals": list(self._approvals.values())[-20:],
            }
        )

    async def _handle_icon_preview(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        path = request.query.get("path", "").strip()
        label = request.query.get("label", "").strip()
        if not path and not label:
            return web.Response(status=404)
        png = await asyncio.get_running_loop().run_in_executor(
            self._executor,
            extract_button_icon_png,
            {"action_type": "app", "icon_path": path, "action_value": path, "label": label},
        )
        if not png:
            return web.Response(status=404)
        return web.Response(body=png, content_type="image/png")

    async def _handle_button_icon(self, request: web.Request) -> web.Response:
        btn_id = request.match_info["button_id"]
        btn = self.config.find_button(btn_id)
        if not btn or btn.get("action_type") != "app":
            return web.Response(status=404)
        png = await asyncio.get_running_loop().run_in_executor(
            self._executor, extract_button_icon_png, btn
        )
        if not png:
            return web.Response(status=404)
        return web.Response(body=png, content_type="image/png")

    async def _handle_apps_search(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        q = request.query.get("q", "").strip()
        apps = await asyncio.get_running_loop().run_in_executor(self._executor, find_installed_apps, q, 12)
        for app in apps:
            app["has_exe_icon"] = bool(app.get("icon_path"))
        return web.json_response({"ok": True, "apps": apps})

    async def _handle_ai_suggest(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Ungültiges JSON"}, status=400)
        prompt = str(body.get("prompt", "")).strip()
        if not prompt:
            return web.json_response({"ok": False, "error": "Prompt fehlt"}, status=400)
        try:
            res = await asyncio.get_running_loop().run_in_executor(self._executor, suggest_button_from_prompt, prompt)
            return web.json_response({"ok": True, **res})
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

    async def _handle_button_save(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Ungültiges JSON"}, status=400)

        btn_in = body.get("button") if isinstance(body.get("button"), dict) else body
        pages = self.config.data.get("pages", [])
        if not pages:
            return web.json_response({"ok": False, "error": "Keine Deck-Seiten vorhanden"}, status=400)

        page_id = str(body.get("page_id") or pages[0].get("id") or "")
        row = body.get("row")
        col = body.get("col")
        r_int = int(row) if row is not None else None
        c_int = int(col) if col is not None else None

        res = self.config.add_or_update_button(btn_in, page_id=page_id, row=r_int, col=c_int)
        self.broadcast_config_sync()
        self._emit_ui(
            "config_changed",
            page_id=res["page_id"],
            button=res["button"],
            created_page=res.get("created_page"),
        )
        return web.json_response(
            {
                "ok": True,
                "button": res["button"],
                "page_id": res["page_id"],
                "created_page": res.get("created_page"),
            }
        )

    async def _create_and_broadcast_approval(
        self, title: str, message: str, source: str = "Antigravity", confirm_label: str = "✅ Bestätigen", deny_label: str = "❌ Ablehnen"
    ) -> dict[str, Any]:
        app_id = f"apr_{uuid.uuid4().hex[:10]}"
        entry = {
            "id": app_id,
            "title": title,
            "message": message,
            "source": source,
            "confirm_label": confirm_label,
            "deny_label": deny_label,
            "status": "pending",
            "note": "",
            "created_at": time.time(),
            "resolved_at": None,
        }
        self._approvals[app_id] = entry
        if len(self._approvals) > 50:
            oldest = next(iter(self._approvals))
            self._approvals.pop(oldest, None)
            self._approval_events.pop(oldest, None)
        self._approval_events[app_id] = asyncio.Event()
        await self._broadcast_json(self.phone_sockets, {"type": "approval_request", "approval": entry})
        self._emit_ui("approval_requested", approval=entry)
        return entry

    async def _resolve_approval(self, app_id: str, decision: str, note: str = "", responder: str = "phone") -> dict[str, Any] | None:
        entry = self._approvals.get(app_id)
        if not entry:
            return None
        entry["status"] = "approved" if decision in ("approved", "approve", "ok", "yes", "true") else "rejected"
        entry["note"] = note
        entry["responder"] = responder
        entry["resolved_at"] = time.time()
        ev = self._approval_events.get(app_id)
        if ev:
            ev.set()
        await self._broadcast_json(self.phone_sockets, {"type": "approval_resolved", "approval": entry})
        self._emit_ui("approval_resolved", approval=entry)
        return entry

    async def _handle_approvals_list(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        return web.json_response({"ok": True, "approvals": list(self._approvals.values())})

    async def _handle_approval_create(self, request: web.Request) -> web.Response:
        # Localhost or token-authenticated callers (e.g. Antigravity MCP bridge / Studio test)
        if request.remote not in ("127.0.0.1", "::1") and not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Ungültiges JSON"}, status=400)

        entry = await self._create_and_broadcast_approval(
            title=str(body.get("title") or "Antigravity Bestätigung").strip(),
            message=str(body.get("message") or "Bitte auf dem Handy bestätigen.").strip(),
            source=str(body.get("source") or "Antigravity"),
            confirm_label=str(body.get("confirm_label") or "✅ Bestätigen"),
            deny_label=str(body.get("deny_label") or "❌ Ablehnen"),
        )
        wait = request.query.get("wait") == "1" or bool(body.get("wait"))
        if wait:
            timeout = max(1, min(600, int(body.get("timeout_seconds", 120))))
            ev = self._approval_events[entry["id"]]
            try:
                await asyncio.wait_for(ev.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                entry["status"] = "timeout"
        return web.json_response({"ok": True, "approval": entry, "approved": entry["status"] == "approved"})

    async def _handle_approval_get(self, request: web.Request) -> web.Response:
        if request.remote not in ("127.0.0.1", "::1") and not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        app_id = request.match_info["approval_id"]
        entry = self._approvals.get(app_id)
        if not entry:
            return web.json_response({"ok": False, "error": "Nicht gefunden"}, status=404)
        return web.json_response({"ok": True, "approval": entry})

    async def _handle_approval_respond(self, request: web.Request) -> web.Response:
        if request.remote not in ("127.0.0.1", "::1") and not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        app_id = request.match_info["approval_id"]
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Ungültiges JSON"}, status=400)
        entry = await self._resolve_approval(
            app_id,
            decision=str(body.get("decision", "rejected")),
            note=str(body.get("note", "")),
            responder=str(body.get("responder", "phone")),
        )
        if not entry:
            return web.json_response({"ok": False, "error": "Nicht gefunden"}, status=404)
        return web.json_response({"ok": True, "approval": entry})

    async def _handle_notify(self, request: web.Request) -> web.Response:
        if request.remote not in ("127.0.0.1", "::1") and not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Ungültiges JSON"}, status=400)
        payload = {
            "type": "toast_notify",
            "title": str(body.get("title") or "Antigravity"),
            "message": str(body.get("message") or ""),
        }
        await self._broadcast_json(self.phone_sockets, payload)
        self._emit_ui("phone_notified", **payload)
        return web.json_response({"ok": True, "delivered_to": len(self.phone_sockets)})

    async def _handle_api_volume(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        try:
            level = max(0, min(100, int(request.match_info["level"])))
        except ValueError:
            return web.json_response({"ok": False, "error": "Invalid volume"}, status=400)
        ok = await asyncio.get_running_loop().run_in_executor(self._executor, set_system_volume, level)
        return web.json_response({"ok": ok, "volume": level})

    async def _handle_preferences_get(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        return web.json_response({"ok": True, "preferences": self.config.data.get("preferences", {})})

    async def _handle_preferences_post(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Ungültiges JSON"}, status=400)
        patch = body.get("preferences") if isinstance(body.get("preferences"), dict) else body
        if not isinstance(patch, dict):
            return web.json_response({"ok": False, "error": "Ungültige Einstellungen"}, status=400)
        updated = self.config.update_preferences(patch)
        self.broadcast_config_sync()
        self._emit_ui("preferences_changed", preferences=updated)
        return web.json_response({"ok": True, "preferences": updated})

    async def _handle_spotify_volume(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        try:
            level = max(0, min(100, int(request.match_info["level"])))
        except ValueError:
            return web.json_response({"ok": False, "error": "Ungültige Lautstärke"}, status=400)
        loop = asyncio.get_running_loop()
        ok = await loop.run_in_executor(self._executor, set_spotify_volume, level)
        auto_mute = bool(self.config.data.get("preferences", {}).get("spotify_auto_mute", True))
        snap = await loop.run_in_executor(self._executor, self.spotify.snapshot, auto_mute)
        return web.json_response({"ok": ok, "volume": level, "spotify": snap})

    async def _handle_spotify_mute(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        mode = "toggle"
        try:
            body = await request.json()
            mode = str(body.get("mode", "toggle"))
        except Exception:
            pass
        loop = asyncio.get_running_loop()
        auto_mute = bool(self.config.data.get("preferences", {}).get("spotify_auto_mute", True))
        if mode == "on":
            ok = await loop.run_in_executor(self._executor, set_spotify_mute, True)
            snap = await loop.run_in_executor(self._executor, self.spotify.snapshot, auto_mute)
            return web.json_response({"ok": ok, "muted": True, "spotify": snap})
        if mode == "off":
            ok = await loop.run_in_executor(self._executor, set_spotify_mute, False)
            snap = await loop.run_in_executor(self._executor, self.spotify.snapshot, auto_mute)
            return web.json_response({"ok": ok, "muted": False, "spotify": snap})
        res = await loop.run_in_executor(self._executor, toggle_spotify_mute)
        snap = await loop.run_in_executor(self._executor, self.spotify.snapshot, auto_mute)
        return web.json_response({"ok": res is not None, "muted": bool(res), "spotify": snap})

    async def _handle_spotify_action(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        cmd = str(request.match_info["cmd"]).lower()
        if cmd not in ("playpause", "nexttrack", "prevtrack"):
            return web.json_response({"ok": False, "error": "Unbekannter Befehl"}, status=400)
        loop = asyncio.get_running_loop()
        res = await loop.run_in_executor(
            self._executor, self.actions.execute, {"action_type": "media", "action_value": cmd}
        )
        auto_mute = bool(self.config.data.get("preferences", {}).get("spotify_auto_mute", True))
        res["spotify"] = await loop.run_in_executor(self._executor, self.spotify.snapshot, auto_mute)
        return web.json_response(res)

    async def _handle_spotify_lyrics(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        artist = request.query.get("artist", "").strip()
        title = request.query.get("title", "").strip()
        try:
            dur = float(request.query.get("duration", "0") or 0)
        except ValueError:
            dur = 0.0
        loop = asyncio.get_running_loop()
        if not title:
            sp = await loop.run_in_executor(self._executor, self.spotify.snapshot, False)
            if sp.get("is_ad"):
                return web.json_response({"ok": True, "synced": False, "lines": [], "plain": "Spotify Werbung aktiv."})
            artist = str(sp.get("artist") or artist)
            title = str(sp.get("title") or title)
            dur = float(sp.get("duration_sec") or dur)
        data = await loop.run_in_executor(self._executor, get_lyrics_for_track, artist, title, dur)
        return web.json_response(data)

    async def _handle_monitors_get(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        info = await asyncio.get_running_loop().run_in_executor(self._executor, get_preferred_second_screen_info)
        return web.json_response({"ok": True, **info})

    async def _handle_vdd_install(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        ok = launch_virtual_display_installer()
        return web.json_response({"ok": ok})

    async def _handle_display_settings(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        ok = open_windows_display_settings()
        return web.json_response({"ok": ok})

    async def _handle_screen_setup_extended(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        res = await asyncio.get_running_loop().run_in_executor(self._executor, setup_extended_second_screen)
        return web.json_response(res)

    async def _handle_focus_window(self, request: web.Request) -> web.Response:
        if request.remote not in ("127.0.0.1", "::1") and not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        self._emit_ui("focus_window")
        return web.json_response({"ok": True})

    async def _handle_update_status(self, request: web.Request) -> web.Response:
        prefs = self.config.data.get("preferences", {})
        repo = str(prefs.get("github_repo") or DEFAULT_GITHUB_REPO)
        client_ver = str(request.query.get("version") or APP_VERSION)
        res = await asyncio.get_running_loop().run_in_executor(self._executor, check_github_release, repo, client_ver)
        return web.json_response(res)

    async def _handle_screen_ws(self, request: web.Request) -> web.WebSocketResponse:
        """Low-latency binary JPEG second-screen stream + remote touch/mouse input for Tablets."""
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        ws = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024, heartbeat=20)
        await ws.prepare(request)
        self._enable_tcp_nodelay(request)

        loop = asyncio.get_running_loop()
        mon_info = await loop.run_in_executor(self._executor, get_preferred_second_screen_info)
        monitors = mon_info["monitors"]
        state = {
            "monitor_id": int(mon_info["preferred_monitor_id"]),
            "fps": 22,
            "max_width": 1280,
            "quality": 64,
            "stop": False,
        }
        try:
            q_mon = request.query.get("monitor")
            if q_mon is not None and q_mon != "auto":
                state["monitor_id"] = int(q_mon)
        except ValueError:
            pass

        def _active_monitor() -> dict[str, Any]:
            for m in monitors:
                if int(m["id"]) == int(state["monitor_id"]):
                    return m
            return monitors[0]

        await ws.send_str(json.dumps({"type": "monitors", **mon_info, "active_id": _active_monitor()["id"]}, ensure_ascii=False))

        async def _capture_loop() -> None:
            while not state["stop"] and not ws.closed:
                t0 = time.monotonic()
                mon = _active_monitor()
                try:
                    jpeg = await loop.run_in_executor(
                        self._executor,
                        capture_monitor_jpeg,
                        mon,
                        int(state["max_width"]),
                        int(state["quality"]),
                        True,
                    )
                    if not ws.closed and jpeg:
                        await ws.send_bytes(jpeg)
                except (ConnectionResetError, RuntimeError):
                    break
                except Exception:
                    await asyncio.sleep(0.25)
                    continue
                interval = 1.0 / max(5, min(30, int(state["fps"])))
                elapsed = time.monotonic() - t0
                await asyncio.sleep(max(0.008, interval - elapsed))

        sender_task = asyncio.create_task(_capture_loop())
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except json.JSONDecodeError:
                    continue
                mtype = data.get("type")
                if mtype == "select_monitor":
                    mon_info = await loop.run_in_executor(self._executor, get_preferred_second_screen_info)
                    monitors = mon_info["monitors"]
                    try:
                        state["monitor_id"] = int(data.get("id", 0))
                    except (TypeError, ValueError):
                        pass
                    await ws.send_str(json.dumps({"type": "monitors", **mon_info, "active_id": _active_monitor()["id"]}, ensure_ascii=False))
                elif mtype == "screen_settings":
                    if "fps" in data:
                        state["fps"] = max(5, min(30, int(data["fps"])))
                    if "max_width" in data:
                        state["max_width"] = max(640, min(1920, int(data["max_width"])))
                    if "quality" in data:
                        state["quality"] = max(35, min(90, int(data["quality"])))
                elif mtype in ("pointer", "scroll", "key_text"):
                    mon = _active_monitor()
                    await loop.run_in_executor(self._executor, handle_screen_input, data, mon)
        finally:
            state["stop"] = True
            sender_task.cancel()
            try:
                await sender_task
            except asyncio.CancelledError:
                pass
        return ws

    async def _handle_game_apply_setup(self, request: web.Request) -> web.Response:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        game_id = "fortnite"
        try:
            body = await request.json()
            game_id = str(body.get("game_id") or game_id)
        except Exception:
            cur = self.game_monitor.snapshot()
            if cur.get("active"):
                game_id = str(cur.get("id") or "generic")
        res = await asyncio.get_running_loop().run_in_executor(
            self._executor, apply_game_setup_recommendations, game_id
        )
        self._emit_ui("game_setup_applied", game_id=game_id, result=res)
        return web.json_response(res)

    async def _handle_game_simulate(self, request: web.Request) -> web.Response:
        if request.remote not in ("127.0.0.1", "::1") and not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        name = None
        try:
            body = await request.json()
            name = body.get("name")
        except Exception:
            pass
        self.game_monitor.set_simulated_game(name)
        snap = self.game_monitor.snapshot()
        return web.json_response({"ok": True, "game": snap})

    async def _handle_status(self, _request: web.Request) -> web.Response:
        cfg = self.config.data
        return web.json_response(
            {
                "app": "PulseDeck",
                "lan_ips": get_lan_ips(),
                "https_port": self.bound_https_port,
                "http_port": self.bound_http_port,
                "phone_count": len(self.phone_sockets),
                "viewer_count": len(self.viewer_sockets),
                "webcam_active": self.webcam_active,
                "webcam_fps": round(self.current_fps, 1),
                "require_token": bool(cfg.get("require_token", True)),
            }
        )

    @staticmethod
    def _enable_tcp_nodelay(request: web.Request) -> None:
        try:
            sock = request.transport.get_extra_info("socket") if request.transport else None
            if sock is not None:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass

    async def _handle_cam_up_ws(self, request: web.Request) -> web.WebSocketResponse:
        """Unencrypted fast binary WebSocket ingest for phone webcam frames on LAN."""
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")
        ws = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024, heartbeat=20)
        await ws.prepare(request)
        self._enable_tcp_nodelay(request)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    await self._on_phone_frame(msg.data)
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            if not self.phone_sockets:
                self.webcam_active = False
                self.current_fps = 0.0
        return ws

    async def _handle_phone_ws(self, request: web.Request) -> web.WebSocketResponse:
        if not self._check_token(request):
            raise web.HTTPUnauthorized(text="Invalid pairing token")

        ws = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024, heartbeat=20)
        await ws.prepare(request)
        self._enable_tcp_nodelay(request)
        self.phone_sockets.add(ws)
        peer = request.remote or "unknown"
        self._emit_ui("phone_connected", peer=peer, phone_count=len(self.phone_sockets))

        cfg = self.config.data
        init_snap = self.telemetry.snapshot()
        auto_mute = bool(cfg.get("preferences", {}).get("spotify_auto_mute", True))
        init_snap["spotify"] = self.spotify.snapshot(auto_mute)
        init_snap["game"] = self.game_monitor.snapshot()
        await ws.send_str(
            json.dumps(
                {
                    "type": "init",
                    "app_name": cfg.get("app_name", "PulseDeck"),
                    "http_port": self.bound_http_port or int(cfg.get("http_port", 8444)),
                    "pages": self._enrich_pages_with_icons(cfg.get("pages", [])),
                    "webcam": cfg.get("webcam", {}),
                    "preferences": cfg.get("preferences", {}),
                    "telemetry": init_snap,
                    "pending_approvals": [a for a in self._approvals.values() if a.get("status") == "pending"],
                },
                ensure_ascii=False,
            )
        )

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    await self._on_phone_text(ws, msg.data)
                elif msg.type == WSMsgType.BINARY:
                    await self._on_phone_frame(msg.data)
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            self.phone_sockets.discard(ws)
            if not self.phone_sockets:
                self.webcam_active = False
                self.current_fps = 0.0
            self._emit_ui("phone_disconnected", peer=peer, phone_count=len(self.phone_sockets))

        return ws

    async def _on_phone_text(self, ws: web.WebSocketResponse, raw: str) -> None:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return

        msg_type = data.get("type")
        if msg_type == "trigger":
            btn_id = str(data.get("button_id", ""))
            btn = self.config.find_button(btn_id)
            if not btn:
                await ws.send_str(json.dumps({"type": "action_result", "ok": False, "error": "Button nicht gefunden"}))
                return
            result = await asyncio.get_running_loop().run_in_executor(self._executor, self.actions.execute, btn)
            self._emit_ui("button_triggered", button=btn, result=result)
            await ws.send_str(json.dumps({"type": "action_result", "button_id": btn_id, **result}, ensure_ascii=False))

        elif msg_type == "webcam_open":
            self.webcam_active = True
            await asyncio.get_running_loop().run_in_executor(self._executor, self._handle_webcam_trigger, "open")
            await self._broadcast_json(
                self.viewer_sockets,
                {"type": "status", "phone_connected": True, "webcam_active": True, "fps": round(self.current_fps, 1)},
            )

        elif msg_type == "webcam_close":
            self.webcam_active = False
            self.current_fps = 0.0
            self._emit_ui("webcam_closed")
            await self._broadcast_json(
                self.viewer_sockets,
                {"type": "status", "phone_connected": len(self.phone_sockets) > 0, "webcam_active": False, "fps": 0.0},
            )

        elif msg_type == "webcam_settings":
            patch = data.get("settings")
            if isinstance(patch, dict):
                updated = self.config.update_webcam(patch)
                await self._broadcast_json(self.viewer_sockets, {"type": "webcam_settings", "settings": updated})
                await self._broadcast_json(self.phone_sockets, {"type": "webcam_settings", "settings": updated})
                self._emit_ui("webcam_settings", settings=updated)

        elif msg_type == "approval_respond":
            app_id = str(data.get("id", ""))
            decision = str(data.get("decision", "rejected"))
            note = str(data.get("note", ""))
            await self._resolve_approval(app_id, decision=decision, note=note, responder="phone")

        elif msg_type == "ping":
            await ws.send_str(json.dumps({"type": "pong"}))

    def send_approval_sync(self, title: str, message: str, source: str = "Antigravity") -> None:
        """Thread-safe trigger to send a confirmation request to connected phones."""
        if not self._loop or self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(
            self._create_and_broadcast_approval(title=title, message=message, source=source),
            self._loop,
        )

    @staticmethod
    def _needs_transform(settings: dict[str, Any]) -> bool:
        return bool(
            settings.get("mirror", False)
            or settings.get("flip", False)
            or int(settings.get("rotate", 0)) % 360 != 0
            or float(settings.get("zoom", 1.0)) > 1.01
            or abs(float(settings.get("brightness", 1.0)) - 1.0) > 0.02
            or abs(float(settings.get("contrast", 1.0)) - 1.0) > 0.02
            or abs(float(settings.get("saturation", 1.0)) - 1.0) > 0.02
        )

    async def _push_latest_to_viewers(self) -> None:
        frame = self.latest_processed_frame
        if not frame or not self.viewer_sockets:
            return
        await self._broadcast_binary(self.viewer_sockets, frame)

    async def _on_phone_frame(self, raw_jpeg: bytes) -> None:
        settings = self.config.data.get("webcam", {})
        if settings.get("paused", False):
            return

        self.webcam_active = True
        self.latest_raw_frame = raw_jpeg
        if self._needs_transform(settings):
            processed = await asyncio.get_running_loop().run_in_executor(self._executor, process_webcam_frame, raw_jpeg, settings)
        else:
            processed = raw_jpeg
        self.latest_processed_frame = processed
        self.frame_seq += 1

        self._fps_count += 1
        now = time.monotonic()
        elapsed = now - self._fps_last
        if elapsed >= 1.0:
            self.current_fps = self._fps_count / elapsed
            self._fps_count = 0
            self._fps_last = now

        # Feed frame into Virtual Cam only when PulseDeckWebcam viewer isn't driving it exclusively
        if not self._vcam_owners:
            if not self._vcam.enabled:
                self._vcam.start()
            self._vcam.push_jpeg(processed)

        if self._frame_cond:
            async with self._frame_cond:
                self._frame_cond.notify_all()

        if self.viewer_sockets and (self._viewer_send_task is None or self._viewer_send_task.done()):
            self._viewer_send_task = asyncio.create_task(self._push_latest_to_viewers())

    async def _handle_viewer_ws(self, _request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024, heartbeat=20)
        await ws.prepare(_request)
        self.viewer_sockets.add(ws)

        cfg = self.config.data
        await ws.send_str(
            json.dumps(
                {
                    "type": "init",
                    "settings": cfg.get("webcam", {}),
                    "phone_connected": len(self.phone_sockets) > 0,
                    "webcam_active": self.webcam_active,
                    "fps": round(self.current_fps, 1),
                    "obs_view_url": f"http://127.0.0.1:{self.bound_http_port or cfg.get('http_port', 8444)}/cam/view",
                    "obs_mjpeg_url": f"http://127.0.0.1:{self.bound_http_port or cfg.get('http_port', 8444)}/cam/stream",
                },
                ensure_ascii=False,
            )
        )
        if self.latest_processed_frame:
            await ws.send_bytes(self.latest_processed_frame)

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except json.JSONDecodeError:
                        continue
                    mtype = data.get("type")
                    if mtype == "webcam_settings" and isinstance(data.get("settings"), dict):
                        updated = self.config.update_webcam(data["settings"])
                        await self._broadcast_json(self.phone_sockets, {"type": "webcam_settings", "settings": updated})
                        await self._broadcast_json(self.viewer_sockets, {"type": "webcam_settings", "settings": updated})
                        self._emit_ui("webcam_settings", settings=updated)
                    elif mtype in ("webcam_start", "webcam_stop"):
                        await self._broadcast_json(self.phone_sockets, {"type": mtype})
                    elif mtype == "vcam_owner":
                        if bool(data.get("active")):
                            self._vcam_owners.add(ws)
                            if self._vcam.enabled:
                                self._vcam.stop()
                        else:
                            self._vcam_owners.discard(ws)
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            self.viewer_sockets.discard(ws)
            self._vcam_owners.discard(ws)

        return ws

    async def _handle_single_frame(self, _request: web.Request) -> web.Response:
        if not self.latest_processed_frame:
            return web.Response(status=204)
        return web.Response(body=self.latest_processed_frame, content_type="image/jpeg")

    async def _handle_apk_download(self, _request: web.Request) -> web.Response:
        for candidate in (
            ASSETS_DIR / "PulseDeck.apk",
            PROJECT_ROOT / "dist" / "PulseDeck.apk",
            PROJECT_ROOT.parent / "PulseDeck.apk",
            PROJECT_ROOT / "PulseDeck.apk",
        ):
            if candidate.is_file():
                return self._serve_file(
                    candidate,
                    content_type="application/vnd.android.package-archive",
                    headers={"Content-Disposition": 'attachment; filename="PulseDeck.apk"'},
                )
        return web.Response(text="PulseDeck.apk not found", status=404)

    async def _handle_mjpeg_stream(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(
            status=200,
            reason="OK",
            headers={
                "Content-Type": "multipart/x-mixed-replace; boundary=pulsedeckframe",
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
            },
        )
        await resp.prepare(request)
        last_seq = -1

        try:
            while True:
                if self.latest_processed_frame and self.frame_seq != last_seq:
                    frame = self.latest_processed_frame
                    last_seq = self.frame_seq
                    header = (
                        b"--pulsedeckframe\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        + f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii")
                    )
                    await resp.write(header + frame + b"\r\n")
                if self._frame_cond:
                    async with self._frame_cond:
                        try:
                            await asyncio.wait_for(self._frame_cond.wait(), timeout=1.0)
                        except asyncio.TimeoutError:
                            pass
                else:
                    await asyncio.sleep(0.1)
        except (asyncio.CancelledError, ConnectionResetError):
            pass
        return resp

    async def _handle_obs_view(self, _request: web.Request) -> web.Response:
        html = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>PulseDeck OBS Webcam</title>
<style>
  html, body {
    margin: 0; padding: 0; width: 100%; height: 100%;
    background: #000; overflow: hidden; display: flex;
    align-items: center; justify-content: center;
  }
  img {
    width: 100%; height: 100%; object-fit: contain; display: block;
  }
</style>
</head>
<body>
  <img id="cam" src="/cam/stream" alt="PulseDeck Webcam Stream">
  <script>
    const img = document.getElementById('cam');
    img.onerror = () => setTimeout(() => { img.src = '/cam/stream?t=' + Date.now(); }, 1000);
  </script>
</body>
</html>"""
        return web.Response(text=html, content_type="text/html")


class ServerThread:
    """Runs PulseDeckServer inside a dedicated daemon thread for PySide6 integration."""

    def __init__(self, server: PulseDeckServer) -> None:
        self.server = server
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self.startup_error: Exception | None = None

    def start(self) -> None:
        """Start the background asyncio thread and wait until sockets are bound."""
        self._thread = threading.Thread(target=self._run, name="PulseDeckServerThread", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=10.0)
        if self.startup_error:
            raise self.startup_error

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self.server.start())
        except Exception as exc:
            self.startup_error = exc
            self._ready.set()
            return
        self._ready.set()
        try:
            loop.run_forever()
        finally:
            loop.run_until_complete(self.server.stop())
            loop.close()

    def stop(self) -> None:
        """Stop the background event loop and wait briefly for thread exit."""
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
