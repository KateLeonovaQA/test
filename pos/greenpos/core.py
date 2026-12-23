"""Money, cart and receipt logic. All amounts are integer cents."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

MAX_QTY = 999
MAX_PRICE = 99_999_999
# Largest change allowed; stops a scanned barcode being taken as cash.
MAX_CHANGE = 100_000


def parse_money(text: str) -> int:
    """'12.50' -> 1250. Raises ValueError for anything else."""
    match = re.fullmatch(r"(\d{0,7})(?:\.(\d{0,2}))?", text.strip())
    if not match or not (match[1] or match[2]):
        raise ValueError("Enter an amount such as 12.50")
    return int(match[1] or 0) * 100 + int((match[2] or "").ljust(2, "0"))


def money(cents: int, symbol: str = "") -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}{symbol}{abs(cents) // 100:,}.{abs(cents) % 100:02d}"


def parse_entry(text: str) -> tuple[int, str]:
    """'3*5012345' -> (3, '5012345'); a bare code means quantity 1."""
    text = text.strip()
    qty, code = 1, text
    if "*" in text:
        head, code = (part.strip() for part in text.split("*", 1))
        if not head.isdecimal() or not 1 <= int(head) <= MAX_QTY:
            raise ValueError(f"Quantity must be 1 to {MAX_QTY}")
        qty = int(head)
    if not code:
        raise ValueError("Missing item code")
    return qty, code


def tax_for(total_of_prices: int, rate: Decimal, inclusive: bool) -> tuple[int, int, int]:
    """Return (net, tax, total) for the sum of the line prices."""
    base = Decimal(total_of_prices)
    if inclusive:
        tax = base * rate / (100 + rate)
    else:
        tax = base * rate / 100
    tax = int(tax.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    if inclusive:
        return total_of_prices - tax, tax, total_of_prices
    return total_of_prices, tax, total_of_prices + tax


@dataclass
class Line:
    code: str
    name: str
    price: int
    qty: int

    @property
    def amount(self) -> int:
        return self.price * self.qty


class Cart:
    def __init__(self) -> None:
        self.lines: list[Line] = []

    def add(self, code: str, name: str, price: int, qty: int = 1) -> int:
        """Add an item, merging repeat scans. Returns the line index."""
        for index, line in enumerate(self.lines):
            if line.code == code and line.price == price:
                self.set_qty(index, line.qty + qty)
                return index
        self.lines.append(Line(code, name, price, 0))
        self.set_qty(len(self.lines) - 1, qty)
        return len(self.lines) - 1

    def set_qty(self, index: int, qty: int) -> None:
        if not 0 <= qty <= MAX_QTY:
            raise ValueError(f"Quantity must be 0 to {MAX_QTY}")
        if qty == 0:
            del self.lines[index]
        else:
            self.lines[index].qty = qty

    @property
    def subtotal(self) -> int:
        return sum(line.amount for line in self.lines)


def change_due(total: int, tendered: int) -> int:
    if tendered < total:
        raise ValueError(f"Short by {money(total - tendered)}")
    if tendered - total > MAX_CHANGE:
        raise ValueError("Amount too large - check and re-enter")
    return tendered - total


WIDTH = 40


def _row(left: str, right: str) -> str:
    return f"{left[: WIDTH - len(right) - 1]:<{WIDTH - len(right)}}{right}"


def receipt_text(sale: dict, lines: list[Line], shop: str, symbol: str) -> str:
    out = [shop.center(WIDTH).rstrip(), f"Receipt #{sale['id']}   {sale['created']}", "-" * WIDTH]
    for line in lines:
        out.append(line.name[:WIDTH])
        out.append(_row(f"  {line.qty} x {money(line.price, symbol)}", money(line.amount, symbol)))
    out.append("-" * WIDTH)
    out.append(_row("Net", money(sale["net"], symbol)))
    out.append(_row(f"Tax {sale['tax_rate']}%", money(sale["tax"], symbol)))
    out.append(_row("TOTAL", money(sale["total"], symbol)))
    out.append(_row(sale["method"].upper(), money(sale["tendered"], symbol)))
    out.append(_row("Change", money(sale["change"], symbol)))
    out += ["", "Thank you!".center(WIDTH).rstrip()]
    return "\n".join(out) + "\n"
