"""Tablet 2nd Screen capture (multi-monitor Win32 GDI BitBlt), remote touch/mouse control, and Virtual Display setup."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import io
import os
import subprocess
import sys
from typing import Any

from PIL import Image, ImageDraw


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", _BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def list_monitors() -> list[dict[str, Any]]:
    """Return active Windows displays sorted cleanly with Primary and Extended monitors."""
    if sys.platform != "win32":
        return [{"id": 0, "device": "DISPLAY1", "name": "Bildschirm 1 (1920×1080)", "left": 0, "top": 0, "width": 1920, "height": 1080, "primary": True}]

    monitors: list[dict[str, Any]] = []
    try:
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        try:
            shcore = ctypes.WinDLL("shcore")
            shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware v2 so pixels are 1:1
        except Exception:
            pass

        MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        u32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), MONITORENUMPROC, wintypes.LPARAM]
        u32.EnumDisplayMonitors.restype = wintypes.BOOL
        u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFOEXW)]
        u32.GetMonitorInfoW.restype = wintypes.BOOL

        def cb(hmon: int, _hdc: int, _rect: Any, _lp: int) -> bool:
            mi = _MONITORINFOEXW()
            mi.cbSize = ctypes.sizeof(_MONITORINFOEXW)
            if u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                w = int(mi.rcMonitor.right - mi.rcMonitor.left)
                h = int(mi.rcMonitor.bottom - mi.rcMonitor.top)
                is_prim = bool(mi.dwFlags & 1)
                idx = len(monitors)
                tag = "Primär" if is_prim else "Erweitert (2. Monitor)"
                monitors.append(
                    {
                        "id": idx,
                        "device": mi.szDevice,
                        "name": f"Bildschirm {idx + 1} · {tag} ({w}×{h})",
                        "left": int(mi.rcMonitor.left),
                        "top": int(mi.rcMonitor.top),
                        "width": w,
                        "height": h,
                        "primary": is_prim,
                    }
                )
            return True

        u32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
    except Exception:
        pass

    if not monitors:
        monitors.append({"id": 0, "device": "DISPLAY1", "name": "Bildschirm 1 (Standard)", "left": 0, "top": 0, "width": 1920, "height": 1080, "primary": True})
    return monitors


def get_preferred_second_screen_info() -> dict[str, Any]:
    """Return monitor list plus Virtual Display Driver / extended-screen availability."""
    mons = list_monitors()
    extended = [m for m in mons if not m.get("primary")]
    preferred_id = extended[0]["id"] if extended else mons[0]["id"]
    return {
        "monitors": mons,
        "has_extended_display": len(extended) > 0,
        "preferred_monitor_id": preferred_id,
    }


def capture_monitor_jpeg(
    monitor: dict[str, Any],
    max_width: int = 1280,
    quality: int = 65,
    draw_cursor: bool = True,
) -> bytes:
    """Capture a single Windows monitor via fast Win32 BitBlt into RGB JPEG bytes."""
    if sys.platform != "win32":
        im = Image.new("RGB", (640, 360), color=(14, 22, 34))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality)
        return buf.getvalue()

    left = int(monitor.get("left", 0))
    top = int(monitor.get("top", 0))
    w = max(16, int(monitor.get("width", 1920)))
    h = max(16, int(monitor.get("height", 1080)))

    u32 = ctypes.WinDLL("user32", use_last_error=True)
    g32 = ctypes.WinDLL("gdi32", use_last_error=True)

    u32.GetDC.argtypes = [wintypes.HWND]
    u32.GetDC.restype = wintypes.HDC
    u32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    u32.ReleaseDC.restype = ctypes.c_int
    u32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
    u32.GetCursorPos.restype = wintypes.BOOL

    g32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    g32.CreateCompatibleDC.restype = wintypes.HDC
    g32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    g32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    g32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    g32.SelectObject.restype = wintypes.HGDIOBJ
    g32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    g32.BitBlt.restype = wintypes.BOOL
    g32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(_BITMAPINFO), wintypes.UINT]
    g32.GetDIBits.restype = ctypes.c_int
    g32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    g32.DeleteObject.restype = wintypes.BOOL
    g32.DeleteDC.argtypes = [wintypes.HDC]
    g32.DeleteDC.restype = wintypes.BOOL

    hdc_screen = u32.GetDC(None)
    hdc_mem = g32.CreateCompatibleDC(hdc_screen)
    hbmp = g32.CreateCompatibleBitmap(hdc_screen, w, h)
    old = g32.SelectObject(hdc_mem, hbmp)

    try:
        # 0x40CC0020 = SRCCOPY | CAPTUREBLT (captures layered/translucent Win11 windows too)
        blt_ok = bool(g32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, left, top, 0x40CC0020))

        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB

        raw_buf = (ctypes.c_ubyte * (w * h * 4))()
        bits_ok = g32.GetDIBits(hdc_mem, hbmp, 0, h, raw_buf, ctypes.byref(bmi), 0)
        if blt_ok and bits_ok:
            img = Image.frombuffer("RGBA", (w, h), raw_buf, "raw", "BGRA", 0, 1).convert("RGB")
        else:
            try:
                from PIL import ImageGrab
                img = ImageGrab.grab(bbox=(left, top, left + w, top + h), all_screens=True).convert("RGB")
            except Exception:
                # Transient UAC / Lock-Screen / Monitor-Standby: return status card instead of crashing stream
                pw = min(max_width or 1280, w)
                ph = max(360, int(pw * h / max(1, w)))
                img = Image.new("RGB", (pw, ph), color=(10, 15, 24))
                d = ImageDraw.Draw(img)
                d.text(
                    (pw // 2 - 190, ph // 2 - 12),
                    "Windows Desktop voruebergehend gesperrt / Standby — warte auf Entsperrung...",
                    fill=(148, 163, 184),
                )
    finally:
        g32.SelectObject(hdc_mem, old)
        g32.DeleteObject(hbmp)
        g32.DeleteDC(hdc_mem)
        u32.ReleaseDC(None, hdc_screen)

    if draw_cursor:
        pt = _POINT()
        if u32.GetCursorPos(ctypes.byref(pt)):
            cx = int(pt.x) - left
            cy = int(pt.y) - top
            if 0 <= cx < w and 0 <= cy < h:
                draw = ImageDraw.Draw(img)
                r = max(5, w // 240)
                draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(45, 212, 191), outline=(10, 15, 20), width=2)

    if max_width and w > max_width:
        scale = max_width / float(w)
        nw = max(16, int(w * scale) & ~1)
        nh = max(16, int(h * scale) & ~1)
        img = img.resize((nw, nh), Image.Resampling.BILINEAR)

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=max(30, min(92, int(quality))), optimize=False)
    return out.getvalue()


def handle_screen_input(msg: dict[str, Any], monitor: dict[str, Any]) -> bool:
    """Translate normalized Tablet touch/mouse events into real Windows input on the target monitor."""
    if sys.platform != "win32":
        return False
    kind = str(msg.get("type") or "")
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    u32.SetCursorPos.restype = wintypes.BOOL
    u32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]

    if kind in ("pointer", "scroll"):
        nx = max(0.0, min(1.0, float(msg.get("nx", 0.5))))
        ny = max(0.0, min(1.0, float(msg.get("ny", 0.5))))
        left = int(monitor.get("left", 0))
        top = int(monitor.get("top", 0))
        w = max(1, int(monitor.get("width", 1920)))
        h = max(1, int(monitor.get("height", 1080)))
        px = left + int(round(nx * (w - 1)))
        py = top + int(round(ny * (h - 1)))
        u32.SetCursorPos(px, py)

        if kind == "scroll":
            dy = int(msg.get("dy", -120))
            u32.mouse_event(0x0800, 0, 0, ctypes.c_uint32(dy).value, 0)  # MOUSEEVENTF_WHEEL
            return True

        act = str(msg.get("action") or "click")
        if act == "move":
            return True
        if act == "down":
            u32.mouse_event(0x0002, 0, 0, 0, 0)
        elif act == "up":
            u32.mouse_event(0x0004, 0, 0, 0, 0)
        elif act == "click":
            u32.mouse_event(0x0002, 0, 0, 0, 0)
            u32.mouse_event(0x0004, 0, 0, 0, 0)
        elif act == "dblclick":
            for _ in range(2):
                u32.mouse_event(0x0002, 0, 0, 0, 0)
                u32.mouse_event(0x0004, 0, 0, 0, 0)
        elif act == "right_click":
            u32.mouse_event(0x0008, 0, 0, 0, 0)
            u32.mouse_event(0x0010, 0, 0, 0, 0)
        return True

    if kind == "key_text":
        txt = str(msg.get("text") or "")
        if txt:
            import pyautogui

            pyautogui.write(txt, interval=0.01)
            return True
    return False


def launch_virtual_display_installer() -> bool:
    """Open winget installer for Windows Virtual Display Driver so Windows adds a real Extended Display 2."""
    if sys.platform != "win32":
        return False
    cmd = "winget install -e --id VirtualDrivers.Virtual-Display-Driver --accept-package-agreements --accept-source-agreements"
    try:
        subprocess.Popen(
            ["cmd", "/c", "start", "PulseDeck 2. Monitor Setup (Virtual Display Driver)", "powershell", "-NoExit", "-Command", cmd],
            shell=False,
        )
        return True
    except Exception:
        return False


def open_windows_display_settings() -> bool:
    """Open Windows Display Settings directly for Extend Desktop ('Diese Anzeigen erweitern')."""
    if sys.platform != "win32":
        return False
    try:
        os.startfile("ms-settings:display")
        return True
    except Exception:
        return False


def setup_extended_second_screen() -> dict[str, Any]:
    """Try switching Windows to Extended mode first; if only 1 monitor exists, launch Virtual Display setup."""
    info = get_preferred_second_screen_info()
    if info.get("has_extended_display"):
        return {
            "ok": True,
            "action": "already_extended",
            "message": "Erweiterter 2. Monitor ist bereits aktiv!",
            **info,
        }

    if sys.platform == "win32":
        import time

        # If a second display (physical or VDD) is connected but mirrored/disabled, extend immediately
        try:
            subprocess.run(
                ["DisplaySwitch.exe", "/extend"],
                timeout=3.0,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            time.sleep(0.9)
            info_after = get_preferred_second_screen_info()
            if info_after.get("has_extended_display"):
                return {
                    "ok": True,
                    "action": "extended_switched",
                    "message": "Windows auf „Anzeigen erweitern“ umgestellt — 2. Monitor bereit!",
                    **info_after,
                }
        except Exception:
            pass

        vdd_started = launch_virtual_display_installer()
        open_windows_display_settings()
        return {
            "ok": vdd_started,
            "action": "vdd_installer_launched",
            "message": (
                "Nur 1 Monitor gefunden — Virtual Display Driver Setup & Anzeige-Einstellungen wurden am PC geöffnet. "
                "Nach der Treiber-Installation in Windows auf „Diese Anzeigen erweitern“ stellen."
            ),
            **get_preferred_second_screen_info(),
        }

    return {"ok": False, "action": "unsupported", "message": "Nur unter Windows unterstützt.", **info}
