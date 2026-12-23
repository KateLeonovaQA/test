"""Reports menu."""

from __future__ import annotations

import curses
from datetime import date, datetime

from ... import reports
from ...config import exports_dir
from .. import widgets
from ..app import Screen
from ..textscreen import TextScreen
from ..theme import T

OPTIONS = [
    ("X REPORT  - SALES SNAPSHOT", "x"),
    ("Z REPORT  - END OF DAY CLOSE", "z"),
    ("SALES JOURNAL", "journal"),
    ("TOP SELLING ITEMS", "top"),
    ("HOURLY SALES", "hourly"),
    ("SALES BY DAY  - LAST 7 DAYS", "range7"),
    ("PICK A BUSINESS DAY...", "pick"),
]


class ReportsMenuScreen(Screen):
    title = "REPORTS"

    def __init__(self, app) -> None:
        super().__init__(app)
        self.sel = 0
        self.day = date.today().isoformat()

    def keys(self):
        return [("UP/DOWN", "SELECT"), ("ENTER", "RUN"), ("ESC", "BACK")]

    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())

        widgets.put(win, cy, cx, "BUSINESS DAY:", T.text)
        widgets.put(win, cy, cx + 15, f"[ {self.day} ]", T.inv)
        if self.day != date.today().isoformat():
            widgets.put(win, cy, cx + 31, "(NOT TODAY)", T.dim)

        box_w = min(50, cw - 4)
        box_x = cx + max((cw - box_w) // 2, 0)
        box_y = cy + 2
        box_h = len(OPTIONS) + 2
        widgets.box(win, box_y, box_x, box_h, box_w, title="SELECT REPORT")
        for i, (label, _key) in enumerate(OPTIONS):
            text = f" {i + 1}  {label}"
            y = box_y + 1 + i
            if i == self.sel:
                widgets.put(win, y, box_x + 1, text.ljust(box_w - 2), T.inv)
            else:
                widgets.put(win, y, box_x + 1, text, T.text)

        summary = self.app.store.day_summary(self.day)
        sy = box_y + box_h + 2
        widgets.put(win, sy, cx + 3, f"TICKETS: {summary['tickets']}", T.text)
        widgets.put(win, sy, cx + 20, f"SALES: {self.app.money(summary['total_cents'])}", T.text)
        widgets.put(win, sy, cx + 40, f"TAX: {self.app.money(summary['tax_cents'])}", T.text)

        if self.app.flash_text:
            self.app.draw_flash(win, cy + ch - 1, cx, cw - 1)

    def _pick_day(self) -> None:
        value = self.app.dialog_input("BUSINESS DAY", "ENTER DATE (YYYY-MM-DD):", initial=self.day,
                                      maxlen=10)
        if value is None:
            return
        try:
            parsed = datetime.strptime(value.strip(), "%Y-%m-%d").date()
        except ValueError:
            self.app.flash("INVALID DATE - USE YYYY-MM-DD", error=True)
            return
        self.day = parsed.isoformat()
        self.app.flash(f"BUSINESS DAY SET TO {self.day}")

    def _run(self, key: str):
        store = self.app.store
        day = self.day
        if key == "pick":
            self._pick_day()
            return None
        if key == "x":
            return TextScreen(self.app, f"X REPORT {day}", reports.x_report(store, day))
        if key == "z":
            return TextScreen(self.app, f"Z REPORT {day}", reports.z_report(store, day))
        if key == "journal":
            return TextScreen(
                self.app, f"SALES JOURNAL {day}", reports.sales_list(store, day),
                on_export=lambda: reports.export_sales_csv(store, day, exports_dir()),
            )
        if key == "top":
            return TextScreen(self.app, f"TOP ITEMS {day}", reports.top_items_report(store, day))
        if key == "hourly":
            return TextScreen(self.app, f"HOURLY SALES {day}", reports.hourly_report(store, day))
        if key == "range7":
            start, end = reports.last_n_days(7)
            return TextScreen(self.app, f"SALES BY DAY {start}..{end}",
                              reports.range_report(store, start, end))
        return None

    def handle(self, key: int):
        if key == curses.KEY_UP:
            self.sel = (self.sel - 1) % len(OPTIONS)
            return None
        if key == curses.KEY_DOWN:
            self.sel = (self.sel + 1) % len(OPTIONS)
            return None
        if key in (10, 13, curses.KEY_ENTER):
            return self._run(OPTIONS[self.sel][1])
        if 49 <= key <= 55:
            idx = key - 49
            if idx < len(OPTIONS):
                self.sel = idx
                return self._run(OPTIONS[idx][1])
        if key == 27:
            return "POP"
        return None
