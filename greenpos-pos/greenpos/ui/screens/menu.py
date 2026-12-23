"""Main menu."""

from __future__ import annotations

import curses
from datetime import date

from .. import logo, widgets
from ..app import Screen
from ..theme import T

# (number, label, action, required role or None)
ITEMS = [
    ("1", "REGISTER / NEW SALE", "register", None),
    ("2", "PRODUCT FILE", "products", "MANAGER"),
    ("3", "REPORTS", "reports", None),
    ("4", "SETTINGS", "settings", "MANAGER"),
    ("5", "HELP / KEY REFERENCE", "help", None),
    ("6", "LOG OUT", "logout", None),
    ("7", "EXIT TO DOS", "exit", None),
]


class MenuScreen(Screen):
    title = "MAIN MENU"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.sel = 0

    def keys(self):
        return [("UP/DOWN", "SELECT"), ("ENTER", "OPEN"), ("1-7", "QUICK"), ("ESC", "LOG OUT")]

    def _allowed(self, item) -> bool:
        role = item[3]
        if role is None:
            return True
        return bool(self.app.user and self.app.user.is_manager)

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome()

        art = logo.render("GREENPOS", T.g.ascii)
        for i, row in enumerate(art):
            widgets.put(win, cy + i, cx + 3, row, T.bright)
        widgets.put(win, cy + len(art) + 1, cx + 3, "POINT OF SALE SYSTEM  v1.0", T.dim)

        user = self.app.user
        reg = self.app.store.get_setting("register_name", "REG 01")
        store_name = self.app.store.get_setting("store_name", "GREENPOS")
        info_y = cy + len(art) + 3
        widgets.put(win, info_y, cx + 3, f"STORE: {store_name}"[: cw - 6], T.text)
        widgets.put(
            win, info_y, cx + cw - 34,
            f"OPERATOR: {user.name} ({user.role})"[:32], T.bright,
        )
        widgets.put(win, info_y + 1, cx + 3, f"REGISTER: {reg}", T.text)

        # menu box
        box_w = min(46, cw - 6)
        box_x = cx + 3
        box_y = info_y + 3
        box_h = len(ITEMS) + 2
        widgets.box(win, box_y, box_x, box_h, box_w, title="COMMAND MENU")
        for i, item in enumerate(ITEMS):
            num, label, _action, _role = item
            allowed = self._allowed(item)
            text = f" {num}  {label}"
            row_y = box_y + 1 + i
            if i == self.sel:
                widgets.put(win, row_y, box_x + 1, text.ljust(box_w - 2), T.inv)
            else:
                widgets.put(win, row_y, box_x + 1, text, T.text if allowed else T.dim)

        # today's snapshot, anchored just above the flash line
        day = date.today().isoformat()
        summary = self.app.store.day_summary(day)
        snap_y = max(cy + ch - 3, box_y + box_h)
        widgets.put(win, snap_y, cx + 3, f"TODAY  {day}", T.dim)
        widgets.put(
            win, snap_y + 1, cx + 3,
            f"TICKETS: {summary['tickets']:<4}  SALES: {self.app.money(summary['total_cents']):<12}"
            f"  TAX: {self.app.money(summary['tax_cents'])}",
            T.text,
        )

        if self.app.flash_text:
            self.app.draw_flash(win, cy + ch - 1, cx + 1, cw - 2)

    def _open(self, action: str):
        if action == "register":
            from .register import RegisterScreen

            return RegisterScreen(self.app)
        if action == "products":
            from .products import ProductsScreen

            return ProductsScreen(self.app)
        if action == "reports":
            from .reports import ReportsMenuScreen

            return ReportsMenuScreen(self.app)
        if action == "settings":
            from .settings import SettingsScreen

            return SettingsScreen(self.app)
        if action == "help":
            from .help import help_screen

            return help_screen(self.app)
        if action == "logout":
            self.app.user = None
            from .login import LoginScreen

            return LoginScreen(self.app)
        if action == "exit":
            return "QUIT"
        return None

    def handle(self, key: int):
        if key == curses.KEY_UP:
            self.sel = (self.sel - 1) % len(ITEMS)
            return None
        if key == curses.KEY_DOWN:
            self.sel = (self.sel + 1) % len(ITEMS)
            return None
        if key in (10, 13, curses.KEY_ENTER):
            item = ITEMS[self.sel]
            if not self._allowed(item):
                self.app.flash(f"{item[1]} REQUIRES MANAGER ACCESS", error=True)
                return None
            return self._open(item[2])
        if 49 <= key <= 55:  # '1'..'7'
            idx = key - 49
            if idx < len(ITEMS):
                item = ITEMS[idx]
                if not self._allowed(item):
                    self.app.flash(f"{item[1]} REQUIRES MANAGER ACCESS", error=True)
                    return None
                self.sel = idx
                return self._open(item[2])
        if key == 27:
            return self._open("logout")
        return None
