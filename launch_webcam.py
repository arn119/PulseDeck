"""Entry point for the standalone PulseDeck PC Webcam Receiver Application."""

from __future__ import annotations

import argparse
import os
import sys

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from pulsedeck.ui_webcam import run_webcam_app


def main() -> int:
    parser = argparse.ArgumentParser(description="PulseDeck PC Webcam Receiver")
    parser.add_argument("--http-port", type=int, default=8444)
    parser.add_argument("--ipc-port", type=int, default=8445)
    args = parser.parse_args()
    return run_webcam_app(http_port=args.http_port, ipc_port=args.ipc_port)


if __name__ == "__main__":
    sys.exit(main())
