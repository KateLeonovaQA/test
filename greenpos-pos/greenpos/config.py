"""Paths and application constants."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "GREENPOS"
APP_VERSION = "1.0.0"
APP_TAGLINE = "POINT OF SALE SYSTEM"

MIN_COLS = 80
MIN_ROWS = 25


def data_dir() -> Path:
    """Where GREENPOS keeps its database, receipts and exports.

    * Windows: %LOCALAPPDATA%\\GreenPOS
    * Anywhere else: $GREENPOS_HOME or ~/.greenpos
    """
    override = os.environ.get("GREENPOS_HOME")
    if override:
        return Path(override).expanduser()
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return Path(base) / APP_NAME
    return Path.home() / ".greenpos"


def db_path() -> Path:
    return data_dir() / "greenpos.db"


def receipts_dir() -> Path:
    return data_dir() / "receipts"


def exports_dir() -> Path:
    return data_dir() / "exports"


def ensure_dirs() -> None:
    for p in (data_dir(), receipts_dir(), exports_dir()):
        p.mkdir(parents=True, exist_ok=True)
