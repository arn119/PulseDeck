"""Spotify live track/ad/timeline detector (WinRT SMTC + window filter), per-app audio control, and instant Auto-Mute."""

from __future__ import annotations

import atexit
import ctypes
import ctypes.wintypes as wintypes
import json
import subprocess
import sys
import threading
import time
from typing import Any

import psutil

IDLE_TITLES = {"spotify", "spotify free", "spotify premium", "spotify app"}
AD_KEYWORDS = (
    "advertisement",
    "werbung",
    "audio-werbung",
    "audio-anzeige",
    "werbeanzeige",
    "audio advertisement",
    "sponsored session",
    "gesponserte session",
    "spotify advertisement",
    "spotify werbung",
    "spotify - advertisement",
    "spotify – advertisement",
    "spotify - werbung",
    "spotify – werbung",
    "spotify free -",
    "spotify free –",
)

_SMTC_PS_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function AwaitOp($op, $type) {
  $m = $asTaskGeneric.MakeGenericMethod($type)
  return $m.Invoke($null, @($op)).GetAwaiter().GetResult()
}
$mgr = AwaitOp ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
while ($true) {
  $line = [Console]::In.ReadLine()
  if ($null -eq $line -or $line -eq 'QUIT') { break }
  $out = @{ found = $false }
  try {
    if ($mgr) {
      $sessions = $mgr.GetSessions()
      foreach ($s in $sessions) {
        $app = [string]$s.SourceAppUserModelId
        if ($app -match 'spotify') {
          $pb = $s.GetPlaybackInfo()
          $tl = $s.GetTimelineProperties()
          $mp = AwaitOp ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
          $st = [string]$pb.PlaybackStatus
          $pos = 0.0
          $dur = 0.0
          if ($tl) {
            $pos = [double]$tl.Position.TotalSeconds
            $dur = [double]$tl.EndTime.TotalSeconds
            if ($st -eq 'Playing' -and $tl.LastUpdatedTime.Year -gt 2000) {
              $delta = ([DateTimeOffset]::UtcNow - $tl.LastUpdatedTime).TotalSeconds
              if ($delta -gt 0 -and $delta -lt 300) { $pos += $delta }
            }
            if ($dur -gt 0 -and $pos -gt $dur) { $pos = $dur }
            if ($pos -lt 0) { $pos = 0.0 }
          }
          $out = @{
            found = $true
            status = $st
            title = [string]$mp.Title
            artist = [string]$mp.Artist
            album = [string]$mp.AlbumTitle
            pos = [Math]::Round($pos, 3)
            duration = [Math]::Round($dur, 3)
          }
          break
        }
      }
    }
  } catch {}
  Write-Output ($out | ConvertTo-Json -Compress)
}
"""


class _SmtcReader:
    """Persistent hidden PowerShell WinRT bridge reading exact Spotify SMTC status & timeline position in ~10ms."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._disabled = sys.platform != "win32"
        atexit.register(self.stop)

    def _ensure_proc(self) -> subprocess.Popen[str] | None:
        if self._disabled:
            return None
        if self._proc and self._proc.poll() is None:
            return self._proc
        try:
            self._proc = subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    _SMTC_PS_SCRIPT,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return self._proc
        except Exception:
            self._disabled = True
            return None

    def query(self) -> dict[str, Any]:
        if self._disabled:
            return {"found": False}
        with self._lock:
            proc = self._ensure_proc()
            if not proc or not proc.stdin or not proc.stdout:
                return {"found": False}
            try:
                proc.stdin.write("READ\n")
                proc.stdin.flush()
                raw = proc.stdout.readline().strip()
                if not raw:
                    return {"found": False}
                data = json.loads(raw)
                return data if isinstance(data, dict) else {"found": False}
            except Exception:
                self.stop()
                return {"found": False}

    def stop(self) -> None:
        proc = self._proc
        self._proc = None
        if proc and proc.poll() is None:
            try:
                if proc.stdin:
                    proc.stdin.write("QUIT\n")
                    proc.stdin.flush()
                proc.terminate()
            except Exception:
                pass


def _spotify_pids() -> set[int]:
    pids: set[int] = set()
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if str(p.info.get("name") or "").lower() == "spotify.exe":
                pids.add(int(p.info["pid"]))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def _spotify_window_titles(pids: set[int]) -> list[str]:
    """Collect Spotify's main Electron/CEF window titles cleanly without hidden helper pollution."""
    if sys.platform != "win32" or not pids:
        return []
    visible: list[str] = []
    hidden_chrome: list[str] = []
    ignore = {"", "default ime", "msctfime ui", "anglehiddenwindow", "chromium", "chrome legacy window"}
    try:
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u32.IsWindowVisible.argtypes = [wintypes.HWND]
        u32.IsWindowVisible.restype = wintypes.BOOL
        u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u32.GetWindowTextLengthW.restype = ctypes.c_int
        u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u32.GetWindowTextW.restype = ctypes.c_int
        u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u32.GetClassNameW.restype = ctypes.c_int
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u32.GetWindowThreadProcessId.restype = wintypes.DWORD
        u32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
        u32.EnumWindows.restype = wintypes.BOOL

        def cb(hwnd: int, _lp: int) -> bool:
            pid_dw = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_dw))
            if int(pid_dw.value) not in pids:
                return True
            n = u32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            t = buf.value.strip()
            tl = t.lower()
            if tl in ignore or tl.startswith(("gdi+ window", "olechannelwnd", "tooltip")):
                return True
            cls_buf = ctypes.create_unicode_buffer(64)
            u32.GetClassNameW(hwnd, cls_buf, 64)
            cls_name = cls_buf.value.strip()
            if u32.IsWindowVisible(hwnd):
                if cls_name.startswith("Chrome_WidgetWin"):
                    visible.insert(0, t)
                else:
                    visible.append(t)
            elif cls_name.startswith("Chrome_WidgetWin"):
                hidden_chrome.append(t)
            return True

        u32.EnumWindows(WNDENUMPROC(cb), 0)
    except Exception:
        pass
    return visible if visible else hidden_chrome


def classify_spotify_titles(titles: list[str]) -> dict[str, Any]:
    """Classify window titles into music playback vs pause vs Spotify Advertisement."""
    if not titles:
        return {"is_playing": False, "is_ad": False, "track": "", "artist": "", "title": ""}

    for t in titles:
        tl = t.lower()
        if any(kw in tl for kw in AD_KEYWORDS) or tl.startswith(("spotify - ", "spotify – ")):
            return {
                "is_playing": False,
                "is_ad": True,
                "track": t,
                "artist": "Spotify Werbung",
                "title": "Werbung (Auto-Mute)",
            }

    for t in titles:
        tl = t.lower()
        if tl in IDLE_TITLES:
            continue
        sep = " - " if " - " in t else (" – " if " – " in t else "")
        if sep:
            artist, title = [p.strip() for p in t.split(sep, 1)]
            if artist.lower() in ("spotify", "advertisement", "werbung") or title.lower() in ("advertisement", "werbung"):
                return {
                    "is_playing": False,
                    "is_ad": True,
                    "track": t,
                    "artist": "Spotify Werbung",
                    "title": "Werbung (Auto-Mute)",
                }
            return {
                "is_playing": True,
                "is_ad": False,
                "track": t,
                "artist": artist,
                "title": title,
            }

    for t in titles:
        if t.lower() in IDLE_TITLES:
            return {"is_playing": False, "is_ad": False, "track": "", "artist": "", "title": "Pausiert"}

    first = titles[0]
    return {
        "is_playing": False,
        "is_ad": True,
        "track": first,
        "artist": "Spotify Werbung",
        "title": f"{first} (Werbung/Pause)",
    }


def _get_spotify_sessions() -> list[Any]:
    if sys.platform != "win32":
        return []
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities

        try:
            comtypes.CoInitialize()
        except Exception:
            pass
        out = []
        for s in AudioUtilities.GetAllSessions():
            if s.Process and s.Process.name().lower() == "spotify.exe":
                out.append(s)
        return out
    except Exception:
        return []


def set_spotify_volume(percent: int) -> bool:
    """Set only Spotify.exe audio session volume (0-100) without changing master Windows volume."""
    scalar = max(0.0, min(1.0, int(percent) / 100.0))
    sessions = _get_spotify_sessions()
    if not sessions:
        return False
    ok = False
    for s in sessions:
        try:
            s.SimpleAudioVolume.SetMasterVolume(scalar, None)
            ok = True
        except Exception:
            continue
    return ok


def set_spotify_mute(muted: bool) -> bool:
    """Mute or unmute all Spotify.exe audio sessions cleanly."""
    sessions = _get_spotify_sessions()
    if not sessions:
        return False
    val = 1 if muted else 0
    ok = False
    for s in sessions:
        try:
            s.SimpleAudioVolume.SetMute(val, None)
            ok = True
        except Exception:
            continue
    return ok


def toggle_spotify_mute() -> bool | None:
    """Toggle mute on Spotify.exe session and return new mute state."""
    sessions = _get_spotify_sessions()
    if not sessions:
        return None
    try:
        cur = bool(sessions[0].SimpleAudioVolume.GetMute())
    except Exception:
        cur = False
    target = not cur
    set_spotify_mute(target)
    return target


class SpotifyController:
    """Tracks Spotify playback, SMTC timeline (for live synced lyrics), Pause/Ad state, and instant Auto-Mute."""

    def __init__(self) -> None:
        self._last_track = ""
        self._last_artist = ""
        self._last_title = ""
        self._last_pos_sec = 0.0
        self._last_dur_sec = 0.0
        self._was_playing: bool | None = None
        self._auto_muted_by_us = False
        self._mute_reason = ""
        self._simulated_titles: list[str] | None = None
        self._simulated_pos: float = 0.0
        self._simulated_dur: float = 180.0
        self._smtc = _SmtcReader()

    def stop(self) -> None:
        self._smtc.stop()

    def set_simulated_titles(
        self, titles: list[str] | None, position_sec: float = 12.0, duration_sec: float = 180.0
    ) -> None:
        """Simulate Spotify state (e.g. ['Advertisement'] or ['Artist - Song']) for tests/UI."""
        self._simulated_titles = list(titles) if titles is not None else None
        self._simulated_pos = float(position_sec)
        self._simulated_dur = float(duration_sec)

    def snapshot(self, auto_mute_on_pause: bool = True) -> dict[str, Any]:
        """Collect Spotify SMTC + window state, timeline for live lyrics, and instant Ad/Pause mute."""
        now_ms = int(time.time() * 1000)

        if self._simulated_titles is not None:
            titles = list(self._simulated_titles)
            smtc: dict[str, Any] = {"found": False}
            running = True
            pos_sec = self._simulated_pos
            dur_sec = self._simulated_dur
        else:
            pids = _spotify_pids()
            running = len(pids) > 0
            if not running:
                self._was_playing = None
                self._auto_muted_by_us = False
                self._mute_reason = ""
                return {
                    "running": False,
                    "is_playing": False,
                    "is_ad": False,
                    "mute_reason": "",
                    "track": "",
                    "artist": "",
                    "title": "",
                    "position_sec": 0.0,
                    "duration_sec": 0.0,
                    "updated_at_ms": now_ms,
                    "lyrics_key": "",
                    "volume_percent": None,
                    "muted": False,
                    "auto_muted": False,
                }
            titles = _spotify_window_titles(pids)
            smtc = self._smtc.query()
            pos_sec = float(smtc.get("pos") or 0.0) if smtc.get("found") else self._last_pos_sec
            dur_sec = float(smtc.get("duration") or 0.0) if smtc.get("found") else self._last_dur_sec

        parsed = classify_spotify_titles(titles)
        is_playing = bool(parsed["is_playing"])
        is_ad = bool(parsed["is_ad"])

        # Fuse SMTC session metadata (crucial when Spotify is minimized to tray and window title is empty!)
        if smtc.get("found"):
            sm_status = str(smtc.get("status") or "").lower()
            sm_title = str(smtc.get("title") or "").strip()
            sm_artist = str(smtc.get("artist") or "").strip()
            sm_dur = float(smtc.get("duration") or 0.0)

            sm_title_low = sm_title.lower()
            sm_artist_low = sm_artist.lower()
            sm_ad_by_meta = (
                any(kw in sm_title_low for kw in AD_KEYWORDS)
                or sm_artist_low in ("spotify", "advertisement", "werbung")
                or (sm_status == "playing" and not sm_artist and sm_title and (sm_dur <= 45.0 or sm_title_low in IDLE_TITLES))
            )

            if is_ad or sm_ad_by_meta:
                is_ad = True
                is_playing = False
                parsed["track"] = parsed["track"] or sm_title or "Advertisement"
                parsed["artist"] = "Spotify Werbung"
                parsed["title"] = "Werbung (Auto-Mute)"
            elif sm_status == "playing" and sm_title:
                is_playing = True
                is_ad = False
                parsed["artist"] = sm_artist or parsed["artist"] or "Spotify"
                parsed["title"] = sm_title
                parsed["track"] = f"{parsed['artist']} - {sm_title}" if sm_artist else sm_title
            elif sm_status in ("paused", "stopped", "closed"):
                is_playing = False
                if sm_title:
                    self._last_artist = sm_artist or self._last_artist
                    self._last_title = sm_title
                    self._last_track = f"{sm_artist} - {sm_title}" if sm_artist else sm_title

        if is_playing and parsed.get("track"):
            self._last_track = parsed["track"]
            self._last_artist = parsed["artist"]
            self._last_title = parsed["title"]
        elif is_ad:
            self._last_track = parsed.get("track") or "Advertisement"

        self._last_pos_sec = pos_sec
        self._last_dur_sec = dur_sec

        # Read audio session volume & mute across all Spotify WASAPI sessions
        vol_pct: int | None = None
        all_muted = False
        any_unmuted = False
        sessions = _get_spotify_sessions()
        if sessions:
            mutes: list[bool] = []
            for s in sessions:
                try:
                    if vol_pct is None:
                        vol_pct = int(round(s.SimpleAudioVolume.GetMasterVolume() * 100))
                    mutes.append(bool(s.SimpleAudioVolume.GetMute()))
                except Exception:
                    continue
            if mutes:
                all_muted = all(mutes)
                any_unmuted = any(not m for m in mutes)

        muted = all_muted if sessions else self._auto_muted_by_us

        has_signal = bool(titles) or bool(smtc.get("found"))
        should_mute = bool(auto_mute_on_pause and has_signal and (is_ad or not is_playing))
        if should_mute:
            if any_unmuted or not sessions:
                if set_spotify_mute(True) or self._simulated_titles is not None:
                    muted = True
                    self._auto_muted_by_us = True
            else:
                self._auto_muted_by_us = True
            self._mute_reason = "ad" if is_ad else "pause"
        elif is_playing and not is_ad:
            if self._auto_muted_by_us or (auto_mute_on_pause and self._was_playing is False and muted):
                if set_spotify_mute(False) or self._simulated_titles is not None:
                    muted = False
            self._auto_muted_by_us = False
            self._mute_reason = ""
        elif not auto_mute_on_pause and self._auto_muted_by_us:
            set_spotify_mute(False)
            muted = False
            self._auto_muted_by_us = False
            self._mute_reason = ""

        self._was_playing = is_playing
        artist_out = parsed["artist"] if is_ad else (parsed["artist"] or self._last_artist)
        title_out = parsed["title"] if is_ad else (parsed["title"] or self._last_title or ("Pausiert" if not is_playing else ""))
        display_track = (
            parsed["track"]
            if is_ad
            else (parsed["track"] or self._last_track or "Pausiert")
        )
        lyrics_key = "" if is_ad else (f"{artist_out.strip()}::{title_out.strip()}".lower() if title_out else "")

        return {
            "running": True,
            "is_playing": is_playing,
            "is_ad": is_ad,
            "mute_reason": self._mute_reason,
            "track": display_track,
            "artist": artist_out,
            "title": title_out,
            "position_sec": round(pos_sec, 3),
            "duration_sec": round(dur_sec, 3),
            "updated_at_ms": now_ms,
            "lyrics_key": lyrics_key,
            "volume_percent": vol_pct,
            "muted": muted,
            "auto_muted": self._auto_muted_by_us,
        }
