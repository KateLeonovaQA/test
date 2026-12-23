from decimal import Decimal

import pytest

from greenpos.app import PosApp
from greenpos.core import Cart, parse_entry, parse_money, tax_for


def test_money_and_entry():
    assert parse_money("12.5") == 1250
    assert parse_money(".99") == 99
    for bad in ("", ".", "-1", "1.234", "abc", "5012345678900"):
        with pytest.raises(ValueError):
            parse_money(bad)
    assert parse_entry("3*ABC") == (3, "ABC")
    with pytest.raises(ValueError):
        parse_entry("0*ABC")


def test_tax():
    assert tax_for(1200, Decimal("20"), True) == (1000, 200, 1200)
    assert tax_for(999, Decimal("8.25"), False) == (999, 82, 1081)


def test_cart_merges_scans():
    cart = Cart()
    cart.add("1", "Tea", 250)
    cart.add("1", "Tea", 250, 2)
    assert len(cart.lines) == 1 and cart.subtotal == 750


async def type_text(pilot, text):
    await pilot.press(*text, "enter")
    await pilot.pause()


async def test_cash_and_card_sales(tmp_path):
    app = PosApp(tmp_path)
    app.store.save_product("5012345678900", "Cat Food", 250)
    async with app.run_test(size=(100, 35)) as pilot:
        await type_text(pilot, "5012345678900")
        await type_text(pilot, "5012345678900")
        assert app.cart.subtotal == 500

        await pilot.press("f1")
        await type_text(pilot, "4")  # not enough
        await pilot.press("escape", "f1")
        await type_text(pilot, "5012345678900")  # stray scan is not cash
        assert app.store.day_summary(today(app))["count"] == 0
        await pilot.press("escape", "f1")
        await type_text(pilot, "10")
        await pilot.press("enter")  # close receipt
        assert not app.cart.lines

        await type_text(pilot, "5012345678900")
        await pilot.press("f2")
        await type_text(pilot, "y")
        await pilot.press("enter")

        summary = app.store.day_summary(today(app))
        assert (summary["count"], summary["cash"], summary["card"]) == (2, 500, 250)
        assert "5.00" in (tmp_path / "receipts" / "000001.txt").read_text(encoding="utf-8")


async def test_screens_and_product_entry(tmp_path):
    app = PosApp(tmp_path)
    async with app.run_test(size=(80, 25)) as pilot:
        await pilot.press("f5", "f2")
        await type_text(pilot, "123")
        await type_text(pilot, "Dog Treats")
        await type_text(pilot, "3.20")
        assert app.store.product("123")["price"] == 320
        await pilot.press("escape", "f6")
        await pilot.press("f2", "escape", "f7", "escape")
        await type_text(pilot, "2*123")
        assert app.cart.subtotal == 640
        await pilot.press("f3", "5", "enter")
        assert app.cart.lines[0].qty == 5
        await pilot.press("f4")
        assert not app.cart.lines


def today(app):
    from datetime import date

    return date.today().isoformat()
