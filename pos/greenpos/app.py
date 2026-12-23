"""Textual user interface."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen, Screen
from textual.theme import Theme
from textual.widgets import DataTable, Footer, Input, Label, Static

from .core import Cart, money, parse_entry, parse_money, receipt_text
from .db import Store

GREEN_SCREEN = Theme(
    name="green-screen",
    primary="#33ff33", secondary="#22aa22", accent="#33ff33",
    foreground="#33ff33", background="#000000", surface="#000000", panel="#002200",
    warning="#33ff33", error="#aaffaa", success="#33ff33", dark=True,
    variables={
        "block-cursor-background": "#33ff33",
        "block-cursor-foreground": "#000000",
        "footer-key-foreground": "#aaffaa",
    },
)


class FormScreen(ModalScreen):
    """A boxed set of fields. Enter moves down; Enter on the last field submits."""

    BINDINGS = [("escape", "dismiss(None)", "Cancel")]

    def __init__(self, title: str, fields: list[tuple[str, str, str]], submit) -> None:
        super().__init__()
        self.heading, self.fields, self.submit = title, fields, submit

    def compose(self) -> ComposeResult:
        with Vertical(classes="box"):
            yield Label(self.heading)
            for key, label, value in self.fields:
                yield Label(label)
                yield Input(value, id=key, select_on_focus=True)
            yield Static("", id="error", markup=False)
            yield Label("ENTER = next / save    ESC = cancel")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        inputs = list(self.query(Input))
        position = inputs.index(event.input)
        if position + 1 < len(inputs):
            inputs[position + 1].focus()
            return
        try:
            result = self.submit({i.id: i.value for i in inputs})
        except ValueError as error:
            self.query_one("#error", Static).update(f"** {error} **")
            return
        self.dismiss(result)


class TextScreen(ModalScreen):
    BINDINGS = [("escape", "dismiss(None)", "Close"), ("enter", "dismiss(None)", "Close")]

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text

    def compose(self) -> ComposeResult:
        with Vertical(classes="box"):
            yield Static(self.text, markup=False)
            yield Label("ENTER / ESC = close")


class ProductsScreen(Screen):
    BINDINGS = [
        ("escape", "app.pop_screen", "Back"),
        ("f2", "new", "New"),
        ("f4", "edit", "Edit"),
        ("f8", "delete", "Delete"),
    ]

    def compose(self) -> ComposeResult:
        yield Static("PRODUCTS", classes="title")
        yield Input(placeholder="Search name or code", id="search")
        yield DataTable(cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("CODE", "NAME", "PRICE")
        self.refresh_rows()

    def refresh_rows(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        self.rows = self.app.store.products(self.query_one("#search", Input).value)
        for row in self.rows:
            table.add_row(row["code"], row["name"], money(row["price"]))

    def on_input_changed(self) -> None:
        self.refresh_rows()

    def on_key(self, event) -> None:
        if event.key in ("up", "down"):
            table = self.query_one(DataTable)
            table.move_cursor(row=table.cursor_row + (1 if event.key == "down" else -1))
            event.stop()

    def selected(self):
        index = self.query_one(DataTable).cursor_row
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def edit_form(self, code="", name="", price="") -> None:
        def save(values):
            new_code = values["code"].strip()
            if new_code != code and self.app.store.product(new_code):
                raise ValueError("That code is already used")
            self.app.store.save_product(new_code, values["name"], parse_money(values["price"]))
            if code and new_code != code:
                self.app.store.delete_product(code)
            return True

        self.app.push_screen(
            FormScreen(
                "PRODUCT",
                [("code", "Code / barcode (scan now)", code), ("name", "Name", name),
                 ("price", "Price", price)],
                save,
            ),
            lambda _: self.refresh_rows(),
        )

    def action_new(self) -> None:
        self.edit_form()

    def action_edit(self) -> None:
        if row := self.selected():
            self.edit_form(row["code"], row["name"], money(row["price"]).replace(",", ""))

    def action_delete(self) -> None:
        if row := self.selected():
            def confirm(values):
                if values["answer"].strip().lower() != "y":
                    raise ValueError("Type Y to delete, or press ESC")
                self.app.store.delete_product(row["code"])
                return True

            self.app.push_screen(
                FormScreen(f"DELETE {row['name']}?", [("answer", "Type Y", "")], confirm),
                lambda _: self.refresh_rows(),
            )


class ReportScreen(Screen):
    BINDINGS = [
        ("escape", "app.pop_screen", "Back"),
        ("f2", "save", "Save report"),
    ]

    def compose(self) -> ComposeResult:
        yield Static("END OF DAY REPORT", classes="title")
        yield Input(date.today().isoformat(), id="day")
        yield Static("", id="summary", markup=False)
        yield DataTable(cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("RECEIPT", "TIME", "PAID BY", "TOTAL")
        self.refresh_report()
        self.query_one(DataTable).focus()

    def refresh_report(self) -> None:
        day = self.query_one("#day", Input).value.strip()
        symbol = self.app.store.settings()["currency"]
        s = self.app.store.day_summary(day)
        self.summary = (
            f"Date:  {day}\nSales: {s['count']}\nCash:  {money(s['cash'], symbol)}\n"
            f"Card:  {money(s['card'], symbol)}\nTax:   {money(s['tax'], symbol)}\n"
            f"TOTAL: {money(s['total'], symbol)}"
        )
        self.query_one("#summary", Static).update(self.summary)
        table = self.query_one(DataTable)
        table.clear()
        self.sales = self.app.store.sales_on(day)
        for sale in self.sales:
            table.add_row(str(sale["id"]), sale["created"][11:], sale["method"].upper(),
                          money(sale["total"], symbol))

    def on_input_changed(self) -> None:
        self.refresh_report()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self.app.push_screen(TextScreen(self.app.receipt(self.sales[event.cursor_row])))

    def action_save(self) -> None:
        try:
            day = date.fromisoformat(self.query_one("#day", Input).value.strip())
        except ValueError:
            self.notify("Date must be YYYY-MM-DD", severity="error")
            return
        path = self.app.write_file("reports", f"{day}.txt", self.summary + "\n")
        self.notify(f"Saved {path}" if path else "Could not save report", markup=False)


class SaleScreen(Screen):
    BINDINGS = [
        Binding("f1", "cash", "Cash", priority=True),
        Binding("f2", "card", "Card", priority=True),
        Binding("f3", "quantity", "Qty", priority=True),
        Binding("f4", "remove", "Remove", priority=True),
        Binding("escape", "void", "Void sale"),
        Binding("f5", "products", "Products"),
        Binding("f6", "report", "Report"),
        Binding("f7", "settings", "Settings"),
        Binding("f10", "quit_pos", "Exit"),
    ]

    def compose(self) -> ComposeResult:
        yield Static("", classes="title", id="title", markup=False)
        yield DataTable(cursor_type="row")
        yield Static("", id="totals", markup=False)
        yield Static("", id="message", markup=False)
        yield Input(placeholder="Scan barcode or type code  (3*code for three)", id="scan")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.can_focus = False  # keep the scanner typing into the input
        table.add_columns("CODE", "ITEM", "QTY", "PRICE", "AMOUNT")
        self.refresh_sale()

    def on_screen_resume(self) -> None:
        self.refresh_sale()
        self.query_one("#scan", Input).focus()

    @property
    def cart(self) -> Cart:
        return self.app.cart

    def say(self, text: str) -> None:
        self.query_one("#message", Static).update(text)

    def refresh_sale(self, select: int | None = None) -> None:
        cfg = self.app.store.settings()
        table = self.query_one(DataTable)
        row = table.cursor_row if select is None else select
        table.clear()
        for line in self.cart.lines:
            table.add_row(line.code, line.name, str(line.qty), money(line.price),
                          money(line.amount))
        table.move_cursor(row=row)
        net, tax, total = self.app.store.totals(self.cart)
        symbol = cfg["currency"]
        self.query_one("#title", Static).update(f"{cfg['shop']}  -  POINT OF SALE")
        self.query_one("#totals", Static).update(
            f"NET {money(net, symbol)}   TAX {money(tax, symbol)}   TOTAL {money(total, symbol)}"
        )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value
        event.input.clear()
        if not text.strip():
            return
        try:
            qty, code = parse_entry(text)
            product = self.app.store.product(code)
            if not product:
                raise ValueError(f"UNKNOWN ITEM {code} - F5 to add it")
            index = self.cart.add(code, product["name"], product["price"], qty)
        except ValueError as error:
            self.app.bell()
            self.say(f"** {error} **")
            return
        self.say(f"{qty} x {product['name']}")
        self.refresh_sale(index)

    def on_key(self, event) -> None:
        if event.key in ("up", "down"):
            table = self.query_one(DataTable)
            table.move_cursor(row=table.cursor_row + (1 if event.key == "down" else -1))
            event.stop()

    def selected(self) -> int | None:
        index = self.query_one(DataTable).cursor_row
        return index if 0 <= index < len(self.cart.lines) else None

    def action_quantity(self) -> None:
        index = self.selected()
        if index is None:
            return

        def apply(values):
            if not values["qty"].strip().isdecimal():
                raise ValueError("Enter a whole number")
            self.cart.set_qty(index, int(values["qty"]))
            return True

        line = self.cart.lines[index]
        self.app.push_screen(
            FormScreen(f"QUANTITY: {line.name}", [("qty", "0 removes", str(line.qty))], apply)
        )

    def action_remove(self) -> None:
        index = self.selected()
        if index is not None:
            self.cart.set_qty(index, 0)
            self.refresh_sale()

    def action_void(self) -> None:
        if not self.cart.lines:
            return

        def confirm(values):
            if values["answer"].strip().lower() != "y":
                raise ValueError("Type Y to void, or press ESC")
            self.cart.lines.clear()
            return True

        self.app.push_screen(FormScreen("VOID THIS SALE?", [("answer", "Type Y", "")], confirm))

    def action_cash(self) -> None:
        if not self.cart.lines:
            return
        total = self.app.store.totals(self.cart)[2]
        symbol = self.app.store.settings()["currency"]
        self.app.push_screen(
            FormScreen(
                f"CASH - DUE {money(total, symbol)}",
                [("tendered", "Cash received", "")],
                lambda v: self.app.store.record_sale(self.cart, "cash", parse_money(v["tendered"])),
            ),
            self.finish,
        )

    def action_card(self) -> None:
        if not self.cart.lines:
            return
        total = self.app.store.totals(self.cart)[2]
        symbol = self.app.store.settings()["currency"]

        def approve(values):
            if values["answer"].strip().lower() != "y":
                raise ValueError("Type Y once the terminal says APPROVED, else ESC")
            return self.app.store.record_sale(self.cart, "card")

        self.app.push_screen(
            FormScreen(
                f"CARD - TAKE {money(total, symbol)} ON TERMINAL",
                [("answer", "Approved? Type Y", "")],
                approve,
            ),
            self.finish,
        )

    def finish(self, sale: dict | None) -> None:
        if not sale:
            return
        text = self.app.receipt(sale)
        saved = self.app.write_file("receipts", f"{sale['id']:06d}.txt", text)
        self.cart.lines.clear()
        self.refresh_sale()
        symbol = self.app.store.settings()["currency"]
        note = "" if saved else "  (receipt file NOT saved)"
        self.say(f"SALE #{sale['id']} COMPLETE  -  CHANGE {money(sale['change'], symbol)}{note}")
        self.app.push_screen(TextScreen(f"CHANGE: {money(sale['change'], symbol)}\n\n{text}"))

    def action_products(self) -> None:
        self.app.push_screen(ProductsScreen())

    def action_report(self) -> None:
        self.app.push_screen(ReportScreen())

    def action_settings(self) -> None:
        if self.cart.lines:
            self.say("** Finish or void the sale before changing settings **")
            return
        cfg = self.app.store.settings()
        labels = [("shop", "Shop name"), ("currency", "Currency symbol"),
                  ("tax_rate", "Tax rate %"), ("tax_inclusive", "Prices include tax (yes/no)")]

        def save(values):
            self.app.store.save_settings(values)
            return True

        self.app.push_screen(
            FormScreen("SETTINGS", [(k, label, cfg[k]) for k, label in labels], save)
        )

    def action_quit_pos(self) -> None:
        if self.cart.lines:
            self.say("** Finish or void the sale before exiting **")
        else:
            self.app.exit()


class PosApp(App):
    TITLE = "GreenPOS"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { background: #000000; color: #33ff33; }
    .title { background: #33ff33; color: #000000; text-style: bold; width: 100%; padding: 0 1; }
    DataTable { height: 1fr; border: double #33ff33; }
    Input { border: tall #33ff33; }
    #totals { text-style: bold; text-align: right; padding: 0 1; }
    #message { height: 1; padding: 0 1; }
    ModalScreen { align: center middle; background: #000000 70%; }
    .box { width: 52; height: auto; max-height: 100%; overflow-y: auto;
           border: double #33ff33; background: #000000; padding: 0 1; }
    """

    def __init__(self, data_dir: Path) -> None:
        super().__init__()
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.store = Store(self.data_dir / "greenpos.db")
        self.cart = Cart()

    def on_mount(self) -> None:
        self.register_theme(GREEN_SCREEN)
        self.theme = "green-screen"
        self.push_screen(SaleScreen())

    def on_unmount(self) -> None:
        self.store.close()

    def receipt(self, sale: dict) -> str:
        cfg = self.store.settings()
        return receipt_text(sale, self.store.sale_lines(sale["id"]), cfg["shop"], cfg["currency"])

    def write_file(self, folder: str, name: str, text: str) -> Path | None:
        """Write a text file; a failure must never lose an already recorded sale."""
        try:
            path = self.data_dir / folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return path
        except OSError:
            return None


def default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(os.environ.get("GREENPOS_DATA") or Path(base) / "GreenPOS")


def main() -> None:
    PosApp(default_data_dir()).run()
