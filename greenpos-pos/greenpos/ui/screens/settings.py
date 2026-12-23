"""Settings and operator management (manager only)."""

from __future__ import annotations

import curses

from ...db import StoreError
from ...money import fmt_plain
from .. import widgets
from ..app import Screen
from ..form import FormField, FormScreen
from ..theme import T

OPTIONS = [
    ("STORE DETAILS", "store"),
    ("TAX & CURRENCY", "tax"),
    ("RECEIPT OPTIONS", "receipt"),
    ("SYSTEM OPTIONS", "system"),
    ("OPERATORS / PINs", "users"),
]


class SettingsScreen(Screen):
    title = "SETTINGS"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.sel = 0

    def keys(self):
        return [("UP/DOWN", "SELECT"), ("ENTER", "OPEN"), ("ESC", "BACK")]

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())
        store = self.app.store

        box_w = min(44, cw - 4)
        box_x = cx + max((cw - box_w) // 2, 0)
        box_y = cy + 1
        box_h = len(OPTIONS) + 2
        widgets.box(win, box_y, box_x, box_h, box_w, title="CONFIGURATION")
        for i, (label, _key) in enumerate(OPTIONS):
            text = f" {i + 1}  {label}"
            y = box_y + 1 + i
            if i == self.sel:
                widgets.put(win, y, box_x + 1, text.ljust(box_w - 2), T.inv)
            else:
                widgets.put(win, y, box_x + 1, text, T.text)

        info_y = box_y + box_h + 2
        widgets.put(win, info_y, cx + 3, f"STORE: {store.get_setting('store_name')}"[: cw - 6], T.text)
        widgets.put(
            win, info_y + 1, cx + 3,
            f"TAX RATE: {self.app.tax_rate() / 100:.2f}%    CURRENCY: {store.get_setting('currency')}    "
            f"REGISTER: {store.get_setting('register_name')}",
            T.text,
        )
        widgets.put(win, info_y + 2, cx + 3, f"DATA FILE: {store.path}", T.dim)
        if self.app.flash_text:
            self.app.draw_flash(win, cy + ch - 1, cx, cw - 1)

    # -- forms -------------------------------------------------------------- #
    def _store_form(self):
        store = self.app.store
        fields = [
            FormField("store_name", "STORE NAME", store.get_setting("store_name"), required=True,
                      width=34, maxlen=32),
            FormField("store_address", "ADDRESS", store.get_setting("store_address"), width=34,
                      maxlen=32),
            FormField("store_city", "CITY", store.get_setting("store_city"), width=34, maxlen=32),
            FormField("store_phone", "PHONE", store.get_setting("store_phone"), width=24, maxlen=20),
            FormField("register_name", "REGISTER NAME", store.get_setting("register_name"),
                      width=16, maxlen=12),
        ]
        return FormScreen(self.app, "STORE DETAILS", fields, self._save_settings,
                          intro="PRINTED AT THE TOP OF EVERY RECEIPT.")

    def _tax_form(self):
        store = self.app.store
        fields = [
            FormField("tax_rate_bp", "TAX RATE %", store.get_int_setting("tax_rate_bp", 825),
                      kind="money", width=10, hint="E.G. 8.25 FOR 8.25 PERCENT"),
            FormField("currency", "CURRENCY SYMBOL", store.get_setting("currency"), width=6,
                      maxlen=3, hint="E.G. $ OR EUR"),
        ]
        return FormScreen(self.app, "TAX & CURRENCY", fields, self._save_settings)

    def _receipt_form(self):
        store = self.app.store
        fields = [
            FormField("receipt_footer", "RECEIPT FOOTER", store.get_setting("receipt_footer"),
                      width=34, maxlen=32),
            FormField("auto_print", "AUTO PRINT", store.get_setting("auto_print") == "1",
                      kind="bool", hint="SPACE TOGGLES - PRINTS RECEIPT AFTER EACH SALE"),
        ]
        return FormScreen(self.app, "RECEIPT OPTIONS", fields, self._save_settings)

    def _system_form(self):
        store = self.app.store
        fields = [
            FormField("beep", "BEEP ON ERROR", store.get_setting("beep") == "1", kind="bool"),
            FormField("ascii_mode", "ASCII BOX MODE", store.get_setting("ascii_mode") == "1",
                      kind="bool", hint="USE +-| INSTEAD OF BOX DRAWING CHARACTERS"),
            FormField("show_boot", "BOOT SPLASH", store.get_setting("show_boot") == "1",
                      kind="bool", hint="SHOW THE BIOS POST SEQUENCE AT STARTUP"),
        ]
        return FormScreen(self.app, "SYSTEM OPTIONS", fields, self._save_settings)

    def _save_settings(self, values: dict):
        store = self.app.store
        for key, value in values.items():
            if isinstance(value, bool):
                store.set_setting(key, "1" if value else "0")
            elif isinstance(value, int):
                store.set_setting(key, value)
            else:
                store.set_setting(key, str(value).strip())
        # ASCII mode changes the glyph set immediately
        T.init(store.get_setting("ascii_mode") == "1")
        self.app.flash("SETTINGS SAVED")
        return True

    def handle(self, key: int):
        if key == curses.KEY_UP:
            self.sel = (self.sel - 1) % len(OPTIONS)
            return None
        if key == curses.KEY_DOWN:
            self.sel = (self.sel + 1) % len(OPTIONS)
            return None
        if key in (10, 13, curses.KEY_ENTER) or (49 <= key <= 53):
            if 49 <= key <= 53:
                self.sel = key - 49
            choice = OPTIONS[self.sel][1]
            if choice == "store":
                return self._store_form()
            if choice == "tax":
                return self._tax_form()
            if choice == "receipt":
                return self._receipt_form()
            if choice == "system":
                return self._system_form()
            if choice == "users":
                return UsersScreen(self.app)
        if key == 27:
            return "POP"
        return None


class UsersScreen(Screen):
    title = "OPERATORS"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.sel = 0
        self.users = app.store.list_users()

    def keys(self):
        return [("F2", "NEW"), ("F3", "CHANGE PIN"), ("F4", "DELETE"), ("ESC", "BACK")]

    def render(self) -> None:
        self.users = self.app.store.list_users()
        self.sel = max(0, min(self.sel, len(self.users) - 1))
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())

        widgets.hline(win, cy, cx, cw, T.bright)
        widgets.put(win, cy + 1, cx, f"{'#':<3}{'OPERATOR':<18}{'ROLE':<12}{'PIN':<10}", T.bright)
        widgets.hline(win, cy + 2, cx, cw, T.bright)
        for i, user in enumerate(self.users):
            line = f"{i + 1:<3}{user.name:<18}{user.role:<12}{'****':<10}"
            y = cy + 3 + i
            if i == self.sel:
                widgets.put(win, y, cx, " " + line.ljust(cw - 2), T.inv)
            else:
                widgets.put(win, y, cx, " " + line, T.text)
        widgets.put(win, cy + 4 + len(self.users), cx,
                    "MANAGERS CAN OPEN PRODUCT FILE AND SETTINGS.", T.dim)
        if self.app.flash_text:
            self.app.draw_flash(win, cy + ch - 1, cx, cw - 1)

    def _new(self) -> None:
        name = self.app.dialog_input("NEW OPERATOR", "OPERATOR NAME:")
        if not name or not name.strip():
            return
        pin = self.app.dialog_input("NEW OPERATOR", f"PIN FOR {name.strip().upper()}:", mask=True,
                                    maxlen=8)
        if not pin or not pin.strip():
            return
        idx = self.app.list_dialog("ROLE", ["CASHIER", "MANAGER"])
        role = "CASHIER" if idx is None else ["CASHIER", "MANAGER"][idx]
        try:
            self.app.store.add_user(name, pin, role)
            self.app.flash(f"OPERATOR {name.strip().upper()} CREATED")
        except StoreError as exc:
            self.app.flash(str(exc), error=True)

    def _change_pin(self) -> None:
        if not self.users:
            return
        user = self.users[self.sel]
        pin = self.app.dialog_input("CHANGE PIN", f"NEW PIN FOR {user.name}:", mask=True, maxlen=8)
        if pin is None or not pin.strip():
            return
        try:
            self.app.store.set_pin(user.id, pin)
            self.app.flash(f"PIN UPDATED FOR {user.name}")
        except StoreError as exc:
            self.app.flash(str(exc), error=True)

    def _delete(self) -> None:
        if not self.users:
            return
        user = self.users[self.sel]
        if self.app.confirm("DELETE OPERATOR", f"DELETE {user.name}?"):
            try:
                self.app.store.delete_user(user.id)
                self.app.flash(f"OPERATOR {user.name} DELETED")
            except StoreError as exc:
                self.app.flash(str(exc), error=True)

    def handle(self, key: int):
        if key == curses.KEY_UP:
            self.sel = max(self.sel - 1, 0)
            return None
        if key == curses.KEY_DOWN:
            self.sel = min(self.sel + 1, max(len(self.users) - 1, 0))
            return None
        if key == curses.KEY_F2:
            self._new()
            return None
        if key == curses.KEY_F3:
            self._change_pin()
            return None
        if key == curses.KEY_F4:
            self._delete()
            return None
        if key == 27:
            return "POP"
        return None
