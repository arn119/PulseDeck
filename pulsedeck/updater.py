"""GitHub Release Auto-Updater (mandatory PC + Android update checks) & clean Windows Uninstaller."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Callable

APP_VERSION = "2.0.0"
DEFAULT_GITHUB_REPO = "pulsedeck/PulseDeck"


def parse_semver(version_str: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(version_str or ""))]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    if not latest:
        return False
    return parse_semver(latest) > parse_semver(current)


def check_github_release(repo: str = DEFAULT_GITHUB_REPO, current_version: str = APP_VERSION) -> dict[str, Any]:
    """Query GitHub Releases API for the latest version and Setup/APK download URLs."""
    clean_repo = (repo or "").strip().strip("/")
    if clean_repo.startswith("https://github.com/"):
        clean_repo = clean_repo[len("https://github.com/"):].strip("/")
    if "/" not in clean_repo:
        return {"ok": False, "update_available": False, "current_version": current_version, "error": "Kein gültiges GitHub Repo (owner/repo)."}

    url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"PulseDeck/{current_version}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "update_available": False, "current_version": current_version, "error": str(exc)}

    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    latest_clean = tag.lstrip("vV").strip()
    setup_url = ""
    apk_url = ""
    for asset in data.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        aname = str(asset.get("name") or "").lower()
        dl = str(asset.get("browser_download_url") or "")
        if aname.endswith(".exe") and ("setup" in aname or "installer" in aname or "pulsedeck" in aname):
            setup_url = dl
        elif aname.endswith(".apk"):
            apk_url = dl

    newer = is_newer_version(latest_clean, current_version)
    return {
        "ok": True,
        "update_available": newer,
        "mandatory": newer,
        "current_version": current_version,
        "latest_version": latest_clean or tag,
        "tag_name": tag,
        "setup_url": setup_url,
        "apk_url": apk_url,
        "html_url": str(data.get("html_url") or f"https://github.com/{clean_repo}/releases"),
        "notes": str(data.get("body") or "")[:1200],
    }


def download_and_launch_installer(
    setup_url: str,
    progress_cb: Callable[[int], None] | None = None,
) -> Path:
    """Download PulseDeck-Setup.exe to %TEMP% and launch it for seamless upgrade."""
    if not setup_url.startswith(("https://", "http://")):
        raise ValueError("Ungültige Download-URL")
    dest = Path(tempfile.gettempdir()) / "PulseDeck-Setup-Update.exe"
    req = urllib.request.Request(setup_url, headers={"User-Agent": f"PulseDeck/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with dest.open("wb") as fh:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if progress_cb and total > 0:
                    progress_cb(min(100, int(done * 100 / total)))
    if progress_cb:
        progress_cb(100)
    subprocess.Popen([str(dest)], cwd=str(dest.parent), shell=False)
    return dest


def run_pulse_uninstaller() -> dict[str, Any]:
    """Run Inno Setup unins000.exe if installed, or cleanly unregister PulseDeck Camera & local artifacts."""
    if sys.platform != "win32":
        return {"ok": False, "error": "Nur Windows"}

    import shutil
    import winreg

    from pulsedeck.config import DATA_ROOT, PROJECT_ROOT
    from pulsedeck.virtual_cam import CLSID_PULSEDECK_CAM, CLSID_VIDEO_INPUT_CAT

    # 1. Check Inno Setup native uninstaller next to installed app folder, LocalAppData, or Registry
    cands: list[Path] = [
        PROJECT_ROOT / "unins000.exe",
        PROJECT_ROOT.parent / "unins000.exe",
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        / "Programs"
        / "PulseDeck"
        / "unins000.exe",
    ]
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(
                root,
                r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{9B7C4E12-4F5A-4D3E-8E21-9C0A12345678}_is1",
            ) as k:
                raw_uninst = str(winreg.QueryValueEx(k, "UninstallString")[0]).strip().strip('"')
                if raw_uninst:
                    cands.append(Path(raw_uninst))
        except OSError:
            pass

    for cand in cands:
        if cand.is_file():
            subprocess.Popen([str(cand)], cwd=str(cand.parent), shell=False)
            return {"ok": True, "mode": "inno_uninstaller", "path": str(cand)}

    # 2. Close companion Webcam process & clean DirectShow camera registration + AppData driver cache
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "PulseDeckWebcam.exe"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        pass

    for root, prefix in (
        (winreg.HKEY_CURRENT_USER, r"Software\Classes"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Classes"),
    ):
        for sub in (
            rf"{prefix}\CLSID\{CLSID_VIDEO_INPUT_CAT}\Instance\{CLSID_PULSEDECK_CAM}",
            rf"{prefix}\CLSID\{CLSID_PULSEDECK_CAM}\InprocServer32",
            rf"{prefix}\CLSID\{CLSID_PULSEDECK_CAM}",
        ):
            try:
                winreg.DeleteKey(root, sub)
            except OSError:
                pass

    driver_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "PulseDeck"
    shutil.rmtree(driver_dir, ignore_errors=True)
    if DATA_ROOT.name == ".pulsedeck":
        shutil.rmtree(DATA_ROOT, ignore_errors=True)
    return {"ok": True, "mode": "manual_cleanup", "message": "PulseDeck Virtual Camera, Config & Treiber-Cache sauber entfernt."}
