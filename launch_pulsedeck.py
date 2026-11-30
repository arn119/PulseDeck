"""Entry point for PulseDeck Studio (PC Configurator + WLAN Host Server)."""

from __future__ import annotations

import os
import sys

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from pulsedeck.ui_configurator import run_configurator

if __name__ == "__main__":
    sys.exit(run_configurator())
