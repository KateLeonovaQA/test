"""Scrollable text viewer used for reports and help pages."""

from __future__ import annotations

import curses
from datetime import datetime
from pathlib import Path

from .. import receipt as receipt_mod
from ..config import exports_dir
from . import widgets
from .app import Screen
from .theme import T


class TextScreen(Screen):
    def __init__(self, app, title: str, lines: list[str], on_export=None,
                 export_hint: str = "") -> None:
        super().__init__(app)
        self.title = title
        self.lines = lines
        self.top = 0
        self.on_export = on_export
        self.export_hint = export_hint

    def keys(self):
        keys = [("UP/DOWN", "SCROLL"), ("P", "PRINT")]
        if self.on_export:
            keys.append(("E", "EXPORT CSV"))
        keys.append(("ESC", "BACK"))
        return keys

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())
        visible = ch - 1
        max_top = max(len(self.lines) - visible, 0)
        self.top = max(0, min(self.top, max_top))
        for i in range(visible):
            idx = self.top + i
            if idx >= len(self.lines):
                break
            widgets.put(win, cy + i, cx, self.lines[idx][: cw - 1], T.text)

        if len(self.lines) > visible:
            pct = int((self.top / max_top) * 100) if max_top else 100
            widgets.put(win, cy + ch - 1, cx + cw - 14, f" {self.top + 1:>4} {pct:>3}% ", T.dim)
        if self.app.flash_text:
            self.app.draw_flash(win, cy + ch - 1, cx, min(cw - 16, 50))

    def handle(self, key: int):
        visible = self.app.stdscr.getmaxyx()[0] - 3
        if key == curses.KEY_UP:
            self.top = max(self.top - 1, 0)
            return None
        if key == curses.KEY_DOWN:
            self.top += 1
            return None
        if key == curses.KEY_PPAGE:
            self.top = max(self.top - visible, 0)
            return None
        if key == curses.KEY_NPAGE:
            self.top += visible
            return None
        if key == curses.KEY_HOME:
            self.top = 0
            return None
        if key == curses.KEY_END:
            self.top = max(len(self.lines) - visible, 0)
            return None
        if key in (ord("p"), ord("P")):
            safe = "".join(c if c.isalnum() else "-" for c in self.title)[:24]
            path = exports_dir() / f"{safe}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
            ok, msg = receipt_mod.print_receipt(path)
            self.app.flash(msg, error=not ok)
            return None
        if key in (ord("e"), ord("E")) and self.on_export:
            try:
                path = self.on_export()
                self.app.flash(f"EXPORTED: {Path(path).name}")
            except OSError as exc:
                self.app.flash(f"EXPORT FAILED: {exc.__class__.__name__}", error=True)
            return None
        if key in (27, ord("q"), ord("Q")):
            return "POP"
        return None
