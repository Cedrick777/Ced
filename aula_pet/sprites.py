"""Pixel art, drawn as text.

Every sprite here is a grid of characters that maps to a palette. Nothing is
loaded from disk, so the whole pet is one `pip install Pillow` away from
running, and the art scales to whatever resolution the keyboard's panel turns
out to be (it's blown up with nearest-neighbour, so it stays crisp pixel art
instead of going blurry).

A tiny 3x5 font lives here too. Pillow's built-in font is a 6x11 bitmap that
turns to mush on a screen this small, and shipping a TTF would mean shipping a
binary blob -- 45 glyphs of text art is cheaper and sharper.
"""

from __future__ import annotations

from PIL import Image

# --------------------------------------------------------------------- colors

PALETTE = {
    ".": None,                 # transparent
    "o": (32, 28, 48),         # outline
    "b": (126, 217, 150),      # body
    "s": (86, 173, 112),       # body shade
    "l": (176, 240, 190),      # body highlight
    "p": (240, 150, 176),      # pink (cheeks, feet)
    "w": (250, 250, 255),      # white
    "d": (92, 62, 40),         # dark brown
    "m": (140, 96, 60),        # mid brown
    "g": (150, 150, 170),      # ghost grey
}

#: Each life stage gets its own body colour so growing up is visible at a glance.
STAGE_COLORS = {
    "EGG": {"b": (236, 226, 200), "s": (200, 188, 158), "l": (252, 246, 226)},
    "BABY": {"b": (146, 226, 168), "s": (98, 182, 124), "l": (196, 246, 208)},
    "CHILD": {"b": (126, 210, 232), "s": (84, 166, 194), "l": (188, 236, 248)},
    "TEEN": {"b": (176, 166, 240), "s": (128, 118, 200), "l": (218, 212, 252)},
    "ADULT": {"b": (246, 198, 120), "s": (206, 154, 78), "l": (252, 228, 176)},
}


def _grid(art: str) -> list[str]:
    """Split a block of sprite text into rows, checking it's a rectangle."""
    rows = [line for line in art.strip("\n").split("\n")]
    widths = {len(r) for r in rows}
    if len(widths) != 1:
        raise ValueError(f"ragged sprite: row widths {sorted(widths)}")
    return rows


# ----------------------------------------------------------------------- bodies

EGG = _grid("""
....oooo....
..oobbbboo..
.obbbbbbbbo.
.obbblbbbbo.
obbbbbbbbbbo
obbbbbbbbbbo
obbssbbbbbbo
obbssbbssbbo
obbbbbbssbbo
obbbbbbbbbbo
.obbbbbbbbo.
.obbbbbbbbo.
..oobbbboo..
....oooo....
""")

BABY = _grid("""
....oooo....
..oobbbboo..
.obbbbbbbbo.
obbbbbbbbbbo
obbbbbbbbbbo
obbbbbbbbbbo
obbbbbbbbbbo
obbbbbbbbbbo
.obbbbbbbbo.
..oobbbboo..
...oppo.oppo
...oooo.oooo
""")

CHILD = _grid("""
...oo......oo...
..obbo....obbo..
..obbboooobbbo..
.obbbbbbbbbbbbo.
obbbbbbbbbbbbbbo
obbbbbbbbbbbbbbo
obbbbbbbbbbbbbbo
obbbbbbbbbbbbbbo
obbbbbbbbbbbbbbo
obbbbbbbbbbbbbbo
.obbbbbbbbbbbbo.
..obbbbbbbbbbo..
...oobbbbbboo...
..oppo....oppo..
..oooo....oooo..
""")

TEEN = _grid("""
........oo........
.......obbo.......
.......obbo.......
....ooooooooo.....
..oobbbbbbbbbboo..
.obbbbbbbbbbbbbbo.
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
.obbbbbbbbbbbbbbo.
..oobbbbbbbbbboo..
....oppo..oppo....
....oooo..oooo....
""")

ADULT = _grid("""
..oo..........oo..
.obbo........obbo.
.obbbo......obbbo.
..obbboooooobbbo..
..obbbbbbbbbbbbo..
.obbbbbbbbbbbbbbo.
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
obbbbbbbbbbbbbbbbo
obsbbbbbbbbbbbbsbo
obssbbbbbbbbbbssbo
obbbbbbbbbbbbbbbbo
.obbbbbbbbbbbbbbo.
..oobbbbbbbbbboo..
...oppo....oppo...
...oooo....oooo...
""")

GHOST = _grid("""
....oooooo....
..oogggggggo..
.oggggggggggo.
oggggggggggggo
oggggggggggggo
oggggggggggggo
oggggggggggggo
oggggggggggggo
oggggggggggggo
oggggggggggggo
oggggggggggggo
og.ogg.ogg.ogo
o..o.o.o.o..oo
""")

#: sprite, and where the 8x5 face sits inside it (x, y in sprite cells)
BODIES = {
    "EGG": (EGG, None),
    "BABY": (BABY, (2, 3)),
    "CHILD": (CHILD, (4, 4)),
    "TEEN": (TEEN, (5, 6)),
    "ADULT": (ADULT, (5, 6)),
    "GHOST": (GHOST, (3, 3)),
}

# ------------------------------------------------------------------------ faces

FACES = {
    "OK": _grid("""
.oo..oo.
.oo..oo.
........
..oooo..
........
"""),
    "HAPPY": _grid("""
.o....o.
o.o..o.o
........
.oooooo.
..oooo..
"""),
    "SAD": _grid("""
........
.oo..oo.
.oo..oo.
..oooo..
.o....o.
"""),
    "SLEEP": _grid("""
........
ooo..ooo
........
...oo...
........
"""),
    "SICK": _grid("""
........
ooo..ooo
.o....o.
........
.oo.oo..
"""),
    "DEAD": _grid("""
o.o..o.o
.o....o.
o.o..o.o
........
..oooo..
"""),
}

# ------------------------------------------------------------------------ icons

POOP = _grid("""
...dd...
..dmmd..
.dmmmmd.
.dmmmmd.
dmmmmmmd
dddddddd
""")

HEART = _grid("""
.pp.pp.
ppppppp
ppppppp
.ppppp.
..ppp..
...p...
""")

# ------------------------------------------------------------------- 3x5 font

_FONT_SRC = {
    "A": ".#.|#.#|###|#.#|#.#", "B": "##.|#.#|##.|#.#|##.",
    "C": ".##|#..|#..|#..|.##", "D": "##.|#.#|#.#|#.#|##.",
    "E": "###|#..|##.|#..|###", "F": "###|#..|##.|#..|#..",
    "G": ".##|#..|#.#|#.#|.##", "H": "#.#|#.#|###|#.#|#.#",
    "I": "###|.#.|.#.|.#.|###", "J": "..#|..#|..#|#.#|.#.",
    "K": "#.#|#.#|##.|#.#|#.#", "L": "#..|#..|#..|#..|###",
    "M": "#.#|###|###|#.#|#.#", "N": "#.#|##.|###|.##|#.#",
    "O": ".#.|#.#|#.#|#.#|.#.", "P": "##.|#.#|##.|#..|#..",
    "Q": ".#.|#.#|#.#|##.|.##", "R": "##.|#.#|##.|#.#|#.#",
    "S": ".##|#..|.#.|..#|##.", "T": "###|.#.|.#.|.#.|.#.",
    "U": "#.#|#.#|#.#|#.#|.#.", "V": "#.#|#.#|#.#|.#.|.#.",
    "W": "#.#|#.#|###|###|#.#", "X": "#.#|#.#|.#.|#.#|#.#",
    "Y": "#.#|#.#|.#.|.#.|.#.", "Z": "###|..#|.#.|#..|###",
    "0": ".#.|#.#|#.#|#.#|.#.", "1": ".#.|##.|.#.|.#.|###",
    "2": "##.|..#|.#.|#..|###", "3": "##.|..#|.#.|..#|##.",
    "4": "#.#|#.#|###|..#|..#", "5": "###|#..|##.|..#|##.",
    "6": ".##|#..|##.|#.#|.#.", "7": "###|..#|.#.|.#.|.#.",
    "8": ".#.|#.#|.#.|#.#|.#.", "9": ".#.|#.#|.##|..#|##.",
    " ": "...|...|...|...|...", ":": "...|.#.|...|.#.|...",
    "-": "...|...|###|...|...", ".": "...|...|...|...|.#.",
    ",": "...|...|...|.#.|#..", "!": ".#.|.#.|.#.|...|.#.",
    "?": "##.|..#|.#.|...|.#.", "/": "..#|..#|.#.|#..|#..",
    "+": "...|.#.|###|.#.|...", "%": "#.#|..#|.#.|#..|#.#",
    "<": "..#|.#.|#..|.#.|..#", ">": "#..|.#.|..#|.#.|#..",
    "'": ".#.|.#.|...|...|...", "(": "..#|.#.|.#.|.#.|..#",
    ")": "#..|.#.|.#.|.#.|#..", "*": "#.#|.#.|###|.#.|#.#",
}

FONT = {char: art.split("|") for char, art in _FONT_SRC.items()}
GLYPH_W, GLYPH_H = 3, 5

# --------------------------------------------------------------------- drawing


def sprite_image(rows: list[str], palette: dict | None = None) -> Image.Image:
    """Turn a character grid into a 1-pixel-per-cell RGBA image."""
    colors = dict(PALETTE)
    if palette:
        colors.update(palette)
    img = Image.new("RGBA", (len(rows[0]), len(rows)), (0, 0, 0, 0))
    pixels = img.load()
    for y, row in enumerate(rows):
        for x, char in enumerate(row):
            color = colors.get(char)
            if color:
                pixels[x, y] = (*color, 255)
    return img


def scaled(img: Image.Image, scale: int) -> Image.Image:
    if scale == 1:
        return img
    return img.resize((img.width * scale, img.height * scale), Image.NEAREST)


def blit(dst: Image.Image, rows: list[str], x: int, y: int, scale: int = 1,
         palette: dict | None = None) -> None:
    """Draw a sprite onto `dst` at pixel (x, y), respecting transparency."""
    sprite = scaled(sprite_image(rows, palette), scale)
    dst.paste(sprite, (int(x), int(y)), sprite)


def text_size(text: str, scale: int = 1, tracking: int = 1) -> tuple[int, int]:
    if not text:
        return (0, 0)
    width = len(text) * (GLYPH_W + tracking) - tracking
    return (width * scale, GLYPH_H * scale)


def text_image(text: str, color: tuple[int, int, int], scale: int = 1,
               tracking: int = 1) -> Image.Image:
    """Render a string in the built-in 3x5 font."""
    text = text.upper()
    width, height = text_size(text, 1, tracking)
    img = Image.new("RGBA", (max(width, 1), height), (0, 0, 0, 0))
    pixels = img.load()
    for index, char in enumerate(text):
        glyph = FONT.get(char, FONT["?"])
        origin = index * (GLYPH_W + tracking)
        for y, row in enumerate(glyph):
            for x, cell in enumerate(row):
                if cell == "#":
                    pixels[origin + x, y] = (*color, 255)
    return scaled(img, scale)


def draw_text(dst: Image.Image, text: str, x: int, y: int,
              color: tuple[int, int, int], scale: int = 1,
              align: str = "left", tracking: int = 1) -> None:
    img = text_image(text, color, scale, tracking)
    if align == "center":
        x -= img.width // 2
    elif align == "right":
        x -= img.width
    dst.paste(img, (int(x), int(y)), img)
