# GREENPOS

A DOS-style, green-screen point of sale system for **Windows 11**.

GREENPOS is a single-window console application that looks and behaves like a
1980s cash register terminal: a fake BIOS POST on start-up, a block-letter logo,
CP437 box-drawing borders, a bright green phosphor palette, and a function-key
bar along the bottom of every screen. Everything is driven from the keyboard -
no mouse, no browser, no installer, no background service.

Under the retro surface it is a small, well-tested retail engine: an SQLite
database, integer-cent money arithmetic, a real tax calculation, stock
tracking, receipts written to disk, and a set of end-of-day reports.

![Boot splash](screenshots/01-boot.png)

## Contents

- [Quick start on Windows 11](#quick-start-on-windows-11)
- [Running from source](#running-from-source)
- [Building a standalone GreenPOS.exe](#building-a-standalone-greenposexe)
- [What the system does](#what-the-system-does)
- [Keyboard reference](#keyboard-reference)
- [Where your data lives](#where-your-data-lives)
- [Default operators and PINs](#default-operators-and-pins)
- [Command-line options](#command-line-options)
- [Screens](#screens)
- [How it is put together](#how-it-is-put-together)
- [Tests and QA tooling](#tests-and-qa-tooling)
- [Design decisions](#design-decisions)
- [Known limitations](#known-limitations)

## Quick start on Windows 11

You need **Python 3.10 or newer** (3.11 is what CI builds with). The only
third-party package is `windows-curses`, which provides the standard `curses`
module on Windows.

```bat
git clone https://github.com/KateLeonovaQA/test.git
cd test\greenpos-pos

py -m pip install -r requirements.txt
run_greenpos.bat --seed
```

`--seed` loads a demo product file the first time the database is empty (28
grocery items, SKUs 1001-1028, each with a scannable barcode). Leave it off for
an empty store and add your own products from **PRODUCT FILE**.

Log in with the manager PIN `1234`, press **1** for the register, and start
scanning or typing SKUs.

> **Tip:** if your console font or code page cannot draw the box-drawing
> characters, start with `run_greenpos.bat --ascii` (or set *SYSTEM OPTIONS ->
> ASCII BOX CHARACTERS* in the settings screen). The whole UI falls back to
> `+ - |` and `#`.

## Running from source

From the `greenpos-pos` directory:

```bat
python -m greenpos                :: use the default database
python -m greenpos --seed         :: load demo products if the file is empty
python -m greenpos --db shop.db   :: keep a separate database per shop
python -m greenpos --no-boot      :: skip the BIOS splash
python -m greenpos --ascii        :: ASCII-only borders
python -m greenpos --version
```

On Linux or macOS the same commands work (the app uses the system `curses` and
`lp`/`lpr` instead of the Windows print verb).

## Building a standalone GreenPOS.exe

The build is a single PyInstaller one-file executable, so a till machine only
needs the `.exe` - no Python install.

**Locally, on Windows:**

```bat
py -m pip install -r requirements-dev.txt
pyinstaller --noconfirm greenpos.spec
dist\GreenPOS.exe --seed
```

**In CI:** the workflow is kept at `ci/build-greenpos-windows.yml`. Copy it to
`.github/workflows/build-greenpos-windows.yml` to enable it - it is stored
outside `.github/workflows` in this branch because the automation token used to
open the pull request does not carry the `workflows` permission GitHub requires
for that directory. Once it is in place it runs on `windows-latest` for every
push and pull request that touches `greenpos-pos/`: it installs the
dependencies, runs the unit tests, builds the executable, smoke tests
`GreenPOS.exe --version`, and uploads the binary as the `GreenPOS-windows-x64`
artifact. Download it from the *Actions* tab of the repository, or from the
*Checks* section of a pull request.

The executable is a console application: double-click it (or launch it from a
shortcut) and it takes over the console window until you choose **7 EXIT TO
DOS**.

## What the system does

**Selling.** The register screen accepts a barcode or SKU followed by ENTER. A
quantity can be typed in the QTY field (TAB switches between the two fields) or
inlined with the `3*1001` syntax, which adds three units of SKU 1001 in one
keystroke. F2 opens a live item lookup that searches descriptions, SKUs,
barcodes and departments as you type. Lines can be voided (F3), re-quantified
(F4), cleared (F5) or repeated (F6). The ticket shows item count, subtotal,
tax and total at all times.

**Paying.** F9 opens the tender screen. Choose CASH, CARD or CHECK with
LEFT/RIGHT, type the amount tendered (or use the F1 exact / F2 $20 / F3 $50 /
F4 $100 shortcuts) and press ENTER. Cash underpayment is rejected; change due
is calculated and displayed. Card and check payments do not require a tendered
amount.

**Receipts.** Every completed sale produces a 40-column text receipt, saved to
`receipts\<date>\<receipt-no>.txt` and shown on screen with a line-range pager.
`P` sends it to the printer (the Windows print verb, `os.startfile(path,
"print")`), `E` opens the saved file in Notepad. Receipt numbering is
`R000001`, `R000002`, ... and survives restarts. A configurable footer and an
optional automatic print after each sale live in the settings screen.

**Stock.** Each product carries a stock figure that is decremented by the
quantity sold and restored when a sale is voided. Stock is shown in the product
file and the lookup screen so the cashier can see what is left.

**Product file (manager).** Create, edit, search and delete products: SKU,
barcode, description, department, price, taxable flag and stock. Deletion is a
soft delete, so historical sales keep their item names and prices. The list
exports to CSV.

**Reports.** For any business day: an **X report** (read-only snapshot: tickets,
items sold, gross sales, tax collected, total takings, average ticket, payment
mix, voided tickets, first and last sale), a **Z report** (the same plus a
ticket log and the close-of-day framing), a **sales journal** with CSV export,
**top selling items**, **hourly sales** as a bar chart, and **sales by day for
the last seven days**. Every report can be printed or saved as a text file.

**Settings (manager).** Store name, address, phone and register name; tax rate
in percent (stored as basis points) and currency symbol; receipt footer and
auto-print; beep on error, ASCII-only borders, boot splash on/off; and the
operator list with PIN management.

**Operators.** Each operator has a name, a role (MANAGER or CASHIER) and a
salted SHA-256 PIN. Manager-only screens (product file, settings) are gated:
a cashier who selects them gets `REQUIRES MANAGER ACCESS` and a beep.

## Keyboard reference

**Global**

| Key | Action |
| --- | --- |
| F1 | Help / key reference |
| ESC | Back, cancel, or log out (depending on the screen) |
| UP / DOWN | Move the selection or scroll a report |
| PgUp / PgDn | Page through reports |
| P | Print the current report or receipt |
| E | Export CSV (journals, product list) or open the receipt file |

**Register**

| Key | Action |
| --- | --- |
| Type code + ENTER | Add one unit of the scanned SKU or barcode |
| `3*1001` + ENTER | Add three units of SKU 1001 |
| TAB | Switch between the SCAN and QTY fields |
| F2 | Item lookup |
| F3 | Void the selected line |
| F4 | Change the quantity of the selected line |
| F5 | Clear the whole ticket |
| F6 | Repeat the last item |
| F9 | Go to payment |
| F10 | Back to the main menu |

**Payment**

| Key | Action |
| --- | --- |
| LEFT / RIGHT | Choose CASH, CARD or CHECK |
| F1 | Exact amount |
| F2 / F3 / F4 | $20 / $50 / $100 |
| ENTER | Complete the sale |
| ESC | Back to the register |

**Main menu:** `1`-`7` jump straight to an entry, UP/DOWN + ENTER selects,
ESC logs out.

## Where your data lives

On Windows the data directory is `%LOCALAPPDATA%\GreenPOS`:

```
%LOCALAPPDATA%\GreenPOS\
    greenpos.db                  SQLite database (products, sales, users, settings)
    receipts\2026-12-23\R000001.txt
    exports\sales-2026-12-23.csv
```

On other platforms it is `$GREENPOS_HOME` if set, otherwise `~/.greenpos`. Use
`--db path\to\file.db` to override the database location entirely - useful for
one database per shop, or for a database on a USB stick.

The database is a single portable file. Copy it to back up the shop; delete it
to start from scratch. It is opened in WAL mode with foreign keys enabled.

## Default operators and PINs

| Operator | Role | PIN |
| --- | --- | --- |
| MANAGER | MANAGER | 1234 |
| ALICE | CASHIER | 1111 |
| BOB | CASHIER | 2222 |

Change them from **SETTINGS -> OPERATORS / PINs** (F3 changes a PIN, F2 adds an
operator, F4 deletes one). PINs are stored as salted SHA-256 hashes, never in
clear text.

## Command-line options

| Option | Meaning |
| --- | --- |
| `--db PATH` | Use this SQLite file instead of the default |
| `--seed` | Load the 28-item demo product file if the database has no products |
| `--ascii` | Force ASCII borders and block characters |
| `--no-boot` | Skip the BIOS boot splash |
| `--version` | Print the version and exit |

## Screens

| | |
| --- | --- |
| ![Login](screenshots/02-login.png) **Operator login** - masked PIN entry | ![Main menu](screenshots/03-menu.png) **Main menu** - role-gated entries, today's snapshot |
| ![Register](screenshots/04-register.png) **Register** - scan, quantity, live totals | ![Lookup](screenshots/05-lookup.png) **Item lookup** - live search by description |
| ![Payment](screenshots/06-payment.png) **Payment** - cash / card / check, change due | ![Receipt](screenshots/07-receipt.png) **Receipt** - 40-column view, print, open file |
| ![Products](screenshots/08-products.png) **Product file** - search, edit, export CSV | ![Product edit](screenshots/08b-product-edit.png) **Product edit** - validated form |
| ![Reports menu](screenshots/09-reports-menu.png) **Reports** - pick a report or a business day | ![X report](screenshots/10-x-report.png) **X report** - sales snapshot |
| ![Z report](screenshots/11-z-report.png) **Z report** - end-of-day close | ![Settings](screenshots/12-settings.png) **Settings** - store, tax, receipts, system, operators |
| ![Store details](screenshots/12b-store-details.png) **Store details** - settings form | ![Help](screenshots/13-help.png) **Help** - key reference |

## How it is put together

```
greenpos-pos/
    greenpos/
        __main__.py        argparse entry point, wires Store -> App -> first screen
        config.py          app name/version, data directory, minimum terminal size
        money.py           parse/format money, tax rounding in basis points
        cart.py            CartLine / Cart, totals with taxable + non-taxable split
        db.py              Store: SQLite schema, products, users, sales, reports queries
        receipt.py         40-column receipt formatter, save/print/open
        reports.py         X/Z reports, journal, top items, hourly, 7-day, CSV exports
        ui/
            theme.py       colour pairs, glyphs, ASCII fallback, attributes
            widgets.py     put/center/fill/box/frame/field/bar/dialog primitives
            app.py         curses lifecycle, screen stack, dialogs, inline editor
            form.py        reusable validated form screen
            textscreen.py  scrollable report/help viewer with print + export
            logo.py        5x5 block font for the GREENPOS logo
            screens/       splash, login, menu, register, lookup, payment,
                           receipt_screen, products, reports, settings, help
    tests/test_engine.py   27 unittest cases for money, cart, store, receipts, reports
    tools/render_screens.py  drives the real TUI in a pty and renders PNGs
    greenpos_launcher.py   entry script for PyInstaller
    greenpos.spec          PyInstaller one-file build
    run_greenpos.bat       Windows launcher
    ci/build-greenpos-windows.yml   GitHub Actions workflow (see above)
    requirements.txt       runtime dependency (windows-curses on Windows)
    requirements-dev.txt   + pyinstaller, pyte, pillow
```

The UI is **immediate mode**: every screen implements `render()` (draw the whole
frame from current state) and `handle(key)` (mutate state and return `None`,
`"POP"`, `"QUIT"`, or a new `Screen`). `App._loop` erases the screen, calls
`render()`, refreshes, blocks on `getch()`, and dispatches. Screens never draw
each other; navigation is a stack, so ESC always means "go back" without any
per-screen bookkeeping.

All drawing goes through `widgets.put()`, which clips to the window, tolerates
the bottom-right cell (which curses refuses to write), and transparently falls
back to ASCII when the terminal cannot encode a glyph.

## Tests and QA tooling

```bat
py -m unittest discover -s tests -v
```

The 27 tests cover money parsing and rounding (including European comma
decimals and rejection of negatives), cart merging and totals, the SQLite store
(stock decrement, receipt numbering, void and stock restore, day summaries,
payment mix, CSV export), receipt layout (every line <= 40 columns), and the
report builders.

`tools/render_screens.py` is a QA harness: it launches the real application in a
pseudo-terminal, drives it with real key sequences (boot, login, scan four
items, lookup, tender $50, receipt, product file, X and Z reports, settings,
help), captures the terminal with `pyte`, and paints each screen to a PNG with
PIL, including scanlines, phosphor glow and a vignette. It is how the
screenshots in this README were produced:

```bat
py -m pip install -r requirements-dev.txt
py tools\render_screens.py --out screenshots
```

It writes `01-boot.png` ... `13-help.png` plus `screens.txt`, a plain-text dump
of every captured screen that diffs nicely in review.

## Design decisions

**Money is integer cents, everywhere.** No floats touch a price, a total or a
tax figure. `parse_money` accepts `$1,234.56`, `12,50` and `12.50`, rounds
half-up on a third decimal, and rejects negative amounts.

**Tax is computed per line and rounded half-up.** Rates are stored in basis
points (8.25% = 825) so a rate change never introduces floating point drift.
Taxable and non-taxable lines are tracked separately, so a mixed ticket taxes
only what it should.

**SQLite with a real schema.** Products, users, sales, sale_items and settings
are proper tables with foreign keys; deleting a product is a soft delete so old
receipts and reports stay truthful. Sales are immutable: a mistake is corrected
by voiding the sale, which restores stock and hides the ticket from totals.

**Receipts are plain text.** A 40-column text file is what a real thermal
printer wants, it opens in Notepad, it diffs, and it prints through the Windows
print verb without any driver code.

**The look is part of the product.** Colour pairs are limited to green on black
with reverse video for selection and a dim green for secondary text; the boot
sequence, the block logo, the function-key bar and the `TERMINAL TOO SMALL`
guard (80x25 minimum) are all deliberate. `--ascii` keeps the app usable on
terminals that cannot render CP437 glyphs.

**No dependencies beyond curses.** `sqlite3`, `curses`, `winsound` and
`os.startfile` cover the whole application, which is why the PyInstaller build
is a single small executable.

## Known limitations

- The minimum terminal size is 80x25; smaller windows show a resize prompt.
- There is no multi-register sync: one database file is one till. Put the
  database on a shared drive if you need several terminals to see the same
  data, and do not run two tills against it at the same time.
- Card payments are recorded, not processed: GREENPOS has no payment terminal
  integration and never talks to a card network.
- The Z report is a report, not a destructive close: it does not lock the day
  or reset counters. Sales are keyed by business day, so a Z report for a past
  day can always be re-run.
- Printing uses the Windows print verb, which sends plain text to the default
  printer. ESC/POS control codes, cash-drawer kicks and logo bitmaps are not
  implemented.
- The interface is English-only and single-currency.

## License

Released under the MIT License. See the repository `LICENSE` file.
