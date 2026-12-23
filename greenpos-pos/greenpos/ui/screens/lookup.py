"""Live-filtering product lookup screen (F2 on the register)."""

from __future__ import annotations

import curses

from .. import widgets
from ..app import Screen
from ..theme import T


class LookupScreen(Screen):
    title = "ITEM LOOKUP"

    def __init__(self, app, on_pick=None, prompt: str = "SEARCH") -> None:
        super().__init__(app)
        self.on_pick = on_pick
        self.prompt = prompt
        self.query = ""
        self.sel = 0
        self.top = 0
        self.results = []

    def keys(self):
        return [("TYPE", "SEARCH"), ("UP/DOWN", "MOVE"), ("ENTER", "SELECT"), ("ESC", "CANCEL")]

    def _refresh(self) -> None:
        self.results = self.app.store.list_products(search=self.query or None)
        self.sel = min(self.sel, max(len(self.results) - 1, 0))
        self.top = min(self.top, max(len(self.results) - 1, 0))

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())

        widgets.put(win, cy, cx, f"{self.prompt}:", T.text)
        field_x = cx + len(self.prompt) + 2
        field_w = min(34, cw - len(self.prompt) - 12)
        widgets.put(win, cy, field_x, "[" + self.query.ljust(field_w - 2)[: field_w - 2] + "]", T.inv)
        widgets.put(win, cy, field_x + field_w + 1, f"{len(self.results)} ITEMS", T.dim)

        widgets.hline(win, cy + 1, cx, cw, T.bright)
        hdr = f"{'SKU':<8} {'DESCRIPTION':<28} {'DEPT':<12} {'PRICE':>9} {'STOCK':>6}"
        widgets.put(win, cy + 2, cx, hdr, T.bright)
        widgets.hline(win, cy + 3, cx, cw, T.bright)

        rows = ch - 5
        if self.sel < self.top:
            self.top = self.sel
        elif self.sel >= self.top + rows:
            self.top = self.sel - rows + 1

        for i in range(rows):
            idx = self.top + i
            if idx >= len(self.results):
                break
            p = self.results[idx]
            line = (
                f"{p.sku:<8} {p.name[:27]:<28} {p.dept[:11]:<12} "
                f"{self.app.money(p.price_cents):>9} {p.stock:>6}"
            )
            y = cy + 4 + i
            if idx == self.sel:
                widgets.put(win, y, cx, " " + line.ljust(cw - 2), T.inv)
            else:
                widgets.put(win, y, cx, " " + line, T.text)

        if not self.results:
            widgets.center(win, cy + 4 + rows // 2, "*** NO MATCHING ITEMS ***", T.inv,
                           x0=cx, width=cw)

        if len(self.results) > rows:
            widgets.put(win, cy + ch - 1, cx + cw - 12, f"{self.sel + 1}/{len(self.results)}".rjust(10), T.dim)

    def handle(self, key: int):
        if key in (curses.KEY_UP,):
            self.sel = max(self.sel - 1, 0)
            return None
        if key in (curses.KEY_DOWN,):
            self.sel = min(self.sel + 1, max(len(self.results) - 1, 0))
            return None
        if key == curses.KEY_PPAGE:
            self.sel = max(self.sel - 10, 0)
            return None
        if key == curses.KEY_NPAGE:
            self.sel = min(self.sel + 10, max(len(self.results) - 1, 0))
            return None
        if key in (curses.KEY_BACKSPACE, 8, 127):
            self.query = self.query[:-1]
            self.sel = 0
            self.top = 0
            self._refresh()
            return None
        if key in (10, 13, curses.KEY_ENTER):
            if self.results:
                product = self.results[self.sel]
                if self.on_pick:
                    self.on_pick(product)
                return "POP"
            self.app.beep()
            return None
        if key == 27:
            return "POP"
        if 32 <= key < 127:
            self.query += chr(key)
            self.sel = 0
            self.top = 0
            self._refresh()
            return None
        return None
