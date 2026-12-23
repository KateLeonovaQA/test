"""A reusable keyboard-driven form screen (used by products and settings)."""

from __future__ import annotations

import curses
from dataclasses import dataclass

from ..money import fmt_plain, parse_money
from . import widgets
from .app import Screen
from .theme import T


@dataclass
class FormField:
    key: str
    label: str
    value: object = ""
    kind: str = "text"  # text | money | int | bool | pin
    width: int = 30
    maxlen: int | None = None
    required: bool = False
    hint: str = ""


class FormScreen(Screen):
    """Vertical form: type into the focused field, TAB/ENTER moves on, F10 saves."""

    def __init__(self, app, title: str, fields: list[FormField], on_save, intro: str = "",
                 note: str = "") -> None:
        super().__init__(app)
        self.title = title
        self.fields = fields
        self.on_save = on_save
        self.intro = intro
        self.note = note
        self.idx = 0
        self.buffers = [self._initial(f) for f in fields]

    @staticmethod
    def _initial(field: FormField) -> str:
        if field.kind == "bool":
            return "1" if field.value else "0"
        if field.kind == "money":
            return fmt_plain(int(field.value or 0))
        return str(field.value if field.value is not None else "")

    def keys(self):
        return [("TAB", "NEXT"), ("SPACE", "TOGGLE"), ("F10", "SAVE"), ("ESC", "CANCEL")]

    # -- rendering ---------------------------------------------------------- #
    def render(self) -> None:
        win = self.app.stdscr
        cy, cx, ch, cw = self.chrome(right=self.app.clock_text())

        box_w = min(66, cw - 2)
        box_x = cx + max((cw - box_w) // 2, 0)
        box_h = min(len(self.fields) + 6 + (1 if self.intro else 0), ch)
        box_y = cy
        widgets.box(win, box_y, box_x, box_h, box_w, title=self.title)

        y = box_y + 1
        if self.intro:
            widgets.put(win, y, box_x + 3, self.intro[: box_w - 6], T.dim)
            y += 1
        y += 1
        label_w = max(len(f.label) for f in self.fields) + 2
        for i, field in enumerate(self.fields):
            row = y + i
            if row >= box_y + box_h - 2:
                break
            focused = i == self.idx
            widgets.put(win, row, box_x + 3, field.label.ljust(label_w)[:label_w],
                        T.bright if focused else T.text)
            buf = self.buffers[i]
            if field.kind == "bool":
                mark = "[X] YES" if buf == "1" else "[ ] NO "
                widgets.put(win, row, box_x + 3 + label_w, mark, T.inv if focused else T.text)
            elif field.kind == "pin":
                shown = "*" * len(buf)
                widgets.put(
                    win, row, box_x + 3 + label_w,
                    ("[" + shown.ljust(field.width - 2)[: field.width - 2] + "]") if focused
                    else (" " + shown.ljust(field.width - 2) + " "),
                    T.inv if focused else T.text,
                )
            else:
                text = buf.ljust(field.width - 2)[: field.width - 2]
                widgets.put(
                    win, row, box_x + 3 + label_w,
                    ("[" + text + "]") if focused else (" " + text + " "),
                    T.inv if focused else T.text,
                )

        hint_y = box_y + box_h - 2
        hint = self.fields[self.idx].hint or self.note
        if self.app.flash_text:
            self.app.draw_flash(win, hint_y, box_x + 2, box_w - 4)
        elif hint:
            widgets.put(win, hint_y, box_x + 3, hint[: box_w - 6], T.dim)

    # -- validation --------------------------------------------------------- #
    def _commit(self, i: int) -> bool:
        field = self.fields[i]
        buf = self.buffers[i]
        if field.kind == "text":
            if field.required and not buf.strip():
                self.app.flash(f"{field.label} IS REQUIRED", error=True)
                return False
        elif field.kind == "money":
            if parse_money(buf) is None:
                self.app.flash(f"{field.label}: INVALID AMOUNT", error=True)
                return False
        elif field.kind == "int":
            try:
                int(buf or "0")
            except ValueError:
                self.app.flash(f"{field.label}: INVALID NUMBER", error=True)
                return False
        return True

    def _values(self) -> dict:
        out = {}
        for i, field in enumerate(self.fields):
            buf = self.buffers[i]
            if field.kind == "money":
                out[field.key] = parse_money(buf) or 0
            elif field.kind == "int":
                out[field.key] = int(buf or "0")
            elif field.kind == "bool":
                out[field.key] = buf == "1"
            else:
                out[field.key] = buf.strip()
        return out

    def _save(self):
        if not self._commit(self.idx):
            return None
        result = self.on_save(self._values())
        if result is True or result is None:
            return "POP"
        self.app.flash(str(result).upper()[:60], error=True)
        return None

    # -- keys --------------------------------------------------------------- #
    def handle(self, key: int):
        field = self.fields[self.idx]
        if key == 9 or key == curses.KEY_DOWN:  # TAB / DOWN
            if not self._commit(self.idx):
                return None
            self.idx = (self.idx + 1) % len(self.fields)
            return None
        if key == curses.KEY_UP:
            if not self._commit(self.idx):
                return None
            self.idx = (self.idx - 1) % len(self.fields)
            return None
        if key in (10, 13, curses.KEY_ENTER):
            if not self._commit(self.idx):
                return None
            if self.idx == len(self.fields) - 1:
                return self._save()
            self.idx += 1
            return None
        if key == curses.KEY_F10:
            return self._save()
        if key == 27:
            return "POP"
        if field.kind == "bool":
            if key == 32:
                self.buffers[self.idx] = "0" if self.buffers[self.idx] == "1" else "1"
            return None
        if key in (curses.KEY_BACKSPACE, 8, 127):
            self.buffers[self.idx] = self.buffers[self.idx][:-1]
            return None
        if key == 21:
            self.buffers[self.idx] = ""
            return None
        if 32 <= key < 127:
            ch = chr(key)
            if field.kind in ("money", "int") and not (ch.isdigit() or (ch == "." and field.kind == "money")):
                self.app.beep()
                return None
            limit = field.maxlen or field.width - 2
            if len(self.buffers[self.idx]) >= limit:
                self.app.beep()
                return None
            self.buffers[self.idx] += ch.upper() if field.kind == "text" else ch
            return None
        return None
