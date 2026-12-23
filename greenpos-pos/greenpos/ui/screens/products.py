"""Product file maintenance (manager only)."""

from __future__ import annotations

import curses

from ... import reports
from ...config import exports_dir
from ...db import StoreError
from .. import widgets
from ..app import Screen
from ..form import FormField, FormScreen
from ..theme import T


class ProductsScreen(Screen):
    title = "PRODUCT FILE"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.query = ""
        self.sel = 0
        self.top = 0
        self.products = []
        self._refresh()

    def keys(self):
        return [
            ("F2", "NEW"), ("ENTER", "EDIT"), ("F4", "DELETE"), ("F5", "EXPORT CSV"),
            ("ESC", "BACK"),
        ]

    def _refresh(self) -> None:
        self.products = self.app.store.list_products(search=self.query or None)
        if self.products:
            self.sel = max(0, min(self.sel, len(self.products) - 1))
        else:
            self.sel = 0

    def render(self) -> None:
        self._refresh()
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())

        widgets.put(win, cy, cx, "SEARCH:", T.text)
        widgets.put(win, cy, cx + 8, "[" + self.query.ljust(26)[:26] + "]", T.inv)
        widgets.put(win, cy, cx + 38, f"{len(self.products)} ITEMS", T.dim)

        widgets.hline(win, cy + 1, cx, cw, T.bright)
        hdr = f"{'SKU':<8} {'DESCRIPTION':<28} {'DEPT':<12} {'PRICE':>9} {'TAX':>4} {'STOCK':>6}"
        widgets.put(win, cy + 2, cx, hdr, T.bright)
        widgets.hline(win, cy + 3, cx, cw, T.bright)

        rows = ch - 7
        if self.sel < self.top:
            self.top = self.sel
        elif self.sel >= self.top + rows:
            self.top = self.sel - rows + 1
        self.top = max(0, min(self.top, max(len(self.products) - rows, 0)))

        for i in range(rows):
            idx = self.top + i
            if idx >= len(self.products):
                break
            p = self.products[idx]
            line = (
                f"{p.sku:<8} {p.name[:27]:<28} {p.dept[:11]:<12} "
                f"{self.app.money(p.price_cents):>9} {'Y' if p.taxable else 'N':>4} {p.stock:>6}"
            )
            y = cy + 4 + i
            if idx == self.sel:
                widgets.put(win, y, cx, " " + line.ljust(cw - 2), T.inv)
            else:
                widgets.put(win, y, cx, " " + line, T.text)

        if not self.products:
            widgets.center(win, cy + 4 + rows // 2, "*** NO PRODUCTS MATCH ***", T.inv, x0=cx, width=cw)

        rule_y = cy + 4 + rows
        widgets.hline(win, rule_y, cx, cw, T.bright)
        if self.products:
            p = self.products[self.sel]
            detail = (
                f"BARCODE: {p.barcode or '(NONE)':<18} DEPT: {p.dept:<12} "
                f"STOCK: {p.stock:<5} {'TAXABLE' if p.taxable else 'NON-TAXABLE'}"
            )
            widgets.put(win, rule_y + 1, cx, detail[: cw - 1], T.dim)
        if self.app.flash_text:
            self.app.draw_flash(win, rule_y + 2, cx, cw - 1)

    # -- actions ------------------------------------------------------------ #
    def _form(self, product=None):
        app = self.app
        fields = [
            FormField("sku", "SKU", product.sku if product else "", required=True, width=16,
                      maxlen=12, hint="UNIQUE PRODUCT CODE - REQUIRED"),
            FormField("barcode", "BARCODE", product.barcode if product else "", width=22, maxlen=20,
                      hint="SCANNED BARCODE - OPTIONAL"),
            FormField("name", "DESCRIPTION", product.name if product else "", required=True,
                      width=34, maxlen=34, hint="WHAT THE CUSTOMER SEES ON THE RECEIPT"),
            FormField("dept", "DEPARTMENT", product.dept if product else "GENERAL", width=16,
                      maxlen=16, hint="USED FOR GROUPING IN REPORTS"),
            FormField("price", "PRICE", product.price_cents if product else 0, kind="money",
                      width=12, hint="UNIT PRICE, E.G. 3.49"),
            FormField("taxable", "TAXABLE", product.taxable if product else True, kind="bool",
                      hint="SPACE TOGGLES TAXABLE / NON-TAXABLE"),
            FormField("stock", "STOCK ON HAND", product.stock if product else 0, kind="int",
                      width=8, hint="CURRENT INVENTORY COUNT"),
        ]

        def on_save(values):
            try:
                if product is None:
                    app.store.add_product(
                        values["sku"], values["name"], values["price"],
                        barcode=values["barcode"], dept=values["dept"],
                        taxable=values["taxable"], stock=values["stock"],
                    )
                    app.flash(f"PRODUCT {values['sku']} CREATED")
                else:
                    app.store.update_product(
                        product.id,
                        sku=values["sku"], barcode=values["barcode"], name=values["name"],
                        dept=values["dept"], price_cents=values["price"],
                        taxable=values["taxable"], stock=values["stock"],
                    )
                    app.flash(f"PRODUCT {values['sku']} UPDATED")
            except StoreError as exc:
                return str(exc)
            return True

        return FormScreen(
            app,
            "PRODUCT - NEW" if product is None else f"PRODUCT - EDIT {product.sku}",
            fields, on_save,
            intro="FILL IN THE PRODUCT DETAILS. TAB MOVES BETWEEN FIELDS.",
            note="F10 SAVES THE PRODUCT",
        )

    def _delete(self) -> None:
        if not self.products:
            self.app.flash("NO PRODUCT SELECTED", error=True)
            return
        p = self.products[self.sel]
        if self.app.confirm("DELETE PRODUCT", f"DELETE {p.sku} {p.name[:24]}?"):
            self.app.store.delete_product(p.id)
            self.app.flash(f"PRODUCT {p.sku} DELETED")

    def handle(self, key: int):
        if key == curses.KEY_UP:
            self.sel = max(self.sel - 1, 0)
            return None
        if key == curses.KEY_DOWN:
            self.sel = min(self.sel + 1, max(len(self.products) - 1, 0))
            return None
        if key == curses.KEY_PPAGE:
            self.sel = max(self.sel - 10, 0)
            return None
        if key == curses.KEY_NPAGE:
            self.sel = min(self.sel + 10, max(len(self.products) - 1, 0))
            return None
        if key == curses.KEY_F2:
            return self._form(None)
        if key in (10, 13, curses.KEY_ENTER, curses.KEY_F3):
            if self.products:
                return self._form(self.products[self.sel])
            self.app.beep()
            return None
        if key == curses.KEY_F4:
            self._delete()
            return None
        if key == curses.KEY_F5:
            try:
                path = reports.export_products_csv(self.app.store, exports_dir())
                self.app.flash(f"EXPORTED: {path.name}")
            except OSError as exc:
                self.app.flash(f"EXPORT FAILED: {exc.__class__.__name__}", error=True)
            return None
        if key in (curses.KEY_BACKSPACE, 8, 127):
            self.query = self.query[:-1]
            self.sel = 0
            self.top = 0
            return None
        if key == 27:
            return "POP"
        if 32 <= key < 127:
            self.query += chr(key).upper()
            self.sel = 0
            self.top = 0
            return None
        return None
