# GreenPOS

A green-screen, keyboard-driven point of sale for a single retail till on Windows 11.

## Run

Install Python 3.11 or newer, then in this folder:

    py -m pip install -r requirements.txt
    py run.py

To make a standalone `GreenPOS.exe`, run `build.bat`.

## First use

Press F7 to set the shop name, currency symbol, tax rate and whether shelf prices
already include tax (defaults: `$`, 0%, yes). Press F5, then F2, to add products.
Scan the barcode into the Code field.

## Keys on the sale screen

| Key | Action |
| --- | --- |
| Scan / type code + Enter | Add item (`3*code` adds three) |
| Up / Down | Choose a line |
| F1 / F2 | Cash / card |
| F3 / F4 | Change quantity / remove line |
| Esc | Void sale |
| F5 / F6 / F7 | Products / end-of-day report / settings |
| F10 | Exit |

On the report screen, edit the date to see another day, Tab to the list and press
Enter to view a receipt, or press F2 to save the summary.

## Hardware

A USB barcode scanner must be in keyboard mode and send Enter after each code.
Card payments are taken on a separate terminal; the till only records them.

## Data

Stored in `%LOCALAPPDATA%\GreenPOS` (database, `receipts`, `reports`). Back up this
folder regularly, with the till closed. Set `GREENPOS_DATA` to use another folder.

For a DOS look, use Windows Terminal full screen (F11) with a bitmap-style font.

## Not included yet

Receipt printer, cash drawer, refunds, stock tracking, discounts, split payments
and staff logins. A completed sale cannot be edited or cancelled.

## Tests

    py -m pip install pytest pytest-asyncio
    py -m pytest
