"""Post-sale receipt viewer."""

from __future__ import annotations

import curses

from ... import receipt as receipt_mod
from .. import widgets
from ..app import Screen
from ..theme import T


class ReceiptScreen(Screen):
    title = "RECEIPT"

    def __init__(self, app, sale, path) -> None:
        super().__init__(app)
        self.sale = sale
        self.path = path
        self.lines = receipt_mod.format_receipt(sale, app.store.settings_dict()).split("\n")
        self.top = 0
        self.visible = 1
        self.printed = False

    def keys(self):
        return [("P", "PRINT"), ("E", "OPEN FILE"), ("UP/DOWN", "SCROLL"),
                ("ENTER", "NEW SALE"), ("ESC", "BACK")]

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())

        box_w = min(46, cw - 2)
        box_h = min(len(self.lines) + 2, ch - 1)
        box_x = cx + (cw - box_w) // 2
        box_y = cy
        widgets.box(win, box_y, box_x, box_h, box_w, title=f"RECEIPT {self.sale.receipt_no}")

        visible = box_h - 2
        self.visible = max(visible, 1)
        for i in range(visible):
            idx = self.top + i
            if idx >= len(self.lines):
                break
            widgets.put(win, box_y + 1 + i, box_x + 3, self.lines[idx][: box_w - 6], T.text)

        if len(self.lines) > visible:
            last = min(self.top + visible, len(self.lines))
            tag = f" LINES {self.top + 1}-{last} OF {len(self.lines)} "
            widgets.put(win, box_y + box_h - 1, box_x + box_w - len(tag) - 1, tag, T.dim)

        footer_y = box_y + box_h
        if footer_y < cy + ch - 1:
            info = f"CHANGE DUE: {self.app.money(self.sale.change_cents)}   SAVED: {self.path}"
            widgets.put(win, footer_y, cx, info[: cw - 1], T.dim)
        if self.app.flash_text and footer_y + 1 < cy + ch:
            self.app.draw_flash(win, footer_y + 1, cx, cw - 1)

    def handle(self, key: int):
        if key in (ord("p"), ord("P")):
            ok, msg = receipt_mod.print_receipt(self.path)
            self.app.flash(msg, error=not ok)
            return None
        if key in (ord("e"), ord("E")):
            ok = receipt_mod.open_in_notepad(self.path)
            self.app.flash("OPENED IN EDITOR" if ok else "NOT AVAILABLE ON THIS SYSTEM",
                           error=not ok)
            return None
        if key == curses.KEY_UP:
            self.top = max(self.top - 1, 0)
            return None
        if key == curses.KEY_DOWN:
            self.top = min(self.top + 1, max(len(self.lines) - self.visible, 0))
            return None
        if key in (10, 13, curses.KEY_ENTER, 27):
            return "POP"
        return None
