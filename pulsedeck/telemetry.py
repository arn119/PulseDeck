"""Live PC system telemetry and audio status for PulseDeck."""

from __future__ import annotations

import platform
import time
from typing import Any

import psutil


class TelemetryCollector:
    """Collects CPU, RAM, Disk, Network throughput, Battery, and Windows Volume."""

    def __init__(self) -> None:
        self._last_net = psutil.net_io_counters()
        self._last_time = time.monotonic()
        # Prime psutil cpu_percent so first reading is meaningful
        psutil.cpu_percent(interval=None)

    def _get_audio_status(self) -> tuple[int | None, bool | None]:
        """Read Windows master volume percentage and mute state via pycaw."""
        try:
            from pycaw.pycaw import AudioUtilities

            device = AudioUtilities.GetSpeakers()
            volume = device.EndpointVolume
            level = round(float(volume.GetMasterVolumeLevelScalar()) * 100)
            muted = bool(volume.GetMute())
            return level, muted
        except Exception:
            return None, None

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable telemetry snapshot."""
        now = time.monotonic()
        dt = max(now - self._last_time, 0.1)
        net = psutil.net_io_counters()
        up_kbps = round(((net.bytes_sent - self._last_net.bytes_sent) * 8 / 1000.0) / dt, 1)
        down_kbps = round(((net.bytes_recv - self._last_net.bytes_recv) * 8 / 1000.0) / dt, 1)
        self._last_net = net
        self._last_time = now

        mem = psutil.virtual_memory()
        disk = psutil.disk_usage("C:\\")
        cpu_freq = psutil.cpu_freq()
        battery = psutil.sensors_battery()
        vol_pct, vol_muted = self._get_audio_status()

        uptime_sec = max(0, int(time.time() - psutil.boot_time()))
        hours, rem = divmod(uptime_sec, 3600)
        mins, _ = divmod(rem, 60)

        return {
            "hostname": platform.node(),
            "cpu_percent": round(psutil.cpu_percent(interval=None), 1),
            "cpu_freq_ghz": round((cpu_freq.current / 1000.0), 2) if cpu_freq else None,
            "ram_percent": round(mem.percent, 1),
            "ram_used_gb": round(mem.used / (1024**3), 1),
            "ram_total_gb": round(mem.total / (1024**3), 1),
            "disk_percent": round(disk.percent, 1),
            "disk_free_gb": round(disk.free / (1024**3), 1),
            "net_up_kbps": max(0.0, up_kbps),
            "net_down_kbps": max(0.0, down_kbps),
            "volume_percent": vol_pct,
            "volume_muted": vol_muted,
            "battery_percent": round(battery.percent) if battery else None,
            "battery_plugged": bool(battery.power_plugged) if battery else None,
            "uptime": f"{hours}h {mins:02d}m",
        }
