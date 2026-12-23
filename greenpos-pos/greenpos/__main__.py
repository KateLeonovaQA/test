"""GREENPOS - a DOS-style green screen point of sale for Windows 11.

Run with:  python -m greenpos
"""

from __future__ import annotations

import argparse
import os
import sys

from .config import APP_NAME, APP_VERSION, db_path, ensure_dirs
from .db import Store


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="greenpos",
        description=f"{APP_NAME} {APP_VERSION} - DOS-style green screen point of sale",
    )
    parser.add_argument("--db", default=None, help="path to the SQLite database file")
    parser.add_argument("--seed", action="store_true", help="load the demo product file if empty")
    parser.add_argument("--ascii", action="store_true", help="use ASCII box characters (+-|)")
    parser.add_argument("--no-boot", action="store_true", help="skip the BIOS boot splash")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {APP_VERSION}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if sys.platform.startswith("win"):
        try:
            os.system("")  # turn on VT processing in older consoles
        except Exception:
            pass

    ensure_dirs()
    store = Store(args.db or db_path(), seed=args.seed)

    ascii_mode = args.ascii or store.get_setting("ascii_mode") == "1"
    show_boot = (not args.no_boot) and store.get_setting("show_boot", "1") == "1"

    from .ui.app import App
    from .ui.screens.login import LoginScreen
    from .ui.screens.splash import BootScreen

    app = App(store, ascii_mode=ascii_mode, show_boot=show_boot)
    app.push(BootScreen(app) if show_boot else LoginScreen(app))
    try:
        return app.run()
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
