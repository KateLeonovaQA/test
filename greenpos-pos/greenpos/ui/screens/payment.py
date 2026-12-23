"""Payment / tender screen."""

from __future__ import annotations

import curses

from ... import receipt as receipt_mod
from ...config import data_dir
from ...money import fmt_plain, parse_money
from .. import widgets
from ..app import Screen
from ..theme import T

METHODS = ["CASH", "CARD", "CHECK"]


class PaymentScreen(Screen):
    title = "PAYMENT"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.method_idx = 0
        self.tendered = ""
        self.done = False

    def keys(self):
        return [
            ("F1", "EXACT"), ("F2", "$20"), ("F3", "$50"), ("F4", "$100"),
            ("ENTER", "COMPLETE"), ("ESC", "CANCEL"),
        ]

    @property
    def method(self) -> str:
        return METHODS[self.method_idx]

    @property
    def total_cents(self) -> int:
        return self.app.cart.totals(self.app.tax_rate())["total_cents"]

    def _tendered_cents(self) -> int:
        if self.method != "CASH":
            return self.total_cents
        cents = parse_money(self.tendered)
        return cents if cents is not None else 0

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())
        cart = self.app.cart
        totals = cart.totals(self.app.tax_rate())
        total = totals["total_cents"]

        box_w = min(58, cw - 4)
        box_x = cx + (cw - box_w) // 2
        box_y = cy + 1
        box_h = min(15, ch - 2)
        widgets.box(win, box_y, box_x, box_h, box_w, title="TENDER")

        widgets.put(win, box_y + 2, box_x + 4, "TOTAL DUE", T.text)
        widgets.put(
            win, box_y + 2, box_x + box_w - 18,
            self.app.money(total).rjust(14), T.inv,
        )
        widgets.put(
            win, box_y + 3, box_x + 4,
            f"ITEMS: {cart.item_count}   SUBTOTAL: {self.app.money(totals['subtotal_cents'])}"
            f"   TAX: {self.app.money(totals['tax_cents'])}",
            T.dim,
        )
        widgets.hline(win, box_y + 5, box_x + 1, box_w - 2, T.bright)

        # payment method selector
        widgets.put(win, box_y + 6, box_x + 4, "PAYMENT METHOD:", T.text)
        mx = box_x + 22
        for i, name in enumerate(METHODS):
            label = f" {name} "
            if i == self.method_idx:
                widgets.put(win, box_y + 6, mx, label, T.inv)
            else:
                widgets.put(win, box_y + 6, mx, label, T.dim)
            mx += len(label) + 1

        if self.method == "CASH":
            widgets.put(win, box_y + 8, box_x + 4, "CASH TENDERED:", T.text)
            shown = self.tendered
            widgets.put(win, box_y + 8, box_x + 20, "[" + shown.ljust(10)[:10] + "]", T.inv)
            change = self._tendered_cents() - total
            widgets.put(win, box_y + 9, box_x + 4, "CHANGE DUE:", T.text)
            if change >= 0:
                widgets.put(win, box_y + 9, box_x + 20, self.app.money(change).rjust(12), T.bright)
            else:
                widgets.put(win, box_y + 9, box_x + 20, "SHORT " + self.app.money(-change), T.inv)
        else:
            widgets.put(win, box_y + 8, box_x + 4, f"{self.method} SALE - EXACT AMOUNT", T.text)
            widgets.put(win, box_y + 8, box_x + 34, self.app.money(total).rjust(12), T.bright)

        widgets.hline(win, box_y + 11, box_x + 1, box_w - 2, T.bright)
        if self.app.flash_text:
            self.app.draw_flash(win, box_y + 12, box_x + 2, box_w - 4)
        else:
            widgets.put(
                win, box_y + 12, box_x + 4,
                "LEFT/RIGHT = METHOD   TYPE AMOUNT   ENTER = COMPLETE", T.dim,
            )

    # -- actions ------------------------------------------------------------ #
    def _complete(self):
        if self.done:
            return None
        total = self.total_cents
        tendered = self._tendered_cents()
        if self.method == "CASH" and tendered < total:
            self.app.flash("TENDERED LESS THAN TOTAL", error=True)
            return None
        try:
            sale = self.app.store.create_sale(
                self.app.cart, self.method, tendered, self.app.user.name if self.app.user else "?"
            )
        except Exception as exc:  # StoreError and friends
            self.app.flash(str(exc).upper()[:60], error=True)
            return None

        settings = self.app.store.settings_dict()
        text = receipt_mod.format_receipt(sale, settings)
        path = receipt_mod.save_receipt(text, data_dir(), sale)
        self.app.cart.clear()
        self.app.last_added = None
        self.done = True

        if settings.get("auto_print") == "1":
            receipt_mod.print_receipt(path)

        from .receipt_screen import ReceiptScreen

        self.app.replace(ReceiptScreen(self.app, sale, path))
        self.app.flash(f"SALE COMPLETE  {sale.receipt_no}")
        return None

    def handle(self, key: int):
        if key == curses.KEY_LEFT:
            self.method_idx = (self.method_idx - 1) % len(METHODS)
            return None
        if key == curses.KEY_RIGHT:
            self.method_idx = (self.method_idx + 1) % len(METHODS)
            return None
        if key == 9:
            self.method_idx = (self.method_idx + 1) % len(METHODS)
            return None
        if key == curses.KEY_F1:
            self.tendered = fmt_plain(self.total_cents)
            return None
        if key == curses.KEY_F2:
            self.tendered = "20.00"
            return None
        if key == curses.KEY_F3:
            self.tendered = "50.00"
            return None
        if key == curses.KEY_F4:
            self.tendered = "100.00"
            return None
        if key in (10, 13, curses.KEY_ENTER):
            return self._complete()
        if key == 27:
            return "POP"
        if key in (curses.KEY_BACKSPACE, 8, 127):
            self.tendered = self.tendered[:-1]
            return None
        if 32 <= key < 127:
            ch = chr(key)
            if ch.isdigit() or ch == ".":
                if len(self.tendered) < 10:
                    self.tendered += ch
            return None
        return None
