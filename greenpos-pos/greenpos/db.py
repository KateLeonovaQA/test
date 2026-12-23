"""SQLite persistence for GREENPOS.

Everything the till needs lives in one small SQLite file (default:
%LOCALAPPDATA%\\GreenPOS\\greenpos.db on Windows, ~/.greenpos/greenpos.db
elsewhere).  The module is deliberately free of any UI code so it can be
unit-tested headlessly.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Sequence

from .money import tax_for

SCHEMA_VERSION = 1

DEFAULT_SETTINGS: dict[str, str] = {
    "store_name": "ACME CORNER MARKET",
    "store_address": "12 HIGH STREET",
    "store_city": "SPRINGFIELD",
    "store_phone": "(555) 010-2030",
    "tax_rate_bp": "825",  # 8.25 %
    "currency": "$",
    "receipt_footer": "THANK YOU FOR SHOPPING WITH US!",
    "receipt_counter": "0",
    "auto_print": "0",
    "beep": "1",
    "ascii_mode": "0",
    "show_boot": "1",
    "register_name": "REG 01",
    "schema_version": str(SCHEMA_VERSION),
}


# --------------------------------------------------------------------------- #
#  Records
# --------------------------------------------------------------------------- #
@dataclass
class Product:
    id: int
    sku: str
    barcode: str
    name: str
    dept: str
    price_cents: int
    taxable: bool
    stock: int
    active: bool = True

    @property
    def code(self) -> str:
        """The code a cashier is most likely to scan or type."""
        return self.barcode or self.sku


@dataclass
class User:
    id: int
    name: str
    role: str  # CASHIER | MANAGER
    active: bool = True

    @property
    def is_manager(self) -> bool:
        return self.role.upper() == "MANAGER"


@dataclass
class SaleItem:
    sku: str
    name: str
    qty: int
    unit_price_cents: int
    line_total_cents: int
    taxable: bool


@dataclass
class Sale:
    id: int
    receipt_no: str
    created_at: str
    day: str
    cashier: str
    subtotal_cents: int
    tax_cents: int
    total_cents: int
    tendered_cents: int
    change_cents: int
    payment: str
    status: str = "COMPLETED"
    note: str = ""
    items: list[SaleItem] = field(default_factory=list)

    @property
    def is_void(self) -> bool:
        return self.status.upper() == "VOID"


class StoreError(Exception):
    """Raised for user-correctable storage problems (duplicate SKU, ...)."""


# --------------------------------------------------------------------------- #
#  Store
# --------------------------------------------------------------------------- #
class Store:
    def __init__(self, path: str | os.PathLike[str], seed: bool = False):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self._create_schema()
        self._ensure_defaults()
        if seed:
            self.seed_demo_data()

    # -- lifecycle ---------------------------------------------------------- #
    def close(self) -> None:
        try:
            self.conn.commit()
            self.conn.close()
        except sqlite3.Error:
            pass

    def _create_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                sku          TEXT NOT NULL UNIQUE,
                barcode      TEXT NOT NULL DEFAULT '',
                name         TEXT NOT NULL,
                dept         TEXT NOT NULL DEFAULT 'GENERAL',
                price_cents  INTEGER NOT NULL DEFAULT 0,
                taxable      INTEGER NOT NULL DEFAULT 1,
                stock        INTEGER NOT NULL DEFAULT 0,
                active       INTEGER NOT NULL DEFAULT 1
            );
            CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);

            CREATE TABLE IF NOT EXISTS users (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                name      TEXT NOT NULL,
                role      TEXT NOT NULL DEFAULT 'CASHIER',
                pin_hash  TEXT NOT NULL,
                active    INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS sales (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_no      TEXT NOT NULL UNIQUE,
                created_at      TEXT NOT NULL,
                day             TEXT NOT NULL,
                cashier         TEXT NOT NULL,
                subtotal_cents  INTEGER NOT NULL,
                tax_cents       INTEGER NOT NULL,
                total_cents     INTEGER NOT NULL,
                tendered_cents  INTEGER NOT NULL,
                change_cents    INTEGER NOT NULL,
                payment         TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'COMPLETED',
                note            TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_sales_day ON sales(day);

            CREATE TABLE IF NOT EXISTS sale_items (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id           INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                sku               TEXT NOT NULL,
                name              TEXT NOT NULL,
                qty               INTEGER NOT NULL,
                unit_price_cents  INTEGER NOT NULL,
                line_total_cents  INTEGER NOT NULL,
                taxable           INTEGER NOT NULL DEFAULT 1
            );
            CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);

            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def _ensure_defaults(self) -> None:
        cur = self.conn.cursor()
        for key, value in DEFAULT_SETTINGS.items():
            cur.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO NOTHING",
                (key, value),
            )
        if not self.get_setting("pin_salt"):
            cur.execute(
                "INSERT INTO settings(key, value) VALUES('pin_salt', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (secrets.token_hex(16),),
            )
        self.conn.commit()
        if not self.list_users():
            self.add_user("MANAGER", "1234", "MANAGER")
            self.add_user("ALICE", "1111", "CASHIER")
            self.add_user("BOB", "2222", "CASHIER")

    # -- settings ----------------------------------------------------------- #
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return DEFAULT_SETTINGS.get(key, default)
        return row["value"]

    def get_int_setting(self, key: str, default: int = 0) -> int:
        try:
            return int(self.get_setting(key, str(default)))
        except (TypeError, ValueError):
            return default

    def set_setting(self, key: str, value: object) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
        self.conn.commit()

    def settings_dict(self) -> dict[str, str]:
        return {r["key"]: r["value"] for r in self.conn.execute("SELECT * FROM settings")}

    # -- users -------------------------------------------------------------- #
    def _hash_pin(self, pin: str) -> str:
        salt = self.get_setting("pin_salt", "greenpos")
        return hashlib.sha256(f"{salt}:{pin}".encode("utf-8")).hexdigest()

    def list_users(self, include_inactive: bool = False) -> list[User]:
        sql = "SELECT * FROM users"
        if not include_inactive:
            sql += " WHERE active = 1"
        sql += " ORDER BY role DESC, name"
        return [
            User(r["id"], r["name"], r["role"], bool(r["active"]))
            for r in self.conn.execute(sql)
        ]

    def authenticate(self, pin: str) -> User | None:
        pin = (pin or "").strip()
        if not pin:
            return None
        digest = self._hash_pin(pin)
        for row in self.conn.execute("SELECT * FROM users WHERE active = 1"):
            if secrets.compare_digest(row["pin_hash"], digest):
                return User(row["id"], row["name"], row["role"], True)
        return None

    def add_user(self, name: str, pin: str, role: str = "CASHIER") -> int:
        name = (name or "").strip().upper()
        if not name:
            raise StoreError("NAME REQUIRED")
        if not (pin or "").strip():
            raise StoreError("PIN REQUIRED")
        cur = self.conn.execute(
            "INSERT INTO users(name, role, pin_hash) VALUES(?, ?, ?)",
            (name, role.upper(), self._hash_pin(pin)),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def set_pin(self, user_id: int, pin: str) -> None:
        if not (pin or "").strip():
            raise StoreError("PIN REQUIRED")
        self.conn.execute(
            "UPDATE users SET pin_hash = ? WHERE id = ?", (self._hash_pin(pin), user_id)
        )
        self.conn.commit()

    def delete_user(self, user_id: int) -> None:
        if self.conn.execute("SELECT COUNT(*) c FROM users WHERE active = 1").fetchone()["c"] <= 1:
            raise StoreError("CANNOT DELETE THE LAST USER")
        self.conn.execute("UPDATE users SET active = 0 WHERE id = ?", (user_id,))
        self.conn.commit()

    # -- products ----------------------------------------------------------- #
    @staticmethod
    def _row_to_product(row: sqlite3.Row) -> Product:
        return Product(
            id=row["id"],
            sku=row["sku"],
            barcode=row["barcode"],
            name=row["name"],
            dept=row["dept"],
            price_cents=row["price_cents"],
            taxable=bool(row["taxable"]),
            stock=row["stock"],
            active=bool(row["active"]),
        )

    def list_products(
        self,
        include_inactive: bool = False,
        search: str | None = None,
        dept: str | None = None,
    ) -> list[Product]:
        sql = "SELECT * FROM products WHERE 1=1"
        params: list[object] = []
        if not include_inactive:
            sql += " AND active = 1"
        if dept:
            sql += " AND dept = ?"
            params.append(dept)
        if search:
            like = f"%{search.strip().upper()}%"
            sql += (
                " AND (UPPER(name) LIKE ? OR UPPER(sku) LIKE ? OR UPPER(barcode) LIKE ? "
                "OR UPPER(dept) LIKE ?)"
            )
            params += [like, like, like, like]
        sql += " ORDER BY name"
        return [self._row_to_product(r) for r in self.conn.execute(sql, params)]

    def get_product(self, product_id: int) -> Product | None:
        row = self.conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return self._row_to_product(row) if row else None

    def find_product(self, code: str) -> Product | None:
        """Look a product up by barcode or SKU (exact, case-insensitive)."""
        code = (code or "").strip()
        if not code:
            return None
        row = self.conn.execute(
            "SELECT * FROM products WHERE active = 1 AND "
            "(UPPER(barcode) = UPPER(?) OR UPPER(sku) = UPPER(?)) "
            "ORDER BY CASE WHEN barcode = ? THEN 0 ELSE 1 END LIMIT 1",
            (code, code, code),
        ).fetchone()
        return self._row_to_product(row) if row else None

    def add_product(
        self,
        sku: str,
        name: str,
        price_cents: int,
        barcode: str = "",
        dept: str = "GENERAL",
        taxable: bool = True,
        stock: int = 0,
    ) -> int:
        sku = (sku or "").strip().upper()
        name = (name or "").strip().upper()
        if not sku:
            raise StoreError("SKU REQUIRED")
        if not name:
            raise StoreError("DESCRIPTION REQUIRED")
        if price_cents < 0:
            raise StoreError("PRICE CANNOT BE NEGATIVE")
        try:
            cur = self.conn.execute(
                "INSERT INTO products(sku, barcode, name, dept, price_cents, taxable, stock) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (
                    sku, barcode.strip(), name, (dept or "GENERAL").strip().upper(),
                    price_cents, int(bool(taxable)), int(stock),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise StoreError(f"SKU {sku} ALREADY EXISTS") from exc
        self.conn.commit()
        return int(cur.lastrowid)

    def update_product(self, product_id: int, **fields: object) -> None:
        allowed = {"sku", "barcode", "name", "dept", "price_cents", "taxable", "stock", "active"}
        sets, params = [], []
        for key, value in fields.items():
            if key not in allowed:
                raise StoreError(f"UNKNOWN FIELD {key}")
            if key in ("sku", "name", "dept") and isinstance(value, str):
                value = value.strip().upper()
            if key == "barcode" and isinstance(value, str):
                value = value.strip()
            if key in ("taxable", "active"):
                value = int(bool(value))
            sets.append(f"{key} = ?")
            params.append(value)
        if not sets:
            return
        params.append(product_id)
        try:
            self.conn.execute(f"UPDATE products SET {', '.join(sets)} WHERE id = ?", params)
        except sqlite3.IntegrityError as exc:
            raise StoreError("DUPLICATE SKU") from exc
        self.conn.commit()

    def delete_product(self, product_id: int) -> None:
        """Soft-delete: keeps sales history intact."""
        self.conn.execute("UPDATE products SET active = 0 WHERE id = ?", (product_id,))
        self.conn.commit()

    def departments(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT dept FROM products WHERE active = 1 ORDER BY dept"
        ).fetchall()
        return [r["dept"] for r in rows] or ["GENERAL"]

    # -- sales -------------------------------------------------------------- #
    def next_receipt_no(self) -> str:
        n = self.get_int_setting("receipt_counter", 0) + 1
        return f"R{n:06d}"

    def create_sale(
        self,
        cart,
        payment: str,
        tendered_cents: int,
        cashier: str,
        note: str = "",
        when: datetime | None = None,
    ) -> Sale:
        """Persist a completed sale, decrement stock and bump the receipt counter."""
        if not cart.lines:
            raise StoreError("CART IS EMPTY")
        totals = cart.totals(self.get_int_setting("tax_rate_bp", 825))
        payment = (payment or "CASH").strip().upper()
        tendered_cents = int(tendered_cents)
        if payment == "CASH" and tendered_cents < totals["total_cents"]:
            raise StoreError("TENDERED LESS THAN TOTAL")
        change_cents = max(tendered_cents - totals["total_cents"], 0)
        when = when or datetime.now()
        created_at = when.strftime("%Y-%m-%d %H:%M:%S")
        day = when.strftime("%Y-%m-%d")

        with self.conn:
            counter = self.get_int_setting("receipt_counter", 0) + 1
            receipt_no = f"R{counter:06d}"
            cur = self.conn.execute(
                "INSERT INTO sales(receipt_no, created_at, day, cashier, subtotal_cents, tax_cents, "
                "total_cents, tendered_cents, change_cents, payment, status, note) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    receipt_no, created_at, day, cashier,
                    totals["subtotal_cents"], totals["tax_cents"], totals["total_cents"],
                    tendered_cents, change_cents, payment, "COMPLETED", note,
                ),
            )
            sale_id = int(cur.lastrowid)
            for line in cart.lines:
                self.conn.execute(
                    "INSERT INTO sale_items(sale_id, sku, name, qty, unit_price_cents, "
                    "line_total_cents, taxable) VALUES(?,?,?,?,?,?,?)",
                    (
                        sale_id, line.sku, line.name, line.qty,
                        line.unit_price_cents, line.line_total_cents, int(line.taxable),
                    ),
                )
                self.conn.execute(
                    "UPDATE products SET stock = stock - ? WHERE sku = ?", (line.qty, line.sku)
                )
            self.conn.execute(
                "INSERT INTO settings(key, value) VALUES('receipt_counter', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(counter),),
            )
        return self.get_sale(sale_id)  # type: ignore[return-value]

    def get_sale(self, sale_id: int) -> Sale | None:
        row = self.conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not row:
            return None
        items = [
            SaleItem(
                sku=r["sku"], name=r["name"], qty=r["qty"],
                unit_price_cents=r["unit_price_cents"],
                line_total_cents=r["line_total_cents"], taxable=bool(r["taxable"]),
            )
            for r in self.conn.execute(
                "SELECT * FROM sale_items WHERE sale_id = ? ORDER BY id", (sale_id,)
            )
        ]
        return Sale(
            id=row["id"], receipt_no=row["receipt_no"], created_at=row["created_at"],
            day=row["day"], cashier=row["cashier"], subtotal_cents=row["subtotal_cents"],
            tax_cents=row["tax_cents"], total_cents=row["total_cents"],
            tendered_cents=row["tendered_cents"], change_cents=row["change_cents"],
            payment=row["payment"], status=row["status"], note=row["note"], items=items,
        )

    def list_sales(self, day: str | None = None, limit: int = 100) -> list[Sale]:
        if day:
            rows = self.conn.execute(
                "SELECT * FROM sales WHERE day = ? ORDER BY id DESC LIMIT ?", (day, limit)
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM sales ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_sale(r) for r in rows]

    @staticmethod
    def _row_to_sale(row: sqlite3.Row) -> Sale:
        return Sale(
            id=row["id"], receipt_no=row["receipt_no"], created_at=row["created_at"],
            day=row["day"], cashier=row["cashier"], subtotal_cents=row["subtotal_cents"],
            tax_cents=row["tax_cents"], total_cents=row["total_cents"],
            tendered_cents=row["tendered_cents"], change_cents=row["change_cents"],
            payment=row["payment"], status=row["status"], note=row["note"],
        )

    def void_sale(self, sale_id: int) -> None:
        sale = self.get_sale(sale_id)
        if sale is None:
            raise StoreError("SALE NOT FOUND")
        if sale.is_void:
            raise StoreError("SALE ALREADY VOIDED")
        with self.conn:
            self.conn.execute("UPDATE sales SET status = 'VOID' WHERE id = ?", (sale_id,))
            for item in sale.items:
                self.conn.execute(
                    "UPDATE products SET stock = stock + ? WHERE sku = ?", (item.qty, item.sku)
                )

    # -- reporting ---------------------------------------------------------- #
    def day_summary(self, day: str | None = None) -> dict:
        day = day or date.today().isoformat()
        row = self.conn.execute(
            "SELECT COUNT(*) AS tickets, COALESCE(SUM(subtotal_cents),0) AS subtotal, "
            "COALESCE(SUM(tax_cents),0) AS tax, COALESCE(SUM(total_cents),0) AS total, "
            "COALESCE(SUM(tendered_cents),0) AS tendered, COALESCE(SUM(change_cents),0) AS change, "
            "MIN(created_at) AS first_sale, MAX(created_at) AS last_sale "
            "FROM sales WHERE day = ? AND status = 'COMPLETED'",
            (day,),
        ).fetchone()
        voided = self.conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(total_cents),0) AS total FROM sales "
            "WHERE day = ? AND status = 'VOID'",
            (day,),
        ).fetchone()
        tickets = row["tickets"] or 0
        return {
            "day": day,
            "tickets": tickets,
            "subtotal_cents": row["subtotal"],
            "tax_cents": row["tax"],
            "total_cents": row["total"],
            "tendered_cents": row["tendered"],
            "change_cents": row["change"],
            "avg_ticket_cents": (row["total"] // tickets) if tickets else 0,
            "first_sale": row["first_sale"],
            "last_sale": row["last_sale"],
            "void_count": voided["n"],
            "void_total_cents": voided["total"],
        }

    def payment_mix(self, day: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT payment, COUNT(*) AS n, COALESCE(SUM(total_cents),0) AS total FROM sales "
            "WHERE day = ? AND status = 'COMPLETED' GROUP BY payment ORDER BY total DESC",
            (day,),
        ).fetchall()
        return [
            {"payment": r["payment"], "count": r["n"], "total_cents": r["total"]} for r in rows
        ]

    def top_items(self, day: str, limit: int = 10) -> list[dict]:
        rows = self.conn.execute(
            "SELECT si.sku AS sku, si.name AS name, SUM(si.qty) AS qty, "
            "SUM(si.line_total_cents) AS total FROM sale_items si "
            "JOIN sales s ON s.id = si.sale_id "
            "WHERE s.day = ? AND s.status = 'COMPLETED' "
            "GROUP BY si.sku, si.name ORDER BY qty DESC, total DESC LIMIT ?",
            (day, limit),
        ).fetchall()
        return [
            {"sku": r["sku"], "name": r["name"], "qty": r["qty"], "total_cents": r["total"]}
            for r in rows
        ]

    def hourly(self, day: str) -> list[tuple[int, int, int]]:
        """(hour, ticket_count, total_cents) for each hour with sales."""
        rows = self.conn.execute(
            "SELECT CAST(substr(created_at, 12, 2) AS INTEGER) AS h, COUNT(*) AS n, "
            "COALESCE(SUM(total_cents),0) AS total FROM sales "
            "WHERE day = ? AND status = 'COMPLETED' GROUP BY h ORDER BY h",
            (day,),
        ).fetchall()
        return [(r["h"], r["n"], r["total"]) for r in rows]

    def range_summary(self, start_day: str, end_day: str) -> dict:
        row = self.conn.execute(
            "SELECT COUNT(*) AS tickets, COALESCE(SUM(subtotal_cents),0) AS subtotal, "
            "COALESCE(SUM(tax_cents),0) AS tax, COALESCE(SUM(total_cents),0) AS total "
            "FROM sales WHERE day BETWEEN ? AND ? AND status = 'COMPLETED'",
            (start_day, end_day),
        ).fetchone()
        tickets = row["tickets"] or 0
        return {
            "start": start_day, "end": end_day, "tickets": tickets,
            "subtotal_cents": row["subtotal"], "tax_cents": row["tax"],
            "total_cents": row["total"],
            "avg_ticket_cents": (row["total"] // tickets) if tickets else 0,
        }

    def sales_by_day(self, start_day: str, end_day: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT day, COUNT(*) AS tickets, COALESCE(SUM(total_cents),0) AS total "
            "FROM sales WHERE day BETWEEN ? AND ? AND status = 'COMPLETED' "
            "GROUP BY day ORDER BY day",
            (start_day, end_day),
        ).fetchall()
        return [
            {"day": r["day"], "tickets": r["tickets"], "total_cents": r["total"]} for r in rows
        ]

    # -- demo data ---------------------------------------------------------- #
    def seed_demo_data(self) -> None:
        if self.conn.execute("SELECT COUNT(*) c FROM products").fetchone()["c"]:
            return
        demo: Sequence[tuple[str, str, str, str, int, bool, int]] = [
            ("1001", "0012345678905", "MILK 1L WHOLE", "DAIRY", 349, True, 48),
            ("1002", "0012345678912", "BREAD WHITE LOAF", "BAKERY", 249, True, 30),
            ("1003", "0012345678929", "EGGS 12CT LARGE", "DAIRY", 429, True, 24),
            ("1004", "0012345678936", "BUTTER 250G", "DAIRY", 399, True, 18),
            ("1005", "0012345678943", "CHEDDAR CHEESE 200G", "DAIRY", 549, True, 15),
            ("1006", "0012345678950", "BANANAS 1KG", "PRODUCE", 129, False, 60),
            ("1007", "0012345678967", "APPLES GALA 1KG", "PRODUCE", 299, False, 40),
            ("1008", "0012345678974", "TOMATOES 500G", "PRODUCE", 219, False, 25),
            ("1009", "0012345678981", "POTATOES 2KG", "PRODUCE", 349, False, 22),
            ("1010", "0012345678998", "COFFEE GROUND 250G", "GROCERY", 699, True, 20),
            ("1011", "0012345679001", "TEA BAGS 80CT", "GROCERY", 449, True, 26),
            ("1012", "0012345679018", "SUGAR 1KG", "GROCERY", 199, True, 35),
            ("1013", "0012345679025", "FLOUR PLAIN 1KG", "GROCERY", 179, True, 30),
            ("1014", "0012345679032", "PASTA SPAGHETTI 500G", "GROCERY", 149, True, 44),
            ("1015", "0012345679049", "TOMATO SAUCE 400G", "GROCERY", 189, True, 38),
            ("1016", "0012345679056", "OLIVE OIL 500ML", "GROCERY", 899, True, 12),
            ("1017", "0012345679063", "CEREAL CORN FLAKES 500G", "GROCERY", 479, True, 16),
            ("1018", "0012345679070", "ORANGE JUICE 1L", "BEVERAGES", 329, True, 28),
            ("1019", "0012345679087", "COLA 2L", "BEVERAGES", 249, True, 50),
            ("1020", "0012345679094", "SPARKLING WATER 1L", "BEVERAGES", 129, True, 55),
            ("1021", "0012345679100", "POTATO CHIPS 150G", "SNACKS", 299, True, 42),
            ("1022", "0012345679117", "CHOCOLATE BAR 100G", "SNACKS", 199, True, 60),
            ("1023", "0012345679124", "COOKIES 200G", "SNACKS", 259, True, 33),
            ("1024", "0012345679131", "DISH SOAP 500ML", "HOUSEHOLD", 349, True, 20),
            ("1025", "0012345679148", "PAPER TOWELS 2PK", "HOUSEHOLD", 399, True, 18),
            ("1026", "0012345679155", "TOILET ROLL 4PK", "HOUSEHOLD", 549, True, 22),
            ("1027", "0012345679162", "BATTERIES AA 4PK", "HOUSEHOLD", 599, True, 14),
            ("1028", "0012345679179", "NEWSPAPER DAILY", "OTHER", 150, False, 99),
        ]
        for sku, barcode, name, dept, price, taxable, stock in demo:
            self.add_product(
                sku, name, price, barcode=barcode, dept=dept, taxable=taxable, stock=stock
            )
