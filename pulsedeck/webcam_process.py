"""Process and IPC manager for launching/focusing the separate PulseDeck Webcam PC App."""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

from pulsedeck.config import PROJECT_ROOT


def ping_webcam_app(ipc_port: int = 8445, command: str = "SHOW") -> bool:
    """Ping an already-running PulseDeck Webcam App to bring it to front."""
    try:
        with socket.create_connection(("127.0.0.1", ipc_port), timeout=0.35) as sock:
            sock.sendall(command.encode("utf-8"))
        return True
    except OSError:
        return False


def launch_or_focus_webcam_app(http_port: int = 8444, ipc_port: int = 8445) -> bool:
    """Focus the running PC Webcam App or launch a new instance."""
    if ping_webcam_app(ipc_port=ipc_port, command="SHOW"):
        return True

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    exe_candidates = [
        PROJECT_ROOT / "PulseDeckWebcam.exe",
        PROJECT_ROOT.parent / "PulseDeckWebcam" / "PulseDeckWebcam.exe",
        PROJECT_ROOT / "dist" / "PulseDeckWebcam" / "PulseDeckWebcam.exe",
    ]
    for exe_path in exe_candidates:
        if exe_path.exists():
            subprocess.Popen(
                [str(exe_path), "--http-port", str(http_port), "--ipc-port", str(ipc_port)],
                cwd=str(exe_path.parent),
                creationflags=creation_flags,
            )
            return True

    launcher = PROJECT_ROOT / "launch_webcam.py"
    if not launcher.exists():
        return False

    subprocess.Popen(
        [sys.executable, str(launcher), "--http-port", str(http_port), "--ipc-port", str(ipc_port)],
        cwd=str(PROJECT_ROOT),
        creationflags=creation_flags,
    )
    return True
