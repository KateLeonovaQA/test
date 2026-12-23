"""The register / sale screen."""

from __future__ import annotations

import curses

from .. import widgets
from ..app import Screen
from ..theme import T
from .lookup import LookupScreen


class RegisterScreen(Screen):
    title = "REGISTER"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.buf = ""
        self.qty_buf = "1"
        self.focus = "scan"
        self.sel = 0
        self.top = 0

    def keys(self):
        return [
            ("F2", "FIND"), ("F3", "VOID"), ("F4", "QTY"), ("F5", "CLEAR"),
            ("F6", "REPEAT"), ("F9", "PAY"), ("F10", "MENU"),
        ]

    # -- rendering ---------------------------------------------------------- #
    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())
        store = self.app.store
        cart = self.app.cart

        # header
        widgets.put(win, cy, cx, f"STORE: {store.get_setting('store_name', '')}"[: cw // 2], T.text)
        widgets.put(
            win, cy, cx + cw // 2,
            f"CASHIER: {self.app.user.name if self.app.user else '---'}", T.bright,
        )
        reg = store.get_setting("register_name", "REG 01")
        widgets.put(win, cy, cx + cw - len(reg) - 1, reg, T.text)
        widgets.hline(win, cy + 1, cx, cw, T.bright)

        # input line
        y = cy + 2
        widgets.put(win, y, cx, "SCAN/SKU:", T.bright)
        scan_x = cx + 10
        scan_w = 22
        scan_txt = self.buf.ljust(scan_w - 2)[: scan_w - 2]
        if self.focus == "scan":
            widgets.put(win, y, scan_x, "[" + scan_txt + "]", T.inv)
        else:
            widgets.put(win, y, scan_x, " " + scan_txt + " ", T.text)

        qty_x = scan_x + scan_w + 2
        widgets.put(win, y, qty_x, "QTY:", T.bright)
        qtxt = self.qty_buf.ljust(3)[:3]
        if self.focus == "qty":
            widgets.put(win, y, qty_x + 5, "[" + qtxt + "]", T.inv)
        else:
            widgets.put(win, y, qty_x + 5, " " + qtxt + " ", T.text)

        tax_label = f"TAX {self.app.tax_rate() / 100:.2f}%"
        widgets.put(win, y, cx + cw - len(tax_label), tax_label, T.dim)
        widgets.hline(win, cy + 3, cx, cw, T.bright)

        # column header
        hdr = f"{'#':>2}  {'SKU':<8} {'DESCRIPTION':<26} {'QTY':>4} {'PRICE':>9} {'AMOUNT':>10}"
        widgets.put(win, cy + 4, cx, hdr, T.bright)
        widgets.hline(win, cy + 5, cx, cw, T.bright)

        # lines
        list_y = cy + 6
        list_h = max(ch - 6 - 5, 1)
        lines = cart.lines
        if self.sel < self.top:
            self.top = self.sel
        elif self.sel >= self.top + list_h:
            self.top = self.sel - list_h + 1
        self.top = max(0, min(self.top, max(len(lines) - list_h, 0)))

        for i in range(list_h):
            idx = self.top + i
            if idx >= len(lines):
                break
            line = lines[idx]
            text = (
                f"{idx + 1:>2}  {line.sku:<8} {line.name[:25]:<26} {line.qty:>4} "
                f"{self.app.money(line.unit_price_cents):>9} {self.app.money(line.line_total_cents):>10}"
            )
            yy = list_y + i
            if idx == self.sel:
                widgets.put(win, yy, cx, " " + text.ljust(cw - 2), T.inv)
            else:
                widgets.put(win, yy, cx, " " + text, T.text)

        if not lines:
            widgets.center(win, list_y + 2, "*** EMPTY TICKET - SCAN OR TYPE A SKU ***", T.dim,
                           x0=cx, width=cw)
            widgets.center(win, list_y + 4, "F2 = ITEM LOOKUP", T.dim, x0=cx, width=cw)

        if len(lines) > list_h:
            pos = f" {self.sel + 1}/{len(lines)} "
            widgets.put(win, list_y + list_h - 1, cx + cw - len(pos) - 1, pos, T.dim)

        # totals
        totals = cart.totals(self.app.tax_rate())
        rule_y = list_y + list_h
        widgets.hline(win, rule_y, cx, cw, T.bright)
        ty = rule_y + 1
        widgets.put(win, ty, cx, f"ITEMS: {cart.item_count:<4}", T.text)
        widgets.put(win, ty, cx + 14, f"SUBTOTAL: {self.app.money(totals['subtotal_cents']):>10}", T.text)
        widgets.put(win, ty, cx + 40, f"TAX: {self.app.money(totals['tax_cents']):>8}", T.text)
        widgets.put(
            win, ty, cx + cw - 20, f"TOTAL: {self.app.money(totals['total_cents']):>11}",
            T.bright,
        )

        # flash / hint line
        if self.app.flash_text:
            self.app.draw_flash(win, ty + 1, cx, cw)
        else:
            widgets.put(
                win, ty + 1, cx,
                "TYPE CODE + ENTER  OR  F2 LOOKUP   (3*1001 = 3 UNITS)".ljust(cw)[:cw], T.dim,
            )

    # -- actions ------------------------------------------------------------ #
    def _process_scan(self) -> None:
        text = self.buf.strip()
        if not text:
            return
        qty: int | None = None
        code = text
        if "*" in text:
            left, right = text.split("*", 1)
            if left.isdigit() and left:
                qty = int(left)
                code = right
        if qty is None:
            try:
                qty = int(self.qty_buf.strip()) if self.qty_buf.strip() else 1
            except ValueError:
                qty = 1
        if qty <= 0:
            qty = 1
        product = self.app.store.find_product(code)
        if product is None:
            self.app.flash(f"NOT FOUND: {code.upper()}", error=True)
            self.buf = ""
            return
        self.app.cart.add_product(product, qty)
        self.app.last_added = product
        self.sel = len(self.app.cart.lines) - 1
        self.buf = ""
        self.qty_buf = "1"
        if product.stock <= 0:
            self.app.flash(f"ADDED {product.name} - WARNING: OUT OF STOCK")
        else:
            self.app.flash(f"ADDED {qty} x {product.name} @ {self.app.money(product.price_cents)}")

    def _void_line(self) -> None:
        cart = self.app.cart
        if not cart.lines:
            self.app.flash("NO LINE TO VOID", error=True)
            return
        line = cart.remove(self.sel)
        self.sel = max(0, min(self.sel, len(cart.lines) - 1))
        self.app.flash(f"VOIDED: {line.name}")

    def _change_qty(self) -> None:
        cart = self.app.cart
        if not cart.lines:
            self.app.flash("NO LINE SELECTED", error=True)
            return
        line = cart.lines[self.sel]
        value = self.app.dialog_input(
            "CHANGE QUANTITY", f"{line.name[:24]}  QTY:", initial=str(line.qty), numeric=True,
            maxlen=5,
        )
        if value is None or not value.strip():
            return
        try:
            qty = int(value)
        except ValueError:
            self.app.flash("INVALID QUANTITY", error=True)
            return
        if qty <= 0:
            cart.remove(self.sel)
            self.sel = max(0, min(self.sel, len(cart.lines) - 1))
            self.app.flash("LINE VOIDED")
        else:
            cart.set_qty(self.sel, qty)
            self.app.flash(f"QTY SET TO {qty}")

    def _clear_cart(self) -> None:
        if self.app.cart.is_empty:
            self.app.flash("TICKET ALREADY EMPTY")
            return
        if self.app.confirm("CLEAR TICKET", "VOID ALL ITEMS ON THIS TICKET?"):
            self.app.cart.clear()
            self.sel = 0
            self.app.flash("TICKET CLEARED")

    def _repeat(self) -> None:
        if self.app.last_added is None:
            self.app.flash("NOTHING TO REPEAT", error=True)
            return
        self.app.cart.add_product(self.app.last_added, 1)
        self.sel = len(self.app.cart.lines) - 1
        self.app.flash(f"REPEATED: {self.app.last_added.name}")

    def _pay(self):
        if self.app.cart.is_empty:
            self.app.flash("TICKET IS EMPTY", error=True)
            return None
        from .payment import PaymentScreen

        return PaymentScreen(self.app)

    def _leave(self):
        if not self.app.cart.is_empty:
            if not self.app.confirm("ABANDON TICKET", "TICKET HAS ITEMS - ABANDON SALE?"):
                return None
            self.app.cart.clear()
        return "POP"

    # -- key handling ------------------------------------------------------- #
    def handle(self, key: int):
        if key == 9:  # TAB
            self.focus = "qty" if self.focus == "scan" else "scan"
            if self.focus == "qty" and self.qty_buf == "1":
                self.qty_buf = ""
            elif self.focus == "scan" and not self.qty_buf.strip():
                self.qty_buf = "1"
            return None
        if key in (10, 13, curses.KEY_ENTER):
            if self.focus == "qty":
                self.focus = "scan"
                return None
            self._process_scan()
            return None
        if key == curses.KEY_F2:
            return LookupScreen(self.app, on_pick=self._pick)
        if key == curses.KEY_F3:
            self._void_line()
            return None
        if key == curses.KEY_F4:
            self._change_qty()
            return None
        if key == curses.KEY_F5:
            self._clear_cart()
            return None
        if key == curses.KEY_F6:
            self._repeat()
            return None
        if key == curses.KEY_F9:
            return self._pay()
        if key == curses.KEY_F10:
            return self._leave()
        if key == curses.KEY_F1:
            from .help import help_screen

            return help_screen(self.app)
        if key == curses.KEY_UP:
            self.sel = max(self.sel - 1, 0)
            return None
        if key == curses.KEY_DOWN:
            self.sel = min(self.sel + 1, max(len(self.app.cart.lines) - 1, 0))
            return None
        if key == curses.KEY_PPAGE:
            self.sel = max(self.sel - 10, 0)
            return None
        if key == curses.KEY_NPAGE:
            self.sel = min(self.sel + 10, max(len(self.app.cart.lines) - 1, 0))
            return None
        if key in (curses.KEY_BACKSPACE, 8, 127):
            if self.focus == "scan":
                self.buf = self.buf[:-1]
            else:
                self.qty_buf = self.qty_buf[:-1]
            return None
        if key == 27:
            if self.buf:
                self.buf = ""
                return None
            return self._leave()
        if 32 <= key < 127:
            ch = chr(key)
            if self.focus == "qty":
                if ch.isdigit() and len(self.qty_buf) < 3:
                    self.qty_buf += ch
                elif ch.isdigit():
                    self.app.beep()
            else:
                if len(self.buf) < 20:
                    self.buf += ch.upper()
            return None
        return None

    def _pick(self, product) -> None:
        self.app.cart.add_product(product, 1)
        self.app.last_added = product
        self.sel = len(self.app.cart.lines) - 1
        self.app.flash(f"ADDED {product.name} @ {self.app.money(product.price_cents)}")
