"""The application object: curses lifecycle, screen stack, blocking dialogs."""

from __future__ import annotations

import curses
import sys
from datetime import datetime

from ..cart import Cart
from ..config import MIN_COLS, MIN_ROWS
from ..money import fmt_money, parse_money
from . import widgets
from .theme import T


class Screen:
    """Base class for every screen.

    ``handle`` returns one of:
        None      stay on this screen
        "POP"     close this screen and return to the one below
        "QUIT"    leave the application
        Screen    push a new screen on top
    """

    title = ""

    def __init__(self, app: "App") -> None:
        self.app = app

    # -- to override -------------------------------------------------------- #
    def render(self) -> None:  # pragma: no cover - UI
        raise NotImplementedError

    def handle(self, key: int):  # pragma: no cover - UI
        return None

    def keys(self) -> list[tuple[str, str]]:
        return []

    # -- helpers ------------------------------------------------------------ #
    def chrome(self, title: str | None = None, right: str | None = None):
        return widgets.frame(
            self.app.stdscr,
            title if title is not None else self.title,
            right if right is not None else self.app.clock_text(),
            self.keys(),
        )


class App:
    def __init__(self, store, ascii_mode: bool = False, show_boot: bool = True):
        self.store = store
        self.ascii_mode = ascii_mode
        self.show_boot = show_boot
        self.stdscr = None
        self.stack: list[Screen] = []
        self.quit = False
        self.user = None
        self.cart = Cart()
        self.flash_text = ""
        self.flash_attr = 0
        self.last_added = None  # last product added, for the REPEAT key
        self._too_small = False

    # -- lifecycle ---------------------------------------------------------- #
    def run(self) -> int:
        import locale
        import os

        os.environ.setdefault("ESCDELAY", "25")
        # ncurses only accepts non-ASCII glyphs when the locale is set; without
        # this every box-drawing character falls back to ASCII.  Try the user's
        # locale first, then a couple of well-known UTF-8 names.
        for loc in ("", "C.UTF-8", "en_US.UTF-8"):
            try:
                locale.setlocale(locale.LC_ALL, loc)
                break
            except locale.Error:
                continue
        self.stdscr = curses.initscr()
        try:
            curses.noecho()
            curses.cbreak()
            self.stdscr.keypad(True)
            try:
                curses.curs_set(0)
            except curses.error:
                pass
            T.init(self.ascii_mode)
            self._loop()
        finally:
            self._shutdown()
        return 0

    def _shutdown(self) -> None:
        try:
            if self.stdscr is not None:
                self.stdscr.keypad(False)
            curses.nocbreak()
            curses.echo()
            try:
                curses.curs_set(1)
            except curses.error:
                pass
            curses.endwin()
        except curses.error:
            pass
        self.store.close()

    def _loop(self) -> None:
        while self.stack and not self.quit:
            if not self._check_size():
                continue
            # Every screen repaints the whole frame, so start from a blank
            # screen; otherwise curses' differential updates leave fragments
            # of the previous screen behind.
            self.stdscr.erase()
            self.stack[-1].render()
            self.stdscr.refresh()
            try:
                ch = self.stdscr.getch()
            except KeyboardInterrupt:
                break
            if ch == -1:
                continue
            if ch == curses.KEY_RESIZE:
                continue
            self.flash_text = ""
            result = self.stack[-1].handle(ch)
            if result is None:
                continue
            if result == "POP":
                self.pop()
            elif result == "QUIT":
                self.quit = True
            elif isinstance(result, Screen):
                self.push(result)

    def _check_size(self) -> bool:
        h, w = self.stdscr.getmaxyx()
        if h >= MIN_ROWS and w >= MIN_COLS:
            self._too_small = False
            return True
        self.stdscr.erase()
        widgets.fill(self.stdscr, 0, 0, h, w, T.text)
        widgets.center(self.stdscr, h // 2 - 1, "TERMINAL TOO SMALL", T.inv)
        widgets.center(
            self.stdscr, h // 2 + 1, f"NEED {MIN_COLS}x{MIN_ROWS}  HAVE {w}x{h}", T.text
        )
        widgets.center(self.stdscr, h // 2 + 3, "RESIZE THE WINDOW OR PRESS Q TO QUIT", T.text)
        self.stdscr.refresh()
        self._too_small = True
        ch = self.stdscr.getch()
        if ch in (ord("q"), ord("Q")):
            self.quit = True
        return False

    # -- stack -------------------------------------------------------------- #
    def push(self, screen: Screen) -> None:
        self.stack.append(screen)

    def pop(self) -> None:
        if self.stack:
            self.stack.pop()

    def replace(self, screen: Screen) -> None:
        if self.stack:
            self.stack[-1] = screen
        else:
            self.stack.append(screen)

    # -- formatting helpers ------------------------------------------------- #
    @property
    def currency(self) -> str:
        return self.store.get_setting("currency", "$")

    def money(self, cents: int) -> str:
        return fmt_money(cents, self.currency)

    def tax_rate(self) -> int:
        return self.store.get_int_setting("tax_rate_bp", 825)

    def clock_text(self) -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M")

    # -- feedback ----------------------------------------------------------- #
    def beep(self) -> None:
        if self.store.get_setting("beep", "1") != "1":
            return
        if sys.platform.startswith("win"):
            try:
                import winsound

                winsound.Beep(880, 55)
                return
            except Exception:
                pass
        try:
            curses.beep()
        except curses.error:
            pass

    def flash(self, text: str, error: bool = False) -> None:
        self.flash_text = text
        self.flash_attr = T.inv if error else T.bright
        if error:
            self.beep()

    def draw_flash(self, win, y: int, x: int, width: int) -> None:
        if self.flash_text:
            widgets.put(win, y, x, (" " + self.flash_text + " ")[:width].ljust(width), self.flash_attr)

    # -- input -------------------------------------------------------------- #
    def getkey(self) -> int:
        return self.stdscr.getch()

    def prompt_line(
        self,
        y: int,
        x: int,
        width: int,
        initial: str = "",
        mask: bool = False,
        numeric: bool = False,
        maxlen: int | None = None,
        allow_empty: bool = True,
        attr: int | None = None,
    ) -> str | None:
        """Inline line editor.  Returns the text, or None if Esc was pressed."""
        buf = list(initial)
        attr = T.text if attr is None else attr
        try:
            curses.curs_set(1)
        except curses.error:
            pass
        try:
            while True:
                shown = ("*" * len(buf)) if mask else "".join(buf)
                widgets.put(self.stdscr, y, x, shown.ljust(width)[:width], attr)
                try:
                    self.stdscr.move(y, min(x + len(shown), x + width - 1))
                except curses.error:
                    pass
                self.stdscr.refresh()
                ch = self.stdscr.getch()
                if ch in (10, 13, curses.KEY_ENTER):
                    value = "".join(buf)
                    if not allow_empty and not value.strip():
                        self.beep()
                        continue
                    return value
                if ch == 27:
                    return None
                if ch in (curses.KEY_BACKSPACE, 8, 127):
                    if buf:
                        buf.pop()
                    continue
                if ch == 21:  # Ctrl-U
                    buf.clear()
                    continue
                if ch == curses.KEY_DC or ch == curses.KEY_LEFT or ch == curses.KEY_RIGHT:
                    continue
                if 32 <= ch < 127:
                    c = chr(ch)
                    if numeric and not (c.isdigit() or c == "."):
                        self.beep()
                        continue
                    if maxlen is not None and len(buf) >= maxlen:
                        self.beep()
                        continue
                    buf.append(c)
        finally:
            try:
                curses.curs_set(0)
            except curses.error:
                pass

    def prompt_money(self, y: int, x: int, width: int, initial: str = "") -> int | None:
        text = self.prompt_line(y, x, width, initial=initial, numeric=True, maxlen=10)
        if text is None:
            return None
        cents = parse_money(text)
        if cents is None:
            self.flash("INVALID AMOUNT", error=True)
            return None
        return cents

    def prompt_int(self, y: int, x: int, width: int, initial: str = "", minimum: int = 1,
                   maximum: int = 9999) -> int | None:
        text = self.prompt_line(y, x, width, initial=initial, numeric=True, maxlen=5)
        if text is None:
            return None
        try:
            value = int(text)
        except ValueError:
            self.flash("INVALID NUMBER", error=True)
            return None
        if value < minimum or value > maximum:
            self.flash(f"ENTER {minimum}-{maximum}", error=True)
            return None
        return value

    # -- blocking dialogs --------------------------------------------------- #
    def message(self, title: str, lines: list[str], hint: str = "PRESS ANY KEY",
                width: int | None = None) -> None:
        widgets.dialog(self.stdscr, title, lines, width=width, hint=hint)
        self.stdscr.refresh()
        self.getkey()

    def confirm(self, title: str, question: str, default_yes: bool = False) -> bool:
        hint = "[Y] YES   [N] NO" if not default_yes else "[Y] YES   [N] NO"
        widgets.dialog(self.stdscr, title, [question], hint=hint)
        self.stdscr.refresh()
        while True:
            ch = self.getkey()
            if ch in (ord("y"), ord("Y")):
                return True
            if ch in (ord("n"), ord("N"), 27):
                return False
            if ch in (10, 13, curses.KEY_ENTER):
                return default_yes
            self.beep()

    def dialog_input(
        self,
        title: str,
        label: str,
        initial: str = "",
        mask: bool = False,
        numeric: bool = False,
        maxlen: int | None = None,
        hint: str = "ENTER=OK   ESC=CANCEL",
    ) -> str | None:
        """A small modal box with one text field."""
        width = max(len(label) + 24, 36)
        lines = [label]
        y, x, h, w = widgets.dialog(self.stdscr, title, lines, width=width, hint=hint)
        field_y = y + 1 + len(lines) + 1
        field_x = x + 3
        self.stdscr.refresh()
        return self.prompt_line(
            field_y, field_x, w - 6, initial=initial, mask=mask, numeric=numeric, maxlen=maxlen
        )

    def list_dialog(
        self,
        title: str,
        items: list[str],
        hint: str = "ARROWS=MOVE  ENTER=SELECT  ESC=CANCEL",
        width: int | None = None,
        height: int | None = None,
        start: int = 0,
    ) -> int | None:
        """Scrollable single-select list.  Returns the chosen index or None."""
        if not items:
            return None
        maxy, maxx = self.stdscr.getmaxyx()
        content_w = max([len(s) for s in items] + [len(title) + 4, 30])
        w = min(width or (content_w + 8), maxx - 4)
        rows = height or min(len(items), maxy - 8)
        rows = max(3, min(rows, maxy - 6))
        h = rows + 4
        y = max((maxy - h) // 2, 0)
        x = max((maxx - w) // 2, 0)
        sel = max(0, min(start, len(items) - 1))
        top = 0
        if sel >= rows:
            top = sel - rows + 1
        while True:
            widgets.shadow(self.stdscr, y, x, h, w)
            widgets.box(self.stdscr, y, x, h, w, title=title)
            for i in range(rows):
                idx = top + i
                if idx >= len(items):
                    break
                text = items[idx][: w - 6]
                if idx == sel:
                    widgets.put(self.stdscr, y + 1 + i, x + 2, " " + text.ljust(w - 5), T.inv)
                else:
                    widgets.put(self.stdscr, y + 1 + i, x + 2, " " + text, T.text)
            # scroll indicator
            if len(items) > rows:
                pos = f" {sel + 1}/{len(items)} "
                widgets.put(self.stdscr, y + h - 2, x + w - len(pos) - 1, pos, T.dim)
            widgets.center(self.stdscr, y + h - 2, hint, T.dim, x0=x + 1, width=w - 2)
            self.stdscr.refresh()
            ch = self.getkey()
            if ch in (curses.KEY_UP, ord("k")):
                sel = max(sel - 1, 0)
            elif ch in (curses.KEY_DOWN, ord("j")):
                sel = min(sel + 1, len(items) - 1)
            elif ch == curses.KEY_PPAGE:
                sel = max(sel - rows, 0)
            elif ch == curses.KEY_NPAGE:
                sel = min(sel + rows, len(items) - 1)
            elif ch == curses.KEY_HOME:
                sel = 0
            elif ch == curses.KEY_END:
                sel = len(items) - 1
            elif ch in (10, 13, curses.KEY_ENTER):
                return sel
            elif ch in (27, ord("q"), ord("Q")):
                return None
            if sel < top:
                top = sel
            elif sel >= top + rows:
                top = sel - rows + 1
