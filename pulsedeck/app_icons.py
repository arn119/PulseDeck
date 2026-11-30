"""Windows executable, shortcut, and image icon extraction for PulseDeck tiles."""

from __future__ import annotations

import configparser
import io
import os
import shlex
import shutil
import sys
from pathlib import Path
from typing import Any

_ICON_CACHE: dict[str, bytes | None] = {}


def _resolve_url_icon(url_path: str) -> str | None:
    try:
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(url_path, encoding="utf-8", errors="ignore")
        ico = cp.get("InternetShortcut", "IconFile", fallback="").strip().strip('"')
        if ico and os.path.isfile(ico):
            return ico
    except Exception:
        pass
    return None


def resolve_executable(command: str) -> str | None:
    """Resolve an app command, shortcut, or icon path to a readable file on disk."""
    cmd = (command or "").strip()
    if not cmd or "://" in cmd:
        return None
    cleaned = cmd.strip('"')
    if os.path.isfile(cleaned):
        resolved = cleaned
    else:
        try:
            parts = shlex.split(cmd, posix=False)
        except ValueError:
            parts = cmd.split()
        if not parts:
            return None
        exe = parts[0].strip('"')
        if os.path.isabs(exe) and os.path.isfile(exe):
            resolved = exe
        else:
            resolved = shutil.which(exe) or (shutil.which(exe + ".exe") if not exe.lower().endswith(".exe") else None)

    if not resolved or not os.path.isfile(resolved):
        return None

    if resolved.lower().endswith(".url"):
        ico = _resolve_url_icon(resolved)
        if ico:
            resolved = ico

    # Ignore 0-byte WindowsApps App Execution Alias reparse points
    if "windowsapps" in resolved.lower():
        try:
            if os.stat(resolved).st_size == 0:
                return None
        except OSError:
            return None
    return resolved


def extract_exe_icon_png(command: str, size: int = 64) -> bytes | None:
    """Extract the associated icon of an executable, .lnk, .ico, or image file as PNG bytes."""
    resolved = resolve_executable(command)
    if not resolved:
        return None
    cache_key = f"{resolved.lower()}::{size}"
    if cache_key in _ICON_CACHE:
        return _ICON_CACHE[cache_key]

    png_bytes: bytes | None = None
    low = resolved.lower()
    if low.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".ico")):
        try:
            from PIL import Image

            with Image.open(resolved) as im:
                im = im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="PNG")
                png_bytes = buf.getvalue()
        except Exception:
            png_bytes = None

    if png_bytes is None and sys.platform == "win32":
        png_bytes = _extract_with_win32(resolved, size=size)

    _ICON_CACHE[cache_key] = png_bytes
    return png_bytes


def extract_button_icon_png(button: dict[str, Any], size: int = 64) -> bytes | None:
    """Resolve the best PNG icon for a button from icon_path, action_value, or installed app lookup."""
    if not button:
        return None
    for cand in (str(button.get("icon_path") or "").strip(), str(button.get("action_value") or "").strip()):
        if cand:
            png = extract_exe_icon_png(cand, size=size)
            if png:
                return png

    if str(button.get("action_type", "")).lower() == "app" and button.get("label"):
        try:
            from pulsedeck.app_finder import find_installed_apps

            matches = find_installed_apps(str(button.get("label", "")), limit=1)
            if matches and matches[0].get("icon_path"):
                png = extract_exe_icon_png(str(matches[0]["icon_path"]), size=size)
                if png:
                    return png
        except Exception:
            pass
    return None


def _extract_with_win32(file_path: str, size: int = 64) -> bytes | None:
    """Extract a crisp RGBA PNG icon via Win32 ExtractIconExW / SHGetFileInfoW + Pillow."""
    try:
        import ctypes
        from ctypes import wintypes
        from PIL import Image

        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        shell32 = ctypes.windll.shell32

        hicon = None
        if file_path.lower().endswith((".exe", ".dll", ".ico")):
            large = (wintypes.HICON * 1)()
            count = shell32.ExtractIconExW(file_path, 0, large, None, 1)
            if count > 0 and large[0]:
                hicon = large[0]

        if not hicon:
            class SHFILEINFOW(ctypes.Structure):
                _fields_ = [
                    ("hIcon", wintypes.HICON),
                    ("iIcon", ctypes.c_int),
                    ("dwAttributes", wintypes.DWORD),
                    ("szDisplayName", wintypes.WCHAR * 260),
                    ("szTypeName", wintypes.WCHAR * 80),
                ]

            shfi = SHFILEINFOW()
            # SHGFI_ICON | SHGFI_LARGEICON
            res = shell32.SHGetFileInfoW(file_path, 0, ctypes.byref(shfi), ctypes.sizeof(shfi), 0x000000100)
            if res and shfi.hIcon:
                hicon = shfi.hIcon

        if not hicon:
            return None

        try:
            class BITMAPINFOHEADER(ctypes.Structure):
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

            icon_size = 32
            hdc_screen = user32.GetDC(0)
            hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
            hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, icon_size, icon_size)
            old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

            bmi = BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.biWidth = icon_size
            bmi.biHeight = -icon_size
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0

            ppv_bits = ctypes.c_void_p()
            hdib = gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), 0, ctypes.byref(ppv_bits), None, 0)
            if hdib:
                gdi32.SelectObject(hdc_mem, hdib)
                ctypes.memset(ppv_bits, 0, icon_size * icon_size * 4)
                user32.DrawIconEx(hdc_mem, 0, 0, hicon, icon_size, icon_size, 0, None, 0x0003)
                raw = ctypes.string_at(ppv_bits, icon_size * icon_size * 4)
                img = Image.frombuffer("RGBA", (icon_size, icon_size), raw, "raw", "BGRA", 0, 1).copy()
                if size != icon_size:
                    img = img.resize((size, size), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                gdi32.DeleteObject(hdib)
                gdi32.SelectObject(hdc_mem, old_bmp)
                gdi32.DeleteObject(hbmp)
                gdi32.DeleteDC(hdc_mem)
                user32.ReleaseDC(0, hdc_screen)
                return buf.getvalue()

            gdi32.SelectObject(hdc_mem, old_bmp)
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(0, hdc_screen)
        finally:
            user32.DestroyIcon(hicon)
    except Exception:
        return None
    return None
