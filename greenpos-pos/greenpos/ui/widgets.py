"""Immediate-mode drawing helpers for the curses screens."""

from __future__ import annotations

import curses

from .theme import T, ascii_fallback


# --------------------------------------------------------------------------- #
#  Text
# --------------------------------------------------------------------------- #
def _encodable(win, text: str) -> bool:
    """True if the terminal behind ``win`` can actually display ``text``.

    ncurses does not raise for characters its encoding cannot represent - it
    quietly writes a blank instead - so the check has to happen up front.
    """
    enc = getattr(win, "encoding", None) or "ascii"
    try:
        text.encode(enc)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def put(win, y: int, x: int, text: str, attr: int = 0, width: int | None = None) -> int:
    """Write text at (y, x), clipped to the window.  Returns cells written."""
    if not text:
        return 0
    maxy, maxx = win.getmaxyx()
    if y < 0 or y >= maxy or x < 0 or x >= maxx:
        return 0
    if width is not None:
        text = text[:width]
    avail = maxx - x
    if len(text) > avail:
        text = text[:avail]
    if not text:
        return 0
    if not _encodable(win, text):
        text = ascii_fallback(text)[:avail]
    try:
        win.addstr(y, x, text, attr)
        return len(text)
    except UnicodeEncodeError:
        try:
            win.addstr(y, x, ascii_fallback(text)[:avail], attr)
            return len(text)
        except curses.error:
            return 0
    except curses.error:
        written = 0
        for i, ch in enumerate(text):
            if x + i >= maxx or y >= maxy:
                break
            try:
                win.addstr(y, x + i, ch, attr)
                written += 1
            except UnicodeEncodeError:
                try:
                    win.addstr(y, x + i, ascii_fallback(ch), attr)
                    written += 1
                except curses.error:
                    break
            except curses.error:
                break
        return written


def center(win, y: int, text: str, attr: int = 0, x0: int = 0, width: int | None = None) -> int:
    maxy, maxx = win.getmaxyx()
    width = width if width is not None else maxx - x0
    text = text[:width]
    x = x0 + max((width - len(text)) // 2, 0)
    return put(win, y, x, text, attr)


def fill(win, y: int, x: int, h: int, w: int, attr: int = 0, ch: str = " ") -> None:
    maxy, maxx = win.getmaxyx()
    y2, x2 = min(y + h, maxy), min(x + w, maxx)
    for yy in range(max(y, 0), y2):
        put(win, yy, x, ch * max(x2 - x, 0), attr)


def hline(win, y: int, x: int, w: int, attr: int = 0, ch: str | None = None) -> None:
    put(win, y, x, (ch or T.g.h) * max(w, 0), attr)


def shadow(win, y: int, x: int, h: int, w: int) -> None:
    """A one-cell drop shadow, bottom-right, in black-on-black."""
    fill(win, y + h, x + 1, 1, w, T.shadow)
    fill(win, y + 1, x + w, h, 1, T.shadow)


# --------------------------------------------------------------------------- #
#  Boxes
# --------------------------------------------------------------------------- #
def box(
    win,
    y: int,
    x: int,
    h: int,
    w: int,
    title: str = "",
    attr: int | None = None,
    title_attr: int | None = None,
    fill_bg: bool = True,
) -> tuple[int, int, int, int]:
    """Draw a single-line box and return the inner rect (y, x, h, w)."""
    g = T.g
    attr = T.bright if attr is None else attr
    title_attr = T.inv if title_attr is None else title_attr
    if fill_bg:
        fill(win, y, x, h, w, T.text)
    put(win, y, x, g.tl + g.h * max(w - 2, 0) + g.tr, attr)
    put(win, y + h - 1, x, g.bl + g.h * max(w - 2, 0) + g.br, attr)
    for yy in range(y + 1, y + h - 1):
        put(win, yy, x, g.v, attr)
        put(win, yy, x + w - 1, g.v, attr)
    if title:
        t = f" {title[: max(w - 4, 0)]} "
        put(win, y, x + 2, t, title_attr)
    return (y + 1, x + 1, h - 2, w - 2)


def frame(win, title: str = "", right: str = "", keys=None) -> tuple[int, int, int, int]:
    """Draw the full-screen chrome.  Returns the content rect (y, x, h, w).

    The bottom border doubles as the classic DOS function-key bar:
        +-- F1 HELP -- F2 LOOKUP -- F9 PAY ----------+
    """
    g = T.g
    h, w = win.getmaxyx()
    fill(win, 0, 0, h, w, T.text)
    if h < 3 or w < 10:
        return (0, 0, h, w)

    left = f"{g.tl}{g.h} {title} " if title else f"{g.tl}{g.h}"
    right_s = f" {right} {g.h}{g.tr}" if right else f"{g.h}{g.tr}"
    mid = max(w - len(left) - len(right_s), 0)
    put(win, 0, 0, left + g.h * mid + right_s, T.bright)

    for y in range(1, h - 1):
        put(win, y, 0, g.v, T.bright)
        put(win, y, w - 1, g.v, T.bright)

    if keys:
        parts = [g.bl + g.h]
        for key, label in keys:
            parts.append(f" {key} {label} {g.h}")
        bar = "".join(parts)
        if len(bar) > w - 2:
            bar = bar[: w - 2]
        put(win, h - 1, 0, bar + g.h * max(w - 1 - len(bar), 0) + g.br, T.bright)
    else:
        put(win, h - 1, 0, g.bl + g.h * max(w - 2, 0) + g.br, T.bright)
    return (1, 1, h - 2, w - 2)


# --------------------------------------------------------------------------- #
#  Small widgets
# --------------------------------------------------------------------------- #
def label_value(win, y: int, x: int, label: str, value: str, label_w: int = 12,
                attr: int | None = None, value_attr: int | None = None) -> None:
    attr = T.text if attr is None else attr
    value_attr = T.bright if value_attr is None else value_attr
    put(win, y, x, label.ljust(label_w)[:label_w], attr)
    put(win, y, x + label_w, value, value_attr)


def key_value_row(win, y: int, x: int, width: int, label: str, value: str,
                  attr: int | None = None, value_attr: int | None = None) -> None:
    attr = T.text if attr is None else attr
    value_attr = T.bright if value_attr is None else value_attr
    put(win, y, x, label, attr)
    put(win, y, x + max(width - len(value), 0), value, value_attr)


def field(win, y: int, x: int, width: int, value: str, focused: bool = False,
          label: str = "", label_w: int = 0, mask: bool = False) -> None:
    """Draw a one-line input field, optionally with a label to its left."""
    if label:
        put(win, y, x, label.ljust(label_w)[:label_w], T.text)
        x += label_w
    shown = ("*" * len(value)) if mask else value
    shown = shown[:width]
    if focused:
        put(win, y, x, "[" + shown.ljust(width - 2) + "]", T.inv)
    else:
        put(win, y, x, " " + shown.ljust(width - 2) + " ", T.text)


def bar(win, y: int, x: int, width: int, fraction: float, attr: int | None = None) -> None:
    attr = T.bright if attr is None else attr
    filled = int(max(0.0, min(fraction, 1.0)) * width)
    put(win, y, x, T.g.block * filled, attr)
    put(win, y, x + filled, T.g.shade * (width - filled), T.dim)


def dialog(win, title: str, lines: list[str], width: int | None = None,
           hint: str = "") -> tuple[int, int, int, int]:
    """Draw a centred modal box.  Returns its outer rect (y, x, h, w)."""
    maxy, maxx = win.getmaxyx()
    body = list(lines)
    if hint:
        body.append("")
        body.append(hint)
    content_w = max([len(s) for s in body] + [len(title) + 4, 20])
    w = min(width or (content_w + 6), maxx - 4)
    h = min(len(body) + 4, maxy - 2)
    y = max((maxy - h) // 2, 0)
    x = max((maxx - w) // 2, 0)
    shadow(win, y, x, h, w)
    box(win, y, x, h, w, title=title)
    for i, line in enumerate(body):
        if i + 1 >= h - 2:
            break
        center(win, y + 1 + i, line, T.text, x0=x + 1, width=w - 2)
    return (y, x, h, w)
