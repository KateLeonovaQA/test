"""Report builders.  Each function returns plain text lines that the UI prints
verbatim, which keeps the screens dumb and the numbers testable."""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from pathlib import Path

from .money import fmt_money, fmt_plain, pct

W = 62


def _rule(ch: str = "-") -> str:
    return ch * W


def _row(left: str, right: str, width: int = W) -> str:
    space = max(width - len(left) - len(right), 1)
    return f"{left}{' ' * space}{right}"


def _center(text: str, width: int = W) -> str:
    return text[:width].center(width).rstrip()


def _header(store, title: str, subtitle: str = "") -> list[str]:
    lines = [
        _rule("="),
        _center(store.get_setting("store_name", "GREENPOS").upper()),
        _center(title),
    ]
    if subtitle:
        lines.append(_center(subtitle))
    lines.append(_rule("="))
    return lines


def x_report(store, day: str | None = None) -> list[str]:
    """Mid-day / end-of-day snapshot.  Read-only, does not reset anything."""
    day = day or date.today().isoformat()
    s = store.day_summary(day)
    cur = store.get_setting("currency", "$")
    lines = _header(store, "X REPORT - SALES SNAPSHOT", f"BUSINESS DAY {day}")
    lines.append(_row("TICKETS", str(s["tickets"])))
    lines.append(_row("ITEMS SOLD", str(sum(i.qty for i in _all_items(store, day)))))
    lines.append(_row("GROSS SALES", fmt_money(s["subtotal_cents"], cur)))
    lines.append(_row("TAX COLLECTED", fmt_money(s["tax_cents"], cur)))
    lines.append(_row("TOTAL TAKINGS", fmt_money(s["total_cents"], cur)))
    lines.append(_row("AVERAGE TICKET", fmt_money(s["avg_ticket_cents"], cur)))
    lines.append(_rule())
    lines.append("PAYMENT MIX")
    mix = store.payment_mix(day)
    if not mix:
        lines.append("  (NO SALES)")
    for row in mix:
        lines.append(
            _row(f"  {row['payment']:<10} {row['count']:>4} TICKETS", fmt_money(row["total_cents"], cur))
        )
    lines.append(_rule())
    lines.append(_row("VOIDED TICKETS", f"{s['void_count']}  {fmt_money(s['void_total_cents'], cur)}"))
    lines.append(_row("FIRST SALE", (s["first_sale"] or "--:--:--")[11:19]))
    lines.append(_row("LAST SALE", (s["last_sale"] or "--:--:--")[11:19]))
    lines.append(_rule("="))
    lines.append(_center(f"PRINTED {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"))
    return lines


def z_report(store, day: str | None = None) -> list[str]:
    """End-of-day close: same numbers as X plus the sales list and a signature block."""
    day = day or date.today().isoformat()
    lines = _header(store, "Z REPORT - END OF DAY CLOSE", f"BUSINESS DAY {day}")
    lines.extend(x_report(store, day)[5:-2])
    lines.append(_rule())
    lines.append("TICKET LOG")
    sales = store.list_sales(day=day, limit=500)
    if not sales:
        lines.append("  (NO SALES)")
    for sale in sorted(sales, key=lambda s: s.id):
        flag = "VOID" if sale.is_void else sale.payment[:4]
        lines.append(
            _row(
                f"  {sale.receipt_no} {sale.created_at[11:16]} {sale.cashier[:10]:<10} {flag:<5}",
                fmt_plain(sale.total_cents),
            )
        )
    lines.append(_rule("="))
    lines.append("")
    lines.append("CASHIER: ______________________   MANAGER: ______________________")
    lines.append("")
    lines.append(_center("*** END OF DAY ***"))
    return lines


def sales_list(store, day: str | None = None, limit: int = 200) -> list[str]:
    day = day or date.today().isoformat()
    cur = store.get_setting("currency", "$")
    lines = _header(store, "SALES JOURNAL", f"BUSINESS DAY {day}")
    lines.append(f"{'RECEIPT':<9}{'TIME':<9}{'CASHIER':<10}{'PAY':<7}{'STATUS':<10}{'TOTAL':>10}")
    lines.append(_rule())
    sales = store.list_sales(day=day, limit=limit)
    if not sales:
        lines.append("  (NO SALES FOR THIS DAY)")
    for sale in sales:
        lines.append(
            f"{sale.receipt_no:<9}{sale.created_at[11:16]:<9}{sale.cashier[:9]:<10}"
            f"{sale.payment[:6]:<7}{sale.status:<10}{fmt_plain(sale.total_cents):>10}"
        )
    lines.append(_rule())
    s = store.day_summary(day)
    lines.append(_row(f"TOTAL {s['tickets']} TICKETS", fmt_money(s["total_cents"], cur)))
    return lines


def top_items_report(store, day: str | None = None, limit: int = 15) -> list[str]:
    day = day or date.today().isoformat()
    cur = store.get_setting("currency", "$")
    lines = _header(store, "TOP SELLING ITEMS", f"BUSINESS DAY {day}")
    lines.append(f"{'#':<3}{'SKU':<8}{'DESCRIPTION':<28}{'QTY':>6}{'SALES':>12}")
    lines.append(_rule())
    items = store.top_items(day, limit=limit)
    if not items:
        lines.append("  (NO SALES FOR THIS DAY)")
    for i, item in enumerate(items, 1):
        lines.append(
            f"{i:<3}{item['sku']:<8}{item['name'][:27]:<28}{item['qty']:>6}"
            f"{fmt_money(item['total_cents'], cur):>12}"
        )
    lines.append(_rule())
    return lines


def hourly_report(store, day: str | None = None) -> list[str]:
    day = day or date.today().isoformat()
    cur = store.get_setting("currency", "$")
    lines = _header(store, "HOURLY SALES", f"BUSINESS DAY {day}")
    rows = store.hourly(day)
    if not rows:
        lines.append("  (NO SALES FOR THIS DAY)")
        return lines
    peak = max(r[2] for r in rows) or 1
    for hour, count, total in rows:
        bar = "#" * max(int(total / peak * 30), 1)
        lines.append(f"{hour:02d}:00  {count:>3} T  {fmt_money(total, cur):>10}  {bar}")
    lines.append(_rule())
    return lines


def range_report(store, start: str, end: str) -> list[str]:
    cur = store.get_setting("currency", "$")
    lines = _header(store, "SALES BY DAY", f"{start} TO {end}")
    lines.append(f"{'DATE':<14}{'TICKETS':>10}{'SALES':>16}")
    lines.append(_rule())
    rows = store.sales_by_day(start, end)
    if not rows:
        lines.append("  (NO SALES IN RANGE)")
    for row in rows:
        lines.append(f"{row['day']:<14}{row['tickets']:>10}{fmt_money(row['total_cents'], cur):>16}")
    lines.append(_rule())
    summary = store.range_summary(start, end)
    lines.append(_row(f"TOTAL {summary['tickets']} TICKETS", fmt_money(summary["total_cents"], cur)))
    lines.append(_row("AVERAGE TICKET", fmt_money(summary["avg_ticket_cents"], cur)))
    lines.append(_row("TAX COLLECTED", fmt_money(summary["tax_cents"], cur)))
    return lines


def _all_items(store, day: str) -> list:
    out = []
    for sale in store.list_sales(day=day, limit=1000):
        if sale.is_void:
            continue
        # list_sales() returns the sale header only - pull the lines separately.
        full = store.get_sale(sale.id)
        if full is not None:
            out.extend(full.items)
    return out


def export_sales_csv(store, day: str, out_dir: str | Path) -> Path:
    """Write one row per sale line for the given day.  Returns the file path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"sales-{day}.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "receipt_no", "datetime", "cashier", "payment", "status",
            "sku", "description", "qty", "unit_price", "line_total", "taxable",
            "sale_subtotal", "sale_tax", "sale_total",
        ])
        for sale in sorted(store.list_sales(day=day, limit=1000), key=lambda s: s.id):
            full = store.get_sale(sale.id)
            for item in full.items:
                writer.writerow([
                    sale.receipt_no, sale.created_at, sale.cashier, sale.payment, sale.status,
                    item.sku, item.name, item.qty,
                    fmt_plain(item.unit_price_cents), fmt_plain(item.line_total_cents),
                    int(item.taxable),
                    fmt_plain(sale.subtotal_cents), fmt_plain(sale.tax_cents),
                    fmt_plain(sale.total_cents),
                ])
    return path


def export_products_csv(store, out_dir: str | Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"products-{date.today().isoformat()}.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["sku", "barcode", "description", "dept", "price", "taxable", "stock", "active"])
        for p in store.list_products(include_inactive=True):
            writer.writerow([
                p.sku, p.barcode, p.name, p.dept, fmt_plain(p.price_cents),
                int(p.taxable), p.stock, int(p.active),
            ])
    return path


def last_n_days(n: int = 7, end: date | None = None) -> tuple[str, str]:
    end = end or date.today()
    start = end - timedelta(days=n - 1)
    return start.isoformat(), end.isoformat()


def tax_rate_label(store) -> str:
    return pct(store.get_int_setting("tax_rate_bp", 825))
