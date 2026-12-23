"""The shopping cart / pricing engine.  Pure logic, no UI, no database."""

from __future__ import annotations

from dataclasses import dataclass

from .money import tax_for


@dataclass
class CartLine:
    sku: str
    name: str
    unit_price_cents: int
    qty: int
    taxable: bool = True

    @property
    def line_total_cents(self) -> int:
        return self.unit_price_cents * self.qty

    def tax_cents(self, rate_bp: int) -> int:
        return tax_for(self.line_total_cents, rate_bp) if self.taxable else 0


class Cart:
    """An ordered list of lines.  Adding the same SKU twice merges the lines."""

    def __init__(self) -> None:
        self.lines: list[CartLine] = []

    # -- mutation ----------------------------------------------------------- #
    def add_product(self, product, qty: int = 1) -> CartLine:
        return self.add_line(
            product.sku, product.name, product.price_cents, qty, bool(product.taxable)
        )

    def add_line(
        self, sku: str, name: str, unit_price_cents: int, qty: int = 1, taxable: bool = True
    ) -> CartLine:
        qty = int(qty)
        if qty <= 0:
            raise ValueError("QTY MUST BE POSITIVE")
        for line in self.lines:
            if line.sku == sku and line.unit_price_cents == unit_price_cents:
                line.qty += qty
                return line
        line = CartLine(sku, name, int(unit_price_cents), qty, bool(taxable))
        self.lines.append(line)
        return line

    def set_qty(self, index: int, qty: int) -> None:
        qty = int(qty)
        if not 0 <= index < len(self.lines):
            raise IndexError("NO SUCH LINE")
        if qty <= 0:
            self.remove(index)
            return
        self.lines[index].qty = qty

    def remove(self, index: int) -> CartLine:
        if not 0 <= index < len(self.lines):
            raise IndexError("NO SUCH LINE")
        return self.lines.pop(index)

    def clear(self) -> None:
        self.lines.clear()

    # -- queries ------------------------------------------------------------ #
    @property
    def is_empty(self) -> bool:
        return not self.lines

    @property
    def item_count(self) -> int:
        """Total units in the cart (sum of quantities)."""
        return sum(line.qty for line in self.lines)

    def totals(self, rate_bp: int) -> dict[str, int]:
        subtotal = sum(line.line_total_cents for line in self.lines)
        taxable_subtotal = sum(line.line_total_cents for line in self.lines if line.taxable)
        tax = sum(line.tax_cents(rate_bp) for line in self.lines)
        return {
            "subtotal_cents": subtotal,
            "taxable_subtotal_cents": taxable_subtotal,
            "nontaxable_subtotal_cents": subtotal - taxable_subtotal,
            "tax_cents": tax,
            "total_cents": subtotal + tax,
        }
