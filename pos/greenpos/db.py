"""SQLite storage."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .core import MAX_PRICE, Cart, Line, change_due, tax_for

SCHEMA = """
CREATE TABLE IF NOT EXISTS products(
    code TEXT PRIMARY KEY, name TEXT NOT NULL, price INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sales(
    id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL,
    net INTEGER, tax INTEGER, total INTEGER, tax_rate TEXT,
    method TEXT, tendered INTEGER, change INTEGER);
CREATE TABLE IF NOT EXISTS sale_lines(
    sale_id INTEGER NOT NULL REFERENCES sales(id),
    code TEXT, name TEXT, price INTEGER, qty INTEGER);
CREATE TABLE IF NOT EXISTS config(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

DEFAULTS = {"shop": "MY SHOP", "currency": "$", "tax_rate": "0", "tax_inclusive": "yes"}


class Store:
    def __init__(self, path: str | Path) -> None:
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # -- settings
    def settings(self) -> dict[str, str]:
        return DEFAULTS | dict(self.db.execute("SELECT key, value FROM config"))

    def save_settings(self, values: dict[str, str]) -> None:
        try:
            rate = Decimal(values["tax_rate"].strip())
        except InvalidOperation:
            raise ValueError("Tax rate must be a number") from None
        if not rate.is_finite() or not 0 <= rate <= 100:
            raise ValueError("Tax rate must be 0 to 100")
        inclusive = values["tax_inclusive"].strip().lower()
        if inclusive not in ("yes", "no"):
            raise ValueError("Prices include tax: enter yes or no")
        clean = {key: values[key].strip() for key in DEFAULTS}
        clean["tax_inclusive"] = inclusive
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO config VALUES(?, ?)", clean.items())

    # -- products
    def product(self, code: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM products WHERE code = ?", (code,)).fetchone()

    def products(self, search: str = "") -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM products WHERE instr(lower(name), lower(?)) OR instr(code, ?) "
            "OR ? = '' ORDER BY name",
            (search, search, search),
        ).fetchall()

    def save_product(self, code: str, name: str, price: int) -> None:
        code, name = code.strip(), name.strip()
        if not code or "*" in code:
            raise ValueError("Code is required and cannot contain *")
        if not name:
            raise ValueError("Name is required")
        if not 0 <= price <= MAX_PRICE:
            raise ValueError("Price out of range")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO products VALUES(?, ?, ?)", (code, name, price))

    def delete_product(self, code: str) -> None:
        # Sale lines keep their own name and price, so history is unaffected.
        with self.db:
            self.db.execute("DELETE FROM products WHERE code = ?", (code,))

    # -- sales
    def totals(self, cart: Cart) -> tuple[int, int, int]:
        cfg = self.settings()
        return tax_for(cart.subtotal, Decimal(cfg["tax_rate"]), cfg["tax_inclusive"] == "yes")

    def record_sale(self, cart: Cart, method: str, tendered: int | None = None) -> dict:
        if not cart.lines:
            raise ValueError("Nothing to sell")
        if method not in ("cash", "card"):
            raise ValueError("Unknown payment method")
        net, tax, total = self.totals(cart)
        tendered = total if method == "card" else tendered
        if tendered is None:
            raise ValueError("Enter the cash received")
        sale = {
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "net": net, "tax": tax, "total": total,
            "tax_rate": self.settings()["tax_rate"],
            "method": method, "tendered": tendered,
            "change": change_due(total, tendered),
        }
        with self.db:  # one transaction: all or nothing
            cursor = self.db.execute(
                "INSERT INTO sales(created, net, tax, total, tax_rate, method, tendered, change) "
                "VALUES(:created, :net, :tax, :total, :tax_rate, :method, :tendered, :change)",
                sale,
            )
            sale["id"] = cursor.lastrowid
            self.db.executemany(
                "INSERT INTO sale_lines VALUES(?, ?, ?, ?, ?)",
                [(sale["id"], l.code, l.name, l.price, l.qty) for l in cart.lines],
            )
        return sale

    def sale_lines(self, sale_id: int) -> list[Line]:
        rows = self.db.execute(
            "SELECT code, name, price, qty FROM sale_lines WHERE sale_id = ?", (sale_id,)
        )
        return [Line(*row) for row in rows]

    def sales_on(self, day: str) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM sales WHERE substr(created, 1, 10) = ? ORDER BY id", (day,)
        )
        return [dict(row) for row in rows]

    def day_summary(self, day: str) -> dict[str, int]:
        sales = self.sales_on(day)
        return {
            "count": len(sales),
            "cash": sum(s["total"] for s in sales if s["method"] == "cash"),
            "card": sum(s["total"] for s in sales if s["method"] == "card"),
            "tax": sum(s["tax"] for s in sales),
            "total": sum(s["total"] for s in sales),
        }
