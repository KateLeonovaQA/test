"""Money helpers.

Every monetary amount in GREENPOS is stored as an integer number of cents.
Floats are never used for money, which keeps totals exact and reproducible.
"""

from __future__ import annotations

import re

MAX_CENTS = 99_999_999_99  # $999,999,999.99 - sanity ceiling for a single value


def parse_money(text: str) -> int | None:
    """Parse a human typed amount into cents.

    Accepts "12", "12.5", "12.50", "$1,234.56", "1 234,56" (comma decimal).
    Returns None when the text is not a valid non-negative amount.
    """
    if text is None:
        return None
    s = str(text).strip()
    if not s or s.startswith("-"):
        return None
    s = s.replace(" ", "").replace("$", "").replace("\u20ac", "").replace("\u00a3", "")
    if not s:
        return None
    if _looks_like_thousands(s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d*)?|\.\d+", s):
        return None
    if "." in s:
        whole, frac_raw = s.split(".", 1)
        frac = (frac_raw + "00")[:2]
        cents = int(whole or "0") * 100 + int(frac)
        if len(frac_raw) > 2 and frac_raw[2] >= "5":
            cents += 1
    else:
        cents = int(s) * 100
    if cents < 0 or cents > MAX_CENTS:
        return None
    return cents


def _looks_like_thousands(s: str) -> bool:
    """True for "1,234.56" style strings where the comma is a thousands separator."""
    return bool(re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s.replace(" ", "")))


def fmt_money(cents: int, symbol: str = "$", decimals: int = 2) -> str:
    """Format cents as a display string, e.g. 1234 -> "$12.34"."""
    cents = int(cents)
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    if decimals == 0:
        return f"{sign}{symbol}{cents // 100:,}"
    whole, frac = divmod(cents, 100)
    return f"{sign}{symbol}{whole:,}.{frac:02d}"


def fmt_plain(cents: int) -> str:
    """Format cents without a currency symbol - used on receipts and CSV."""
    cents = int(cents)
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"


def fmt_qty(qty: int) -> str:
    return str(int(qty))


def pct(bp: int) -> str:
    """Format basis points as a percentage string: 825 -> "8.25%"."""
    return f"{bp / 100:.2f}%"


def tax_for(line_total_cents: int, rate_bp: int) -> int:
    """Tax on a line total, rounded half-up to the nearest cent."""
    if rate_bp <= 0 or line_total_cents <= 0:
        return 0
    return (line_total_cents * rate_bp + 5000) // 10000
