"""Drive GREENPOS in a pseudo-terminal and render the screens to PNG.

This is a development/QA tool: it launches the real TUI, sends real key
sequences, captures the terminal with pyte and paints the result with PIL
so the green-screen look can be checked without a Windows machine.

Usage:  python tools/render_screens.py [--out ../screenshots] [--cols 80] [--rows 25]
"""

from __future__ import annotations

import argparse
import fcntl
import os
import pty
import select
import struct
import sys
import termios
import time
from pathlib import Path

import pyte
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]

KEYS = {
    "F1": "\x1bOP", "F2": "\x1bOQ", "F3": "\x1bOR", "F4": "\x1bOS",
    "F5": "\x1b[15~", "F6": "\x1b[17~", "F9": "\x1b[20~", "F10": "\x1b[21~",
    "UP": "\x1bOA", "DOWN": "\x1bOB", "LEFT": "\x1bOD", "RIGHT": "\x1bOC",
    "PGUP": "\x1b[5~", "PGDN": "\x1b[6~", "ENTER": "\r", "ESC": "\x1b",
    "TAB": "\t", "BS": "\x7f",
}

# palette
BG = (6, 12, 6)
GREEN = (51, 255, 51)
GREEN_DIM = (26, 130, 26)
BLACK = (4, 8, 4)


class CaptureScreen(pyte.Screen):
    """pyte.Screen plus the REP (CSI n b) sequence ncurses uses for runs."""

    def repeat_characters(self, count: int = 1) -> None:
        count = max(1, int(count))
        y, x = self.cursor.y, self.cursor.x
        if x <= 0 or y >= self.lines:
            return
        cell = self.buffer[y][x - 1]
        for _ in range(count):
            if self.cursor.x >= self.columns:
                break
            self.buffer[y][self.cursor.x] = cell
            self.cursor.x += 1


pyte.streams.Stream.csi["b"] = "repeat_characters"


class Session:
    def __init__(self, cols: int, rows: int, db_path: Path, extra: list[str] | None = None):
        self.cols, self.rows = cols, rows
        self.screen = CaptureScreen(cols, rows)
        self.stream = pyte.ByteStream(self.screen)
        env = dict(os.environ)
        env.update({
            "TERM": "xterm-256color",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "GREENPOS_HOME": str(db_path.parent),
            "PYTHONPATH": str(ROOT),
        })
        argv = [sys.executable, "-m", "greenpos", "--db", str(db_path), "--seed"]
        argv += extra or []
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.update(env)
            os.execvpe(argv[0], argv, env)
        self.pid, self.fd = pid, fd
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.read_for(0.5)

    def read_for(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if not r:
                continue
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                break
            if not data:
                break
            self.stream.feed(data)

    def send(self, *keys: str, wait: float = 0.3) -> None:
        for key in keys:
            os.write(self.fd, KEYS.get(key, key).encode())
            time.sleep(0.02)
        self.read_for(wait)

    def text(self) -> list[str]:
        return [line.rstrip() for line in self.screen.display]

    def close(self) -> None:
        try:
            os.write(self.fd, b"\x1b")
            time.sleep(0.1)
            os.close(self.fd)
        except OSError:
            pass
        try:
            os.waitpid(self.pid, 0)
        except OSError:
            pass


def _font(size: int):
    for name in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ):
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def render_png(screen: pyte.Screen, out_path: Path, font_size: int = 17,
               crt: bool = True) -> None:
    font = _font(font_size)
    cell_w = int(round(font.getlength("M")))
    cell_h = int(round(font_size * 1.28))
    pad = 14
    width = cell_w * screen.columns + pad * 2
    height = cell_h * screen.lines + pad * 2
    img = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(img)

    for y in range(screen.lines):
        row = screen.buffer[y]
        for x in range(screen.columns):
            ch = row[x]
            data = ch.data
            if not data:
                continue
            fg = GREEN if ch.fg in ("green", "default", "brightgreen") else GREEN
            bg = None
            if ch.bg == "green":
                bg = GREEN
                fg = BLACK
            elif ch.bg not in ("default", "black"):
                bg = GREEN_DIM
                fg = BLACK
            px, py = pad + x * cell_w, pad + y * cell_h
            if bg:
                draw.rectangle([px, py, px + cell_w - 1, py + cell_h - 1], fill=bg)
            if data != " ":
                dim = ch.fg == "green" and False
                draw.text((px, py), data, font=font, fill=fg)

    if crt:
        img = _crt_effect(img)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def _crt_effect(img: Image.Image) -> Image.Image:
    w, h = img.size
    # scanlines
    overlay = Image.new("RGB", (w, h), (0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(0, h, 3):
        od.line([(0, y), (w, y)], fill=(0, 0, 0))
    img = Image.blend(img, overlay, 0.18)
    # soft phosphor glow
    glow = img.filter(ImageFilter.GaussianBlur(2.2))
    img = Image.blend(img, glow, 0.22)
    # vignette
    vig = Image.new("L", (w, h), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-w * 0.25, -h * 0.35, w * 1.25, h * 1.35], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(60))
    dark = Image.new("RGB", (w, h), (0, 0, 0))
    img = Image.composite(img, dark, vig.point(lambda v: int(v * 0.85 + 38)))
    return img


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT.parent / "screenshots"))
    ap.add_argument("--cols", type=int, default=80)
    ap.add_argument("--rows", type=int, default=25)
    ap.add_argument("--tmp", default="/tmp/greenpos-shots")
    args = ap.parse_args()

    out = Path(args.out)
    tmp = Path(args.tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    for f in tmp.glob("greenpos.db*"):
        f.unlink()

    shots: list[tuple[str, list[str]]] = []
    s = Session(args.cols, args.rows, tmp / "greenpos.db")

    # 1. boot splash
    s.read_for(2.2)
    shots.append(("01-boot", s.text()))
    render_png(s.screen, out / "01-boot.png")

    s.send("ENTER", wait=0.5)
    shots.append(("02-login", s.text()))
    render_png(s.screen, out / "02-login.png")

    s.send("1", "2", "3", "4", "ENTER", wait=0.6)
    shots.append(("03-menu", s.text()))
    render_png(s.screen, out / "03-menu.png")

    s.send("1", wait=0.5)
    s.send("1", "0", "0", "1", "ENTER", wait=0.3)
    s.send("3", "*", "1", "0", "0", "6", "ENTER", wait=0.3)
    s.send("1", "0", "2", "2", "ENTER", wait=0.3)
    s.send("1", "0", "1", "9", "ENTER", wait=0.4)
    shots.append(("04-register", s.text()))
    render_png(s.screen, out / "04-register.png")

    s.send("F2", wait=0.4)
    s.send("c", "h", wait=0.4)
    shots.append(("05-lookup", s.text()))
    render_png(s.screen, out / "05-lookup.png")
    s.send("ESC", wait=0.3)

    s.send("F9", wait=0.5)
    s.send("5", "0", wait=0.3)
    shots.append(("06-payment", s.text()))
    render_png(s.screen, out / "06-payment.png")

    s.send("ENTER", wait=0.7)
    shots.append(("07-receipt", s.text()))
    render_png(s.screen, out / "07-receipt.png")

    s.send("ENTER", wait=0.4)   # back to register
    s.send("F10", wait=0.4)     # back to menu
    s.send("2", wait=0.5)       # product file
    shots.append(("08-products", s.text()))
    render_png(s.screen, out / "08-products.png")
    s.send("ENTER", wait=0.5)   # edit the highlighted product
    shots.append(("08b-product-edit", s.text()))
    render_png(s.screen, out / "08b-product-edit.png")
    s.send("ESC", wait=0.3)
    s.send("ESC", wait=0.4)

    s.send("3", wait=0.5)       # reports menu
    shots.append(("09-reports-menu", s.text()))
    render_png(s.screen, out / "09-reports-menu.png")
    s.send("ENTER", wait=0.5)   # X report
    shots.append(("10-x-report", s.text()))
    render_png(s.screen, out / "10-x-report.png")
    s.send("ESC", wait=0.3)
    s.send("DOWN", "ENTER", wait=0.5)  # Z report
    shots.append(("11-z-report", s.text()))
    render_png(s.screen, out / "11-z-report.png")
    s.send("ESC", wait=0.3, )
    s.send("ESC", wait=0.4)

    s.send("4", wait=0.5)       # settings
    shots.append(("12-settings", s.text()))
    render_png(s.screen, out / "12-settings.png")
    s.send("ENTER", wait=0.5)   # store details form
    shots.append(("12b-store-details", s.text()))
    render_png(s.screen, out / "12b-store-details.png")
    s.send("ESC", wait=0.3)
    s.send("ESC", wait=0.3)

    s.send("5", wait=0.5)       # help
    shots.append(("13-help", s.text()))
    render_png(s.screen, out / "13-help.png")
    s.send("ESC", wait=0.3)
    s.send("7", wait=0.4)       # exit

    s.close()

    # text dumps for diffing / inspection
    dump = out / "screens.txt"
    with dump.open("w", encoding="utf-8") as fh:
        for name, lines in shots:
            fh.write(f"===== {name} =====\n")
            fh.write("\n".join(lines) + "\n\n")
    print(f"wrote {len(shots)} screens to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
