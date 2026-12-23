"""Key reference screen."""

from __future__ import annotations

from ...config import APP_VERSION, data_dir
from ..app import Screen
from ..textscreen import TextScreen

HELP_LINES = [
    "=" * 62,
    f"GREENPOS v{APP_VERSION} - KEY REFERENCE".center(62),
    "=" * 62,
    "",
    "REGISTER SCREEN",
    "  TYPE CODE + ENTER    Scan or type a barcode / SKU, then ENTER",
    "  3*1001               Add 3 units of SKU 1001 in one go",
    "  TAB                  Move between the SCAN and QTY fields",
    "  F2                   Item lookup (search by description)",
    "  F3                   Void the selected line",
    "  F4                   Change the quantity of the selected line",
    "  F5                   Clear the whole ticket",
    "  F6                   Repeat the last item",
    "  F9                   Go to payment",
    "  F10                  Back to the main menu",
    "  UP / DOWN            Move the line selection",
    "  ESC                  Clear input / abandon the ticket",
    "",
    "PAYMENT SCREEN",
    "  LEFT / RIGHT         Choose CASH, CARD or CHECK",
    "  F1                   Exact amount",
    "  F2 / F3 / F4         $20 / $50 / $100",
    "  ENTER                Complete the sale",
    "  ESC                  Back to the register",
    "",
    "RECEIPT SCREEN",
    "  P                    Print to the default Windows printer",
    "  E                    Open the saved receipt file",
    "  ENTER                Start a new sale",
    "",
    "PRODUCT FILE  (manager)",
    "  TYPE                 Search by SKU, barcode, description or dept",
    "  F2 / ENTER / F4      New / edit / delete product",
    "  F5                   Export the product file to CSV",
    "",
    "REPORTS",
    "  X REPORT             Snapshot of the day, does not close it",
    "  Z REPORT             End of day close with a signature block",
    "  E                    Export the sales journal to CSV",
    "  P                    Print the report",
    "",
    "SETTINGS  (manager)",
    "  Store details, tax rate, currency, receipt footer, auto print,",
    "  beep, ASCII box mode, boot splash and operator PINs.",
    "",
    "DATA LOCATION",
    f"  {data_dir()}",
    "  greenpos.db          SQLite database (products, sales, settings)",
    "  receipts\\YYYY-MM-DD  one .txt file per receipt",
    "  exports\\             CSV and printed report files",
    "",
    "DEFAULT OPERATORS",
    "  MANAGER / PIN 1234   (full access)",
    "  ALICE   / PIN 1111   (cashier)",
    "  BOB     / PIN 2222   (cashier)",
    "",
    "TIP: change the default PINs in SETTINGS -> OPERATORS / PINs.",
    "",
]


def help_screen(app) -> TextScreen:
    """Help is just a scrolling text page."""
    return TextScreen(app, "HELP", HELP_LINES)
