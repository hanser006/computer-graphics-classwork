"""Character generator: hand-authored 5x7 bitmap ROM for Latin + a rasterized
CJK bitmap cache for the Chinese interface.

Every label in the game is drawn from bitmaps here.  ASCII glyphs are 7 rows of
5 bits authored by hand; scaling replicates each bit as a filled square through
the scan-line rectangle primitive.  CJK glyphs are rasterized once from a system
CJK font into 1-bit run tables and then blitted by the very same pixel
rectangles, so nothing in the renderer depends on a font library.
"""
from __future__ import annotations

import os
from functools import lru_cache

_RAW: dict[str, str] = {
    " ": "00000/00000/00000/00000/00000/00000/00000",
    "A": "01110/10001/10001/11111/10001/10001/10001",
    "B": "11110/10001/10001/11110/10001/10001/11110",
    "C": "01110/10001/10000/10000/10000/10001/01110",
    "D": "11110/10001/10001/10001/10001/10001/11110",
    "E": "11111/10000/10000/11110/10000/10000/11111",
    "F": "11111/10000/10000/11110/10000/10000/10000",
    "G": "01110/10001/10000/10111/10001/10001/01111",
    "H": "10001/10001/10001/11111/10001/10001/10001",
    "I": "01110/00100/00100/00100/00100/00100/01110",
    "J": "00111/00010/00010/00010/00010/10010/01100",
    "K": "10001/10010/10100/11000/10100/10010/10001",
    "L": "10000/10000/10000/10000/10000/10000/11111",
    "M": "10001/11011/10101/10101/10001/10001/10001",
    "N": "10001/11001/10101/10011/10001/10001/10001",
    "O": "01110/10001/10001/10001/10001/10001/01110",
    "P": "11110/10001/10001/11110/10000/10000/10000",
    "Q": "01110/10001/10001/10001/10101/10010/01101",
    "R": "11110/10001/10001/11110/10100/10010/10001",
    "S": "01111/10000/10000/01110/00001/00001/11110",
    "T": "11111/00100/00100/00100/00100/00100/00100",
    "U": "10001/10001/10001/10001/10001/10001/01110",
    "V": "10001/10001/10001/10001/10001/01010/00100",
    "W": "10001/10001/10001/10101/10101/10101/01010",
    "X": "10001/10001/01010/00100/01010/10001/10001",
    "Y": "10001/10001/01010/00100/00100/00100/00100",
    "Z": "11111/00001/00010/00100/01000/10000/11111",
    "0": "01110/10001/10011/10101/11001/10001/01110",
    "1": "00100/01100/00100/00100/00100/00100/01110",
    "2": "01110/10001/00001/00010/00100/01000/11111",
    "3": "11110/00001/00001/01110/00001/00001/11110",
    "4": "00010/00110/01010/10010/11111/00010/00010",
    "5": "11111/10000/11110/00001/00001/10001/01110",
    "6": "00110/01000/10000/11110/10001/10001/01110",
    "7": "11111/00001/00010/00100/01000/01000/01000",
    "8": "01110/10001/10001/01110/10001/10001/01110",
    "9": "01110/10001/10001/01111/00001/00010/01100",
    ".": "00000/00000/00000/00000/00000/00110/00110",
    ",": "00000/00000/00000/00000/00110/00100/01000",
    ":": "00000/00110/00110/00000/00110/00110/00000",
    ";": "00000/00110/00110/00000/00110/00100/01000",
    "-": "00000/00000/00000/11111/00000/00000/00000",
    "+": "00000/00100/00100/11111/00100/00100/00000",
    "/": "00001/00001/00010/00100/01000/10000/10000",
    "\\": "10000/10000/01000/00100/00010/00001/00001",
    "[": "01110/01000/01000/01000/01000/01000/01110",
    "]": "01110/00010/00010/00010/00010/00010/01110",
    "(": "00010/00100/01000/01000/01000/00100/00010",
    ")": "01000/00100/00010/00010/00010/00100/01000",
    "<": "00010/00100/01000/10000/01000/00100/00010",
    ">": "01000/00100/00010/00001/00010/00100/01000",
    "=": "00000/00000/11111/00000/11111/00000/00000",
    "!": "00100/00100/00100/00100/00100/00000/00100",
    "?": "01110/10001/00001/00010/00100/00000/00100",
    "_": "00000/00000/00000/00000/00000/00000/11111",
    "'": "00100/00100/01000/00000/00000/00000/00000",
    '"': "01010/01010/01010/00000/00000/00000/00000",
    "#": "01010/01010/11111/01010/11111/01010/01010",
    "%": "11001/11010/00010/00100/01000/01011/10011",
    "*": "00000/10101/01110/11111/01110/10101/00000",
    "&": "01100/10010/10100/01000/10101/10010/01101",
    "@": "01110/10001/10111/10101/10111/10000/01110",
    "|": "00100/00100/00100/00100/00100/00100/00100",
    # Extra control glyphs used for arrows / diamonds.
    "\x01": "00010/00100/01000/11111/01000/00100/00010",
    "\x02": "01000/00100/00010/11111/00010/00100/01000",
    "\x03": "00100/01110/10101/00100/00100/00100/00100",
    "\x04": "00100/00100/00100/00100/10101/01110/00100",
    "\x05": "00100/01110/11111/11111/11111/01110/00100",
}

GLYPHS: dict[str, tuple[str, ...]] = {
    ch: tuple(rows.split("/")) for ch, rows in _RAW.items()
}

GLYPH_W = 5
GLYPH_H = 7
ADVANCE = 6  # 5 columns + 1 column gap


def has_glyph(ch: str) -> bool:
    if len(ch) != 1:
        return False
    if ch.upper() in GLYPHS:
        return True
    return is_wide(ch) and _cjk_glyph(ch, 14) is not None


# ---------------------------------------------------------------------------
# CJK bitmap cache (system font -> 1-bit glyph runs -> pixel rectangles)
# ---------------------------------------------------------------------------
_SMALL_CJK_FONTS = (
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/Dengb.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)
_BIG_CJK_FONTS = (
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/Dengb.ttf",
    "C:/Windows/Fonts/simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)
# Punctuation below U+2E80 that is still typeset as a full-width CJK cell.
_WIDE_PUNCT = set("·—…‘’“”→←↑↓×√•、。，：；！？（）《》「」【】")

_font_cache: dict[tuple[str, int], object] = {}
_cjk_path: dict[str, str | None] = {}


def is_wide(ch: str) -> bool:
    """True when the character belongs to the CJK / full-width bitmap path."""
    return ord(ch) >= 0x2E80 or ch in _WIDE_PUNCT


def cjk_pixel_size(scale: int) -> int:
    """Pixel height of CJK glyphs for a given Latin ROM scale (min 14 px)."""
    scale = max(1, int(scale))
    return 14 if scale <= 2 else 7 * scale


def _load_cjk_font(size: int):
    key = "big" if size > 16 else "small"
    if key not in _cjk_path:
        found = None
        for p in (_BIG_CJK_FONTS if key == "big" else _SMALL_CJK_FONTS):
            if os.path.exists(p):
                found = p
                break
        _cjk_path[key] = found
    path = _cjk_path[key]
    if path is None:
        return None
    fkey = (path, size)
    if fkey not in _font_cache:
        try:
            from PIL import ImageFont
            _font_cache[fkey] = ImageFont.truetype(path, size)
        except Exception:
            _font_cache[fkey] = None
    return _font_cache[fkey]


@lru_cache(maxsize=4096)
def _cjk_glyph(ch: str, size: int):
    """Rasterize one CJK glyph to (ink_w, ink_h, runs); None when unavailable.

    runs are horizontal pixel spans (row, start_col, length) relative to the
    glyph's ink box, exactly like the ROM glyphs.
    """
    font = _load_cjk_font(size)
    if font is None:
        return None
    try:
        from PIL import Image, ImageDraw
        x0, y0, x1, y1 = font.getbbox(ch)
    except Exception:
        return None
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return (0, 0, ())
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).text((-x0, -y0), ch, font=font, fill=255)
    px = img.load()
    runs: list[tuple[int, int, int]] = []
    for ry in range(h):
        col = 0
        while col < w:
            if px[col, ry] >= 110:
                start = col
                while col < w and px[col, ry] >= 110:
                    col += 1
                runs.append((ry, start, col - start))
            else:
                col += 1
    if not runs:
        return (0, 0, ())
    return (w, h, tuple(runs))


@lru_cache(maxsize=2048)
def _layout(text: str, scale: int, spacing: int):
    """Lay out a string as cells: (kind, ch, x, advance, ink_w, ink_h)."""
    latin_step = (ADVANCE + (spacing - 1)) * scale
    csize = cjk_pixel_size(scale)
    tracking = 1 if csize <= 24 else 2
    cells: list[tuple[str, str, int, int, int, int]] = []
    x = 0
    for ch in text:
        if is_wide(ch):
            g = _cjk_glyph(ch, csize)
            if g is None:
                # no CJK font on this machine: degrade to the ROM '?' glyph
                cells.append(("latin", "?", x, latin_step, GLYPH_W * scale, GLYPH_H * scale))
                x += latin_step
            else:
                gw, gh, _runs = g
                adv = max(csize, gw) + tracking
                cells.append(("cjk", ch, x, adv, gw, gh))
                x += adv
        else:
            up = ch.upper()
            if up not in GLYPHS:
                up = "?"
            cells.append(("latin", up, x, latin_step, GLYPH_W * scale, GLYPH_H * scale))
            x += latin_step
    if not cells:
        return (), 0, csize
    last = cells[-1]
    total = last[2] + last[4]
    return tuple(cells), total, csize


def text_width(text: str, scale: int = 1, spacing: int = 1) -> int:
    if not text:
        return 0
    return _layout(text.upper(), max(1, int(scale)), max(1, int(spacing)))[1]


@lru_cache(maxsize=2048)
def _glyph_runs(ch: str, scale: int) -> tuple[tuple[int, int, int], ...]:
    """Horizontal runs of lit pixels for one ROM glyph: (row, start_col, length)."""
    rows = GLYPHS.get(ch, GLYPHS["?"])
    runs: list[tuple[int, int, int]] = []
    for ry, row in enumerate(rows):
        col = 0
        while col < GLYPH_W:
            if row[col] == "1":
                start = col
                while col < GLYPH_W and row[col] == "1":
                    col += 1
                runs.append((ry, start, col - start))
            else:
                col += 1
    return tuple(runs)


def draw_text(
    fb,
    x: float, y: float, text: str, color: tuple[int, int, int],
    scale: int = 1, align: str = "left", alpha: float = 1.0,
    shadow: tuple[int, int, int] | None = None, shadow_off: tuple[int, int] | None = None,
    spacing: int = 1,
) -> int:
    """Draw mixed Latin/CJK text.  Returns the logical x coordinate after the text."""
    s = getattr(fb, "scale", 1.0)
    text = text.upper()
    # Work in physical pixels so glyphs stay sharp at higher render scales.
    scale = max(1, int(round(scale * s)))
    spacing = max(1, int(round(spacing * s)))
    cells, total_w, csize = _layout(text, scale, spacing)
    x0 = float(x) * s
    if align == "center":
        x0 -= total_w / 2.0
    elif align == "right":
        x0 -= total_w
    ix, iy = int(round(x0)), int(round(y * s))

    px_arr = fb.px
    fh, fw = fb.h, fb.w
    latin_h = GLYPH_H * scale

    def paint(ox: int, oy: int, col, a: float) -> None:
        opaque = a >= 0.999
        for kind, ch, cx, _adv, _iw, ih in cells:
            gx = ox + cx
            if kind == "latin":
                if opaque:
                    for ry, c0, ln in _glyph_runs(ch, scale):
                        y0 = oy + ry * scale
                        y1 = y0 + scale
                        if y1 <= 0 or y0 >= fh:
                            continue
                        rx0 = gx + c0 * scale
                        rx1 = rx0 + ln * scale
                        if rx1 <= 0 or rx0 >= fw:
                            continue
                        px_arr[max(0, y0):min(fh, y1), max(0, rx0):min(fw, rx1)] = col
                else:
                    for ry, c0, ln in _glyph_runs(ch, scale):
                        fb._fill_rect(gx + c0 * scale, oy + ry * scale, ln * scale, scale, col, a)
            else:
                g = _cjk_glyph(ch, csize)
                if not g or not g[2]:
                    continue
                top = oy + max(0, (latin_h - ih) // 2)
                if opaque:
                    for ry, c0, ln in g[2]:
                        y0 = top + ry
                        if y0 < 0 or y0 >= fh:
                            continue
                        rx0 = gx + c0
                        rx1 = rx0 + ln
                        if rx1 <= 0 or rx0 >= fw:
                            continue
                        px_arr[y0, max(0, rx0):min(fw, rx1)] = col
                else:
                    for ry, c0, ln in g[2]:
                        fb._fill_rect(gx + c0, top + ry, ln, 1, col, a)

    if shadow is not None:
        off = shadow_off if shadow_off is not None else (scale, scale)
        ox, oy = (int(round(off[0] * s)), int(round(off[1] * s)))
        paint(ix + ox, iy + oy, shadow, alpha)
    paint(ix, iy, color, alpha)
    return int(round((x0 + total_w) / s))


def wrap_text(text: str, max_chars: int) -> list[str]:
    """Simple word wrap for the bitmap font (uppercase, spaces)."""
    words = text.upper().split(" ")
    lines: list[str] = []
    cur = ""
    for word in words:
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= max_chars:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines
