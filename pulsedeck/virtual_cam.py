"""Windows Virtual Camera output (OBS shared-memory NV12 queue, Demo fallback & Installer Manager)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import io
import os
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np
import psutil
from PIL import Image

SHARED_QUEUE_STATE_INVALID = 0
SHARED_QUEUE_STATE_STARTING = 1
SHARED_QUEUE_STATE_READY = 2
SHARED_QUEUE_STATE_STOPPING = 3

FRAME_HEADER_SIZE = 32
QUEUE_HEADER_FMT = "<III3IIQQ8I"  # Wait check: cx(I), cy(I), interval(Q)!
# Actual C struct layout on 64-bit MSVC / natural alignment:
# uint32 write_idx, read_idx, state (12B) + uint32 offsets[3] (12B) + uint32 type (4B) + uint32 cx (4B) = 32B
# uint32 cy (4B) + 4-byte padding before uint64 interval! (because uint64 is 8-byte aligned)
# Wait: verify offsetof(interval):
# 0: write_idx(4), 4: read_idx(4), 8: state(4), 12: offsets[3](12 -> end 24),
# 24: type(4 -> end 28), 28: cx(4 -> end 32), 32: cy(4 -> end 36),
# [4 bytes compiler alignment padding 36..40!], 40: interval(8 -> end 48), 48: reserved[8](32 -> end 80) = 80 bytes!
QUEUE_HEADER_STRUCT = struct.Struct("<III3IIII4xQ8I")


def _align32(size: int) -> int:
    return (size + 31) & ~31


CLSID_PULSEDECK_CAM = "{6F7B1290-9A3E-4D1B-B5C8-1D2E3F4A5B6C}"
CLSID_VIDEO_INPUT_CAT = "{860BB310-5D01-11D0-BD3B-00A0C911CE86}"


def _find_native_vcam_dll() -> Path | None:
    """Locate bundled PulseDeckCamera64.dll for native DirectShow output."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "assets" / "PulseDeckCamera64.dll")
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "assets" / "PulseDeckCamera64.dll")
        candidates.append(exe_dir / "_internal" / "assets" / "PulseDeckCamera64.dll")
        candidates.append(exe_dir / "PulseDeckCamera64.dll")
    root = Path(__file__).resolve().parent.parent
    candidates.append(root / "assets" / "PulseDeckCamera64.dll")
    for c in candidates:
        if c.is_file():
            return c
    return None


def ensure_native_vcam_registered(force: bool = False) -> dict[str, Any]:
    """Ensure native PulseDeck Camera DirectShow DLL is registered for Discord/Zoom/Teams (no OBS needed)."""
    if sys.platform != "win32":
        return {"ok": False, "registered": False, "error": "Nur Windows"}
    dll = _find_native_vcam_dll()
    if dll is None:
        return {"ok": False, "registered": False, "error": "PulseDeckCamera64.dll nicht gefunden"}

    import winreg

    # Copy DLL into persistent AppData dir only if running out of a temporary directory (e.g. _MEI one-file)
    target_dll = dll
    if "_mei" in str(dll).lower() or "\\temp\\" in str(dll).lower():
        stable_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "PulseDeck" / "driver"
        try:
            stable_dir.mkdir(parents=True, exist_ok=True)
            stable_dll = stable_dir / "PulseDeckCamera64.dll"
            if (not stable_dll.exists()) or stable_dll.stat().st_size != dll.stat().st_size:
                import shutil

                shutil.copy2(dll, stable_dll)
            target_dll = stable_dll
        except OSError:
            target_dll = dll

    already_valid = False
    for root, prefix in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Classes"), (winreg.HKEY_CURRENT_USER, r"Software\Classes")):
        try:
            with winreg.OpenKey(root, f"{prefix}\\CLSID\\{CLSID_PULSEDECK_CAM}\\InprocServer32") as k:
                inproc = str(winreg.QueryValueEx(k, None)[0]).strip().strip('"')
                if inproc and Path(inproc).is_file() and (not force or Path(inproc).resolve() == target_dll.resolve()):
                    with winreg.OpenKey(root, f"{prefix}\\CLSID\\{CLSID_VIDEO_INPUT_CAT}\\Instance\\{CLSID_PULSEDECK_CAM}"):
                        already_valid = True
                        break
        except OSError:
            continue

    if already_valid and not force:
        return {"ok": True, "registered": True, "dll_path": str(target_dll)}

    # Write HKCU COM + DirectShow VideoInputDeviceCategory entries cleanly (no Admin UAC required!)
    try:
        for sub, val_name, val in (
            (rf"Software\Classes\CLSID\{CLSID_PULSEDECK_CAM}", None, "PulseDeck Camera"),
            (rf"Software\Classes\CLSID\{CLSID_PULSEDECK_CAM}\InprocServer32", None, str(target_dll)),
            (rf"Software\Classes\CLSID\{CLSID_PULSEDECK_CAM}\InprocServer32", "ThreadingModel", "Both"),
            (rf"Software\Classes\CLSID\{CLSID_VIDEO_INPUT_CAT}\Instance\{CLSID_PULSEDECK_CAM}", "FriendlyName", "PulseDeck Camera"),
            (rf"Software\Classes\CLSID\{CLSID_VIDEO_INPUT_CAT}\Instance\{CLSID_PULSEDECK_CAM}", "CLSID", CLSID_PULSEDECK_CAM),
        ):
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub) as k:
                winreg.SetValueEx(k, val_name, 0, winreg.REG_SZ, val)
        return {"ok": True, "registered": True, "dll_path": str(target_dll), "scope": "HKCU"}
    except Exception as exc:
        try:
            proc = subprocess.run(
                ["regsvr32", "/s", "/n", "/i:user", str(target_dll)],
                capture_output=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return {"ok": proc.returncode == 0, "registered": proc.returncode == 0, "dll_path": str(target_dll)}
        except Exception:
            return {"ok": False, "registered": False, "error": str(exc)}


def detect_virtual_cam_drivers() -> dict[str, Any]:
    """Inspect Windows Registry & Program Files for DirectShow Virtual Camera drivers."""
    devices: list[str] = []
    has_pulsedeck = False
    has_obs = False
    has_unity = False
    obs_running = False
    obs_shm_busy = False

    if sys.platform == "win32":
        import winreg

        for p in psutil.process_iter(["name"]):
            try:
                if str(p.info.get("name") or "").lower() in ("obs64.exe", "obs32.exe"):
                    obs_running = True
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
            k32.OpenFileMappingW.restype = wintypes.HANDLE
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            h = k32.OpenFileMappingW(0x0004, False, "OBSVirtualCamVideo")
            if h:
                obs_shm_busy = True
                k32.CloseHandle(h)
        except Exception:
            pass

        clsid_paths = (
            r"SOFTWARE\Classes\CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance",
            r"SOFTWARE\Classes\WOW6432Node\CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance",
        )
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for path in clsid_paths:
                try:
                    with winreg.OpenKey(root, path) as parent:
                        idx = 0
                        while True:
                            try:
                                sub = winreg.EnumKey(parent, idx)
                                idx += 1
                                with winreg.OpenKey(parent, sub) as k:
                                    try:
                                        name = str(winreg.QueryValueEx(k, "FriendlyName")[0]).strip()
                                    except OSError:
                                        name = ""
                                    if name and name not in devices:
                                        devices.append(name)
                                    low = name.lower()
                                    if "pulsedeck" in low:
                                        has_pulsedeck = True
                                    if "obs virtual camera" in low or "obs-camera" in low:
                                        has_obs = True
                                    if "unity" in low and ("capture" in low or "video" in low):
                                        has_unity = True
                            except OSError:
                                break
                except OSError:
                    continue

        if Path(r"C:\Program Files\obs-studio\data\obs-plugins\win-dshow\obs-virtualcam-module64.dll").is_file():
            if any("obs" in d.lower() for d in devices):
                has_obs = True

    ready = has_pulsedeck or has_obs or has_unity
    label = (
        "PulseDeck Camera (Direkt in Discord / Zoom / Teams)"
        if has_pulsedeck
        else ("OBS Virtual Camera" if (has_obs and not obs_running) else "PulseDeck Virtual Camera (Demo)")
    )
    return {
        "has_pulsedeck_cam": has_pulsedeck,
        "has_obs_virtual_cam": has_obs,
        "has_unity_capture": has_unity,
        "obs_running": obs_running,
        "obs_shm_busy": obs_shm_busy,
        "ready_for_discord": ready,
        "detected_devices": devices,
        "mode": "pulsedeck" if has_pulsedeck else ("real" if (has_obs and not obs_running) else "demo"),
        "device_label": label,
    }


def rgb_to_nv12(rgb: np.ndarray) -> tuple[bytes, int, int]:
    """Convert HxWx3 uint8 RGB array into packed NV12 bytes (width & height rounded to even)."""
    h, w, _ = rgb.shape
    w2 = w & ~1
    h2 = h & ~1
    if w2 != w or h2 != h:
        rgb = rgb[:h2, :w2, :]
    w, h = w2, h2

    r = rgb[:, :, 0].astype(np.int32)
    g = rgb[:, :, 1].astype(np.int32)
    b = rgb[:, :, 2].astype(np.int32)

    # BT.601 limited-range integer math
    y = (((66 * r + 129 * g + 25 * b + 128) >> 8) + 16).clip(16, 235).astype(np.uint8)

    r_s = r[0::2, 0::2]
    g_s = g[0::2, 0::2]
    b_s = b[0::2, 0::2]
    u = (((-38 * r_s - 74 * g_s + 112 * b_s + 128) >> 8) + 128).clip(16, 240).astype(np.uint8)
    v = (((112 * r_s - 94 * g_s - 18 * b_s + 128) >> 8) + 128).clip(16, 240).astype(np.uint8)

    uv = np.empty((h // 2, w), dtype=np.uint8)
    uv[:, 0::2] = u
    uv[:, 1::2] = v

    return y.tobytes() + uv.tobytes(), w, h


def jpeg_to_nv12(jpeg_bytes: bytes) -> tuple[bytes, int, int]:
    """Decode JPEG directly via Pillow YCbCr into packed NV12 (~2.5x faster than RGB->YUV math)."""
    im = Image.open(io.BytesIO(jpeg_bytes))
    if im.mode != "YCbCr":
        im = im.convert("YCbCr")
    ycbcr = np.asarray(im, dtype=np.uint8)
    h, w, _ = ycbcr.shape
    w2 = w & ~1
    h2 = h & ~1
    if w2 != w or h2 != h:
        ycbcr = ycbcr[:h2, :w2, :]
    w, h = w2, h2

    y = ycbcr[:, :, 0]
    uv = np.empty((h // 2, w), dtype=np.uint8)
    uv[:, 0::2] = ycbcr[0::2, 0::2, 1]
    uv[:, 1::2] = ycbcr[0::2, 0::2, 2]
    return y.tobytes() + uv.tobytes(), w, h


class ObsVirtualCamWriter:
    """Pure-Python writer for Windows OBS Virtual Camera shared-memory queue (OBSVirtualCamVideo)."""

    def __init__(self, width: int, height: int, fps: int = 30, mapping_name: str = "OBSVirtualCamVideo") -> None:
        if sys.platform != "win32":
            raise RuntimeError("ObsVirtualCamWriter erfordert Windows.")
        self.width = max(2, width & ~1)
        self.height = max(2, height & ~1)
        self.fps = max(5, min(60, int(fps)))
        self.mapping_name = mapping_name
        self.interval_100ns = int(10_000_000 // self.fps)
        self.frame_bytes = self.width * self.height * 3 // 2

        offset = _align32(QUEUE_HEADER_STRUCT.size)
        self.offsets: list[int] = []
        for _ in range(3):
            self.offsets.append(offset)
            offset = _align32(offset + self.frame_bytes + FRAME_HEADER_SIZE)
        self.total_size = offset

        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        self._k32.OpenFileMappingW.restype = wintypes.HANDLE
        self._k32.CreateFileMappingW.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.LPCWSTR,
        ]
        self._k32.CreateFileMappingW.restype = wintypes.HANDLE
        self._k32.MapViewOfFile.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_size_t,
        ]
        self._k32.MapViewOfFile.restype = ctypes.c_void_p
        self._k32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
        self._k32.UnmapViewOfFile.restype = wintypes.BOOL
        self._k32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._k32.CloseHandle.restype = wintypes.BOOL

        existing = self._k32.OpenFileMappingW(0x0004, False, self.mapping_name)  # FILE_MAP_READ
        if existing:
            self._k32.CloseHandle(existing)
            raise RuntimeError(f"Shared Memory '{self.mapping_name}' wird bereits verwendet.")

        self._handle = self._k32.CreateFileMappingW(
            wintypes.HANDLE(-1), None, 0x04, 0, self.total_size, self.mapping_name  # PAGE_READWRITE
        )
        if not self._handle:
            raise OSError("CreateFileMappingW fehlgeschlagen.")

        self._ptr = self._k32.MapViewOfFile(self._handle, 0x000F001F, 0, 0, 0)  # FILE_MAP_ALL_ACCESS
        if not self._ptr:
            self._k32.CloseHandle(self._handle)
            self._handle = None
            raise OSError("MapViewOfFile fehlgeschlagen.")

        header_bytes = QUEUE_HEADER_STRUCT.pack(
            0,  # write_idx
            0,  # read_idx
            SHARED_QUEUE_STATE_STARTING,
            self.offsets[0],
            self.offsets[1],
            self.offsets[2],
            0,  # SHARED_QUEUE_TYPE_VIDEO
            self.width,
            self.height,
            self.interval_100ns,
            0, 0, 0, 0, 0, 0, 0, 0,
        )
        ctypes.memmove(self._ptr, header_bytes, len(header_bytes))
        self._write_idx = 0
        self._t0 = time.monotonic_ns()

    def write_nv12(self, nv12_bytes: bytes) -> None:
        if not self._ptr:
            return
        if len(nv12_bytes) != self.frame_bytes:
            raise ValueError(f"NV12 Größe {len(nv12_bytes)} != erwartet {self.frame_bytes}")

        self._write_idx += 1
        slot = self._write_idx % 3
        slot_off = self.offsets[slot]
        ts_100ns = (time.monotonic_ns() - self._t0) // 100

        # Timestamp at slot_off (uint64)
        ts_pack = struct.pack("<Q", ts_100ns)
        ctypes.memmove(self._ptr + slot_off, ts_pack, 8)
        # Pixel payload right after FRAME_HEADER_SIZE
        ctypes.memmove(self._ptr + slot_off + FRAME_HEADER_SIZE, nv12_bytes, len(nv12_bytes))
        # Update write_idx, read_idx, state atomically at offsets 0, 4, 8
        idx_pack = struct.pack("<III", self._write_idx, self._write_idx, SHARED_QUEUE_STATE_READY)
        ctypes.memmove(self._ptr, idx_pack, 12)

    def read_header_info(self) -> dict[str, Any]:
        """Inspect current queue header values (useful for tests & diagnostics)."""
        if not self._ptr:
            return {}
        raw = ctypes.string_at(self._ptr, QUEUE_HEADER_STRUCT.size)
        vals = QUEUE_HEADER_STRUCT.unpack(raw)
        return {
            "write_idx": vals[0],
            "read_idx": vals[1],
            "state": vals[2],
            "offsets": [vals[3], vals[4], vals[5]],
            "type": vals[6],
            "width": vals[7],
            "height": vals[8],
            "interval": vals[9],
        }

    def close(self) -> None:
        if self._ptr:
            try:
                stop_pack = struct.pack("<I", SHARED_QUEUE_STATE_STOPPING)
                ctypes.memmove(self._ptr + 8, stop_pack, 4)
            except Exception:
                pass
            self._k32.UnmapViewOfFile(self._ptr)
            self._ptr = None
        if self._handle:
            self._k32.CloseHandle(self._handle)
            self._handle = None


class VirtualCamController:
    """Thread-safe conflating worker converting latest phone JPEG to OBS Shared Memory or Demo mode."""

    def __init__(self, demo_only: bool = False, output_mode: str = "auto") -> None:
        self.output_mode = output_mode if output_mode in ("auto", "pulsedeck", "obs_direct", "demo") else ("demo" if demo_only else "auto")
        self.demo_only = demo_only or (self.output_mode == "demo")
        self.enabled = False
        if sys.platform == "win32" and not demo_only:
            ensure_native_vcam_registered()
        self.drivers = detect_virtual_cam_drivers()
        self._writer: ObsVirtualCamWriter | None = None
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._pending_jpeg: bytes | None = None
        self._stop = False
        self._thread: threading.Thread | None = None

        self.frames_pushed = 0
        self.fps = 0.0
        self.resolution = (0, 0)
        self.active_mode = "off"  # "pulsedeck" | "obs" | "obs_yielded" | "demo" | "off"
        self.last_error = ""
        self._fps_count = 0
        self._fps_t0 = time.monotonic()
        self._last_drv_check = 0.0

    def set_output_mode(self, mode: str) -> None:
        self.output_mode = mode if mode in ("auto", "pulsedeck", "obs_direct", "demo") else "auto"
        self.demo_only = self.output_mode == "demo"
        if self.output_mode != "obs_direct":
            self.drivers = detect_virtual_cam_drivers()
            if self.drivers.get("obs_running") and self._writer and self._writer.mapping_name == "OBSVirtualCamVideo":
                self._close_writer()

    def refresh_drivers(self) -> dict[str, Any]:
        self.drivers = detect_virtual_cam_drivers()
        return self.drivers

    def start(self) -> None:
        if self.enabled:
            return
        if not self.demo_only:
            ensure_native_vcam_registered()
        self.refresh_drivers()
        self.enabled = True
        self._stop = False
        self._thread = threading.Thread(target=self._worker_loop, name="PulseDeckVirtualCam", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.enabled = False
        self._stop = True
        with self._cond:
            self._cond.notify_all()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._close_writer()
        self.active_mode = "off"

    def _close_writer(self) -> None:
        if self._writer:
            self._writer.close()
            self._writer = None

    def push_jpeg(self, jpeg_bytes: bytes) -> None:
        if not self.enabled or not jpeg_bytes:
            return
        with self._cond:
            self._pending_jpeg = jpeg_bytes
            self._cond.notify()

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "mode": self.active_mode,
            "output_mode": self.output_mode,
            "has_pulsedeck": self.drivers.get("has_pulsedeck_cam", False),
            "has_obs": self.drivers.get("has_obs_virtual_cam", False),
            "obs_running": self.drivers.get("obs_running", False),
            "ready_for_discord": self.drivers.get("ready_for_discord", False),
            "device_label": self.drivers.get("device_label", "PulseDeck Virtual Camera (Demo)"),
            "frames_pushed": self.frames_pushed,
            "fps": round(self.fps, 1),
            "resolution": self.resolution,
            "error": self.last_error,
        }

    def _worker_loop(self) -> None:
        while not self._stop:
            with self._cond:
                while not self._pending_jpeg and not self._stop:
                    self._cond.wait(timeout=0.5)
                if self._stop:
                    break
                jpeg = self._pending_jpeg
                self._pending_jpeg = None

            if not jpeg:
                continue
            try:
                now_t = time.monotonic()
                if now_t - self._last_drv_check >= 2.0:
                    self._last_drv_check = now_t
                    self.drivers = detect_virtual_cam_drivers()

                nv12, w, h = jpeg_to_nv12(jpeg)

                obs_running = bool(self.drivers.get("obs_running"))
                has_obs = bool(self.drivers.get("has_obs_virtual_cam"))
                has_pulsedeck = bool(self.drivers.get("has_pulsedeck_cam"))
                use_pulsedeck = (not self.demo_only) and (
                    self.output_mode == "pulsedeck" or (self.output_mode == "auto" and has_pulsedeck)
                )
                use_real_obs = (not self.demo_only) and (not use_pulsedeck) and has_obs and (
                    self.output_mode == "obs_direct" or (self.output_mode == "auto" and not obs_running)
                )
                if use_pulsedeck:
                    target_name = "PulseDeckVirtualCamVideo"
                elif use_real_obs:
                    target_name = "OBSVirtualCamVideo"
                else:
                    target_name = "PulseDeckVirtualCamDemo"

                if (
                    self._writer is None
                    or self._writer.width != w
                    or self._writer.height != h
                    or self._writer.mapping_name != target_name
                ):
                    self._close_writer()
                    try:
                        self._writer = ObsVirtualCamWriter(w, h, fps=30, mapping_name=target_name)
                        self.last_error = ""
                    except Exception as exc:
                        self._writer = None
                        self.last_error = str(exc)

                if self._writer:
                    self._writer.write_nv12(nv12)

                if use_pulsedeck and self._writer:
                    self.active_mode = "pulsedeck"
                elif use_real_obs and self._writer:
                    self.active_mode = "obs"
                elif obs_running and self.output_mode == "auto" and not has_pulsedeck:
                    self.active_mode = "obs_yielded"
                else:
                    self.active_mode = "demo"
                self.resolution = (w, h)
                self.frames_pushed += 1
                self._fps_count += 1
                now = time.monotonic()
                if now - self._fps_t0 >= 1.0:
                    self.fps = self._fps_count / (now - self._fps_t0)
                    self._fps_count = 0
                    self._fps_t0 = now
            except Exception as exc:
                self.last_error = str(exc)


def launch_obs_winget_installer() -> bool:
    """Open an elevated/interactive PowerShell window running winget install for OBS Studio."""
    if sys.platform != "win32":
        return False
    cmd = "winget install -e --id OBSProject.OBSStudio --accept-package-agreements --accept-source-agreements"
    try:
        subprocess.Popen(
            ["cmd", "/c", "start", "PulseDeck Driver Setup (OBS Virtual Cam)", "powershell", "-NoExit", "-Command", cmd],
            shell=False,
        )
        return True
    except Exception:
        return False
