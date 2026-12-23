"""Receipt rendering, saving and (optionally) printing.

Receipts are plain 40-column text - exactly what a 1980s dot-matrix till
would spit out - so they can be shown on screen, saved to disk, opened in
Notepad or sent to a real printer without any formatting loss.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .money import fmt_plain, fmt_qty

WIDTH = 40
RULE = "-" * WIDTH
DOUBLE_RULE = "=" * WIDTH


def _center(text: str, width: int = WIDTH) -> str:
    return text[:width].center(width).rstrip()


def _row(left: str, right: str, width: int = WIDTH) -> str:
    space = max(width - len(left) - len(right), 1)
    return f"{left}{' ' * space}{right}"


def format_receipt(sale, settings: dict[str, str], width: int = WIDTH) -> str:
    """Render a Sale as a fixed-width text receipt."""
    store = (settings.get("store_name") or "GREENPOS").upper()
    address = (settings.get("store_address") or "").upper()
    city = (settings.get("store_city") or "").upper()
    phone = (settings.get("store_phone") or "").upper()
    footer = (settings.get("receipt_footer") or "THANK YOU").upper()
    currency = settings.get("currency", "$")
    tax_bp = int(settings.get("tax_rate_bp", "825") or 0)
    register = (settings.get("register_name") or "REG 01").upper()

    out: list[str] = []
    out.append(_center(store, width))
    if address:
        out.append(_center(address, width))
    if city:
        out.append(_center(city, width))
    if phone:
        out.append(_center(phone, width))
    out.append(DOUBLE_RULE[:width])

    out.append(_row("RECEIPT " + sale.receipt_no, sale.created_at[11:16], width))
    out.append(_row("DATE " + sale.created_at[:10], register, width))
    out.append(_row("CASHIER " + sale.cashier, "", width))
    out.append(RULE[:width])

    name_w = width - 21  # qty(3) + sp + name + sp + price(7) + sp + amount(8)
    out.append(f"{'QTY':>3} {'DESCRIPTION':<{name_w}} {'PRICE':>7} {'AMOUNT':>8}")
    out.append(RULE[:width])
    for item in sale.items:
        out.append(
            f"{fmt_qty(item.qty):>3} {item.name[:name_w]:<{name_w}} "
            f"{fmt_plain(item.unit_price_cents):>7} {fmt_plain(item.line_total_cents):>8}"
        )
        if item.qty > 1:
            out.append(f"    @ {fmt_plain(item.unit_price_cents)} EACH")
    out.append(RULE[:width])

    out.append(_row(f"ITEMS SOLD: {sum(i.qty for i in sale.items)}", "", width))
    out.append(_row("SUBTOTAL", fmt_plain(sale.subtotal_cents), width))
    out.append(_row(f"TAX {tax_bp / 100:.2f}%", fmt_plain(sale.tax_cents), width))
    out.append(_row("TOTAL " + currency, fmt_plain(sale.total_cents), width))
    out.append(RULE[:width])
    out.append(_row(sale.payment, fmt_plain(sale.tendered_cents), width))
    if sale.payment == "CASH":
        out.append(_row("CHANGE", fmt_plain(sale.change_cents), width))
    out.append(DOUBLE_RULE[:width])
    out.append("")
    out.append(_center(footer, width))
    out.append(_center("*** CUSTOMER COPY ***", width))
    out.append("")
    out.append(_center(sale.receipt_no, width))
    return "\n".join(out)


def receipt_dir(base_dir: str | os.PathLike[str], sale) -> Path:
    return Path(base_dir) / "receipts" / sale.day


def save_receipt(text: str, base_dir: str | os.PathLike[str], sale) -> Path:
    """Write the receipt to <base>/receipts/<YYYY-MM-DD>/<RECEIPT_NO>.txt"""
    folder = receipt_dir(base_dir, sale)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sale.receipt_no}.txt"
    path.write_text(text + "\n", encoding="utf-8")
    return path


def print_receipt(path: str | os.PathLike[str]) -> tuple[bool, str]:
    """Send a saved receipt to the default printer.

    On Windows the file is handed to the shell's "print" verb, which opens
    Notepad's print handler and uses whatever printer is set as default.
    Elsewhere we try `lp`/`lpr`.  Returns (ok, message).
    """
    p = Path(path)
    if not p.exists():
        return False, "RECEIPT FILE NOT FOUND"
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(p), "print")  # type: ignore[attr-defined]
            return True, "SENT TO DEFAULT PRINTER"
        for cmd in (["lp", str(p)], ["lpr", str(p)]):
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=15)
                return True, "SENT TO DEFAULT PRINTER"
            except FileNotFoundError:
                continue
            except subprocess.CalledProcessError:
                return False, "PRINTER ERROR"
        return False, "NO PRINT COMMAND FOUND"
    except OSError as exc:
        return False, f"PRINT FAILED: {exc.__class__.__name__}"


def open_in_notepad(path: str | os.PathLike[str]) -> bool:
    """Open a text file in the OS default editor (handy for viewing receipts)."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
            return True
        return False
    except OSError:
        return False


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
