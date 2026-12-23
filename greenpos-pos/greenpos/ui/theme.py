"""The green-screen look: colour pairs, glyphs and screen attributes."""

from __future__ import annotations

import curses

# Colour pair numbers
PAIR_TEXT = 1
PAIR_INV = 2
PAIR_BRIGHT = 3
PAIR_DIM = 4
PAIR_SHADOW = 5


class Glyphs:
    """Box drawing characters with an ASCII fallback for odd terminals."""

    def __init__(self, ascii_mode: bool = False) -> None:
        self.ascii = ascii_mode
        if ascii_mode:
            self.tl = self.tr = self.bl = self.br = "+"
            self.h = "-"
            self.v = "|"
            self.lt = self.rt = self.tt = self.bt = self.x = "+"
            self.block = "#"
            self.shade = ":"
            self.dot = "."
            self.arrow_l = "<"
            self.arrow_r = ">"
            self.arrow_u = "^"
            self.arrow_d = "v"
            self.bullet = "*"
            self.check = "X"
            self.tick = "'"
            self.ellipsis = "..."
        else:
            self.tl, self.tr, self.bl, self.br = "\u250c", "\u2510", "\u2514", "\u2518"
            self.h, self.v = "\u2500", "\u2502"
            self.lt, self.rt, self.tt, self.bt, self.x = (
                "\u251c", "\u2524", "\u252c", "\u2534", "\u253c",
            )
            self.block = "\u2588"
            self.shade = "\u2591"
            self.dot = "\u00b7"
            self.arrow_l = "\u25c4"
            self.arrow_r = "\u25ba"
            self.arrow_u = "\u25b2"
            self.arrow_d = "\u25bc"
            self.bullet = "\u2022"
            self.check = "\u25a0"
            self.tick = "\u00b4"
            self.ellipsis = "\u2026"


# Fallback translation used if the console cannot encode a glyph.
_ASCII_MAP = {
    "\u2500": "-", "\u2502": "|", "\u250c": "+", "\u2510": "+", "\u2514": "+",
    "\u2518": "+", "\u251c": "+", "\u2524": "+", "\u252c": "+", "\u2534": "+",
    "\u253c": "+", "\u2588": "#", "\u2591": ":", "\u2592": ":", "\u2593": "#",
    "\u00b7": ".", "\u25c4": "<", "\u25ba": ">", "\u25b2": "^", "\u25bc": "v",
    "\u2022": "*", "\u25a0": "#", "\u00b4": "'", "\u2026": "...", "\u2550": "=",
    "\u2551": "|", "\u2554": "+", "\u2557": "+", "\u255a": "+", "\u255d": "+",
    "\u2514": "+", "\u2192": "->", "\u2190": "<-",
}


class Theme:
    """Holds the curses attributes for the green phosphor palette."""

    def __init__(self) -> None:
        self.g = Glyphs(False)
        self.text = 0
        self.bright = 0
        self.inv = 0
        self.dim = 0
        self.shadow = 0
        self.ready = False

    def init(self, ascii_mode: bool = False) -> None:
        self.g = Glyphs(ascii_mode)
        try:
            curses.start_color()
            curses.use_default_colors()
            bg = -1
        except curses.error:
            bg = curses.COLOR_BLACK
        try:
            curses.init_pair(PAIR_TEXT, curses.COLOR_GREEN, bg)
            curses.init_pair(PAIR_INV, curses.COLOR_BLACK, curses.COLOR_GREEN)
            curses.init_pair(PAIR_BRIGHT, curses.COLOR_GREEN, bg)
            curses.init_pair(PAIR_DIM, curses.COLOR_GREEN, bg)
            curses.init_pair(PAIR_SHADOW, curses.COLOR_BLACK, curses.COLOR_BLACK)
            self.text = curses.color_pair(PAIR_TEXT)
            self.bright = curses.color_pair(PAIR_BRIGHT) | curses.A_BOLD
            self.inv = curses.color_pair(PAIR_INV) | curses.A_BOLD
            self.dim = curses.color_pair(PAIR_DIM) | curses.A_DIM
            self.shadow = curses.color_pair(PAIR_SHADOW)
        except curses.error:
            self.text = curses.A_NORMAL
            self.bright = curses.A_BOLD
            self.inv = curses.A_REVERSE
            self.dim = curses.A_DIM
            self.shadow = curses.A_NORMAL
        self.ready = True


T = Theme()


def ascii_fallback(text: str) -> str:
    return "".join(_ASCII_MAP.get(ch, ch if ord(ch) < 128 else "?") for ch in text)
