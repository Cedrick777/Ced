"""Draws the pet in the terminal with half-block characters.

Two vertical pixels share one character cell -- upper half foreground, lower
half background -- so a terminal shows the frame at its true aspect ratio.
"""

from __future__ import annotations

import shutil
import sys

from PIL import Image

from .base import Display

HALF = "▀"  # upper half block
HOME = "\x1b[H"
CLEAR = "\x1b[2J"
RESET = "\x1b[0m"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"


class TerminalDisplay(Display):
    banner = "drawing in this terminal (ctrl-c to stop)"

    def __init__(self, config, columns: int | None = None, stream=None):
        super().__init__(config)
        self.stream = stream or sys.stdout
        self.columns = columns
        self._started = False

    def _target(self) -> tuple[int, int]:
        width, height = self.size
        cols = self.columns or min(width, max(20, shutil.get_terminal_size((80, 24)).columns - 2))
        rows = max(2, int(round(cols * height / width / 2)) * 2)
        return cols, rows

    def to_text(self, img: Image.Image) -> str:
        cols, rows = self._target()
        small = self.prepare(img).convert("RGB").resize((cols, rows), Image.NEAREST)
        pixels = small.load()
        lines = []
        for y in range(0, rows - 1, 2):
            parts = []
            for x in range(cols):
                tr, tg, tb = pixels[x, y]
                br, bg, bb = pixels[x, y + 1]
                parts.append(f"\x1b[38;2;{tr};{tg};{tb}m\x1b[48;2;{br};{bg};{bb}m{HALF}")
            lines.append("".join(parts) + RESET)
        return "\n".join(lines)

    def show(self, img: Image.Image) -> None:
        if not self._started:
            self.stream.write(CLEAR + HIDE_CURSOR)
            self._started = True
        self.stream.write(HOME + self.to_text(img) + "\n")
        self.stream.flush()

    def close(self) -> None:
        if self._started:
            self.stream.write(SHOW_CURSOR + RESET + "\n")
            self.stream.flush()
