"""Cashier login screen."""

from __future__ import annotations

import curses

from .. import logo, widgets
from ..app import Screen
from ..theme import T


class LoginScreen(Screen):
    title = "OPERATOR LOGIN"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.pin = ""
        self.attempts = 0

    def keys(self):
        return [("ENTER", "LOGIN"), ("ESC", "EXIT")]

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())
        art = logo.render("GREENPOS", T.g.ascii)
        for i, row in enumerate(art):
            widgets.center(win, cy + i, row, T.bright, x0=cx, width=cw)
        widgets.center(win, cy + len(art) + 1, "POINT OF SALE SYSTEM  v1.0", T.text, x0=cx, width=cw)

        box_w = min(56, cw - 4)
        box_x = cx + (cw - box_w) // 2
        box_y = cy + len(art) + 3
        widgets.box(win, box_y, box_x, 9, box_w, title="CASHIER LOGIN")

        users = self.app.store.list_users()
        names = "  ".join(u.name for u in users)
        widgets.put(win, box_y + 2, box_x + 3, "OPERATORS ON FILE:", T.text)
        widgets.put(win, box_y + 2, box_x + 22, names[: box_w - 24], T.bright)

        widgets.put(win, box_y + 4, box_x + 3, "ENTER YOUR PIN:", T.text)
        widgets.put(
            win, box_y + 4, box_x + 21, "[" + ("*" * len(self.pin)).ljust(10) + "]", T.inv
        )

        widgets.put(win, box_y + 6, box_x + 3, "PIN IS 4-8 DIGITS", T.dim)
        widgets.put(win, box_y + 7, box_x + 3, "DEFAULT: MANAGER 1234 / ALICE 1111", T.dim)

        self.app.draw_flash(win, cy + ch - 1, cx + 1, cw - 2)

    def handle(self, key: int):
        if key in (10, 13, curses.KEY_ENTER):
            user = self.app.store.authenticate(self.pin)
            if user is None:
                self.attempts += 1
                self.pin = ""
                self.app.flash("INVALID PIN - ACCESS DENIED", error=True)
                return None
            self.app.user = user
            self.app.flash(f"WELCOME {user.name} ({user.role})")
            from .menu import MenuScreen

            return MenuScreen(self.app)
        if key == 27:
            return "QUIT"
        if key in (curses.KEY_BACKSPACE, 8, 127):
            self.pin = self.pin[:-1]
            return None
        if 48 <= key <= 57 and len(self.pin) < 8:
            self.pin += chr(key)
            return None
        if key in (ord("q"), ord("Q")) and not self.pin:
            return "QUIT"
        if key != -1:
            self.app.beep()
        return None
