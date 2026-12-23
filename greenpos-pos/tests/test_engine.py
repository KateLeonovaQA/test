"""Headless tests for the GREENPOS engine (no curses, no terminal)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from greenpos import receipt as receipt_mod  # noqa: E402
from greenpos import reports  # noqa: E402
from greenpos.cart import Cart  # noqa: E402
from greenpos.db import Store, StoreError  # noqa: E402
from greenpos.money import fmt_money, parse_money, tax_for  # noqa: E402


class MoneyTests(unittest.TestCase):
    def test_parse_plain(self):
        self.assertEqual(parse_money("12"), 1200)
        self.assertEqual(parse_money("12.5"), 1250)
        self.assertEqual(parse_money("12.50"), 1250)
        self.assertEqual(parse_money("0.99"), 99)

    def test_parse_decorated(self):
        self.assertEqual(parse_money("$1,234.56"), 123456)
        self.assertEqual(parse_money(" 3.49 "), 349)
        self.assertEqual(parse_money("12,50"), 1250)  # european decimal comma

    def test_parse_rounding(self):
        self.assertEqual(parse_money("1.005"), 101)
        self.assertEqual(parse_money("1.004"), 100)

    def test_parse_invalid(self):
        for bad in ("", "abc", "-5", "1.2.3", None, "12x"):
            self.assertIsNone(parse_money(bad), bad)

    def test_format(self):
        self.assertEqual(fmt_money(1234), "$12.34")
        self.assertEqual(fmt_money(123456789), "$1,234,567.89")
        self.assertEqual(fmt_money(-250), "-$2.50")
        self.assertEqual(fmt_money(500, "EUR "), "EUR 5.00")

    def test_tax_rounding(self):
        # 8.25% of $1.00 = 8.25c -> 8c ; of $2.00 = 16.5c -> 17c
        self.assertEqual(tax_for(100, 825), 8)
        self.assertEqual(tax_for(200, 825), 17)
        self.assertEqual(tax_for(1000, 0), 0)


class CartTests(unittest.TestCase):
    def setUp(self):
        self.cart = Cart()
        self.milk = type("P", (), {"sku": "1001", "name": "MILK", "price_cents": 349, "taxable": True})()
        self.banana = type("P", (), {"sku": "1006", "name": "BANANAS", "price_cents": 129, "taxable": False})()

    def test_add_and_merge(self):
        self.cart.add_product(self.milk, 2)
        self.cart.add_product(self.milk, 1)
        self.assertEqual(len(self.cart.lines), 1)
        self.assertEqual(self.cart.lines[0].qty, 3)
        self.assertEqual(self.cart.item_count, 3)

    def test_totals_mixed_tax(self):
        self.cart.add_product(self.milk, 2)     # 6.98 taxable
        self.cart.add_product(self.banana, 3)   # 3.87 non-taxable
        totals = self.cart.totals(825)
        self.assertEqual(totals["subtotal_cents"], 698 + 387)
        self.assertEqual(totals["taxable_subtotal_cents"], 698)
        self.assertEqual(totals["nontaxable_subtotal_cents"], 387)
        self.assertEqual(totals["tax_cents"], tax_for(698, 825))
        self.assertEqual(totals["total_cents"], totals["subtotal_cents"] + totals["tax_cents"])

    def test_set_qty_zero_removes(self):
        self.cart.add_product(self.milk, 1)
        self.cart.set_qty(0, 0)
        self.assertTrue(self.cart.is_empty)

    def test_remove_and_clear(self):
        self.cart.add_product(self.milk, 1)
        self.cart.add_product(self.banana, 1)
        removed = self.cart.remove(0)
        self.assertEqual(removed.sku, "1001")
        self.cart.clear()
        self.assertTrue(self.cart.is_empty)

    def test_negative_qty_rejected(self):
        with self.assertRaises(ValueError):
            self.cart.add_product(self.milk, -1)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "test.db"), seed=True)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_seed(self):
        products = self.store.list_products()
        self.assertGreaterEqual(len(products), 20)
        self.assertIsNotNone(self.store.find_product("1001"))
        self.assertIsNotNone(self.store.find_product("0012345678905"))  # by barcode
        self.assertIsNone(self.store.find_product("NOPE"))

    def test_default_users(self):
        self.assertEqual(self.store.authenticate("1234").role, "MANAGER")
        self.assertEqual(self.store.authenticate("1111").name, "ALICE")
        self.assertIsNone(self.store.authenticate("9999"))
        self.assertIsNone(self.store.authenticate(""))

    def test_add_duplicate_sku(self):
        with self.assertRaises(StoreError):
            self.store.add_product("1001", "DUPLICATE", 100)

    def test_update_and_soft_delete(self):
        p = self.store.find_product("1001")
        self.store.update_product(p.id, price_cents=399, name="MILK 1L NEW")
        p2 = self.store.get_product(p.id)
        self.assertEqual(p2.price_cents, 399)
        self.assertEqual(p2.name, "MILK 1L NEW")
        self.store.delete_product(p.id)
        self.assertIsNone(self.store.find_product("1001"))
        self.assertIsNotNone(self.store.get_product(p.id))  # history kept

    def _sell(self, sku="1001", qty=2, payment="CASH", tendered=1000, when=None):
        cart = Cart()
        cart.add_product(self.store.find_product(sku), qty)
        return self.store.create_sale(cart, payment, tendered, "ALICE", when=when)

    def test_sale_persists_and_decrements_stock(self):
        before = self.store.find_product("1001").stock
        sale = self._sell(qty=2)
        self.assertEqual(sale.receipt_no, "R000001")
        self.assertEqual(len(sale.items), 1)
        self.assertEqual(sale.items[0].qty, 2)
        self.assertEqual(sale.total_cents, 698 + tax_for(698, 825))
        self.assertEqual(sale.change_cents, 1000 - sale.total_cents)
        self.assertEqual(self.store.find_product("1001").stock, before - 2)

    def test_receipt_numbers_increment(self):
        self._sell()
        second = self._sell()
        self.assertEqual(second.receipt_no, "R000002")

    def test_cash_underpayment_rejected(self):
        cart = Cart()
        cart.add_product(self.store.find_product("1001"), 10)
        with self.assertRaises(StoreError):
            self.store.create_sale(cart, "CASH", 1, "ALICE")

    def test_empty_cart_rejected(self):
        with self.assertRaises(StoreError):
            self.store.create_sale(Cart(), "CASH", 0, "ALICE")

    def test_void_restores_stock_and_hides_from_totals(self):
        before = self.store.find_product("1001").stock
        sale = self._sell(qty=3, tendered=2000)
        self.store.void_sale(sale.id)
        self.assertEqual(self.store.find_product("1001").stock, before)
        summary = self.store.day_summary()
        self.assertEqual(summary["tickets"], 0)
        self.assertEqual(summary["total_cents"], 0)
        self.assertEqual(summary["void_count"], 1)
        with self.assertRaises(StoreError):
            self.store.void_sale(sale.id)

    def test_day_summary_and_mix(self):
        day = "2025-03-04"
        self._sell("1001", 2, "CASH", 2000, when=datetime(2025, 3, 4, 9, 15))
        self._sell("1006", 1, "CARD", 0, when=datetime(2025, 3, 4, 10, 5))
        self._sell("1001", 1, "CASH", 2000, when=datetime(2025, 3, 4, 10, 45))
        summary = self.store.day_summary(day)
        self.assertEqual(summary["tickets"], 3)
        mix = {m["payment"]: m for m in self.store.payment_mix(day)}
        self.assertEqual(mix["CASH"]["count"], 2)
        self.assertEqual(mix["CARD"]["count"], 1)
        self.assertEqual(summary["total_cents"], mix["CASH"]["total_cents"] + mix["CARD"]["total_cents"])
        top = self.store.top_items(day)
        self.assertEqual(top[0]["sku"], "1001")
        self.assertEqual(top[0]["qty"], 3)
        hours = self.store.hourly(day)
        self.assertEqual([h[0] for h in hours], [9, 10])
        self.assertEqual(self.store.day_summary("1999-01-01")["tickets"], 0)

    def test_range_summary(self):
        self._sell("1001", 1, "CASH", 2000, when=datetime(2025, 3, 4, 9, 0))
        self._sell("1001", 1, "CASH", 2000, when=datetime(2025, 3, 6, 9, 0))
        summary = self.store.range_summary("2025-03-01", "2025-03-31")
        self.assertEqual(summary["tickets"], 2)
        self.assertEqual(len(self.store.sales_by_day("2025-03-01", "2025-03-31")), 2)


class ReceiptAndReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "test.db"), seed=True)
        cart = Cart()
        cart.add_product(self.store.find_product("1001"), 2)
        cart.add_product(self.store.find_product("1006"), 3)
        self.sale = self.store.create_sale(cart, "CASH", 2000, "ALICE")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_receipt_layout(self):
        text = receipt_mod.format_receipt(self.sale, self.store.settings_dict())
        lines = text.split("\n")
        self.assertIn("ACME CORNER MARKET", text)
        self.assertIn(self.sale.receipt_no, text)
        self.assertIn("MILK 1L WHOLE", text)
        self.assertIn("CHANGE", text)
        self.assertIn("THANK YOU", text)
        for line in lines:
            self.assertLessEqual(len(line), receipt_mod.WIDTH, line)
        # total line carries the exact amount
        self.assertIn(f"{self.sale.total_cents / 100:.2f}", text)

    def test_receipt_saved_to_disk(self):
        text = receipt_mod.format_receipt(self.sale, self.store.settings_dict())
        path = receipt_mod.save_receipt(text, self.tmp.name, self.sale)
        self.assertTrue(path.exists())
        self.assertEqual(path.read_text(encoding="utf-8").strip(), text.strip())
        self.assertIn(self.sale.receipt_no, path.name)

    def test_reports_render(self):
        day = self.sale.day
        for builder in (reports.x_report, reports.z_report, reports.sales_list,
                        reports.top_items_report, reports.hourly_report):
            lines = builder(self.store, day)
            self.assertTrue(lines, builder.__name__)
            joined = "\n".join(lines)
            self.assertIn("ACME CORNER MARKET", joined)
        self.assertIn("R000001", "\n".join(reports.z_report(self.store, day)))

    def test_report_totals_include_item_quantities(self):
        day = self.sale.day
        x = "\n".join(reports.x_report(self.store, day))
        # 2 x MILK + 3 x BANANAS
        self.assertRegex(x, r"ITEMS SOLD\s+5\b")
        self.assertIn("TOTAL TAKINGS", x)
        self.assertIn("TICKETS", x)
        self.assertRegex(x, r"TICKETS\s+1\b")

    def test_csv_export(self):
        path = reports.export_sales_csv(self.store, self.sale.day, self.tmp.name)
        content = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(content), 3)  # header + 2 lines
        self.assertIn("MILK 1L WHOLE", content[1])
        self.assertIn("BANANAS 1KG", content[2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
