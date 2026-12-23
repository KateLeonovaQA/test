"""Boot splash: a fake BIOS POST, then the GREENPOS logo."""

from __future__ import annotations

import time

import curses

from .. import logo, widgets
from ..app import Screen
from ..theme import T

BOOT_LINES = [
    "GREENPOS BIOS v1.0.0   (C) ACME DATA SYSTEMS",
    "",
    "CPU .............. 80286 @ 12 MHZ",
    "MEMORY TEST ...... 640K OK",
    "DETECTING CASH DRAWER ........... OK",
    "DETECTING RECEIPT PRINTER ....... OK",
    "DETECTING BARCODE SCANNER ....... OK",
    "MOUNTING DATABASE ............... OK",
    "LOADING PRODUCT FILE ............ OK",
]


class BootScreen(Screen):
    title = ""

    def __init__(self, app) -> None:
        super().__init__(app)
        self.played = False
        self.skipped = False

    def render(self) -> None:
        win = self.app.stdscr
        h, w = win.getmaxyx()
        widgets.fill(win, 0, 0, h, w, T.text)

        if not self.played:
            self.played = True
            win.nodelay(True)
            try:
                for i, line in enumerate(BOOT_LINES):
                    widgets.put(win, 1 + i, 2, line[: w - 4], T.text)
                    win.refresh()
                    time.sleep(0.07)
                    if win.getch() != -1:
                        self.skipped = True
                        break
            finally:
                win.nodelay(False)
            if not self.skipped:
                widgets.put(win, 1 + len(BOOT_LINES) + 1, 2, "STARTING GREENPOS...", T.bright)
                win.refresh()
                time.sleep(0.35)

        self._draw_logo(win, h, w)

    def _draw_logo(self, win, h: int, w: int) -> None:
        art = logo.render("GREENPOS", T.g.ascii)
        # Sit the logo under the POST lines; centre it on very short screens.
        top = 1 + len(BOOT_LINES) + 2
        if top + len(art) + 6 > h:
            top = max((h - (len(art) + 8)) // 2, 0)
        for i, row in enumerate(art):
            widgets.center(win, top + i, row, T.bright, width=w)
        widgets.center(win, top + len(art) + 1, "POINT OF SALE SYSTEM  v1.0", T.text, width=w)
        widgets.center(win, top + len(art) + 2, "-" * 44, T.dim, width=w)
        widgets.center(win, top + len(art) + 4, "PRESS ANY KEY TO CONTINUE", T.inv, width=w)
        widgets.center(win, h - 2, "640K RAM OK  /  28 ITEMS LOADED", T.dim, width=w)

    def handle(self, key: int):
        if not self.played:
            return None
        from .login import LoginScreen

        return LoginScreen(self.app)
