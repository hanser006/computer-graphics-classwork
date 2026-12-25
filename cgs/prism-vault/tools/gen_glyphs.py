"""Offline CJK glyph atlas generator (development tool only).

Pre-rasterizes every wide character used in ``prism/*.py`` at every runtime size
into ``prism/glyphs.dat`` (zlib + marshal).  Gameplay then loads only stdlib
data and never imports Pillow / FreeType, eliminating native heap crashes from
``_imagingft.pyd`` during story page transitions or button rendering.

Regenerate after changing any Chinese UI text:
    python tools/gen_glyphs.py
"""
from __future__ import annotations

import glob
import marshal
import os
import sys
import zlib

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from prism.font import _BIG_CJK_FONTS, _SMALL_CJK_FONTS, cjk_pixel_size, is_wide  # noqa: E402

OUT = os.path.join(HERE, "prism", "glyphs.dat")
# Cover every physical scale reachable from label scale 1..10 at window scales
# 0.75..2.0 (largest label scale in code is 8 -> physical 16 at fullscreen -> csize 112).
SIZES = sorted({cjk_pixel_size(k) for k in range(1, 21)})


def pick_font(size: int):
    candidates = _BIG_CJK_FONTS if size > 16 else _SMALL_CJK_FONTS
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def main() -> int:
    from PIL import Image, ImageDraw, ImageFont

    chars = set()
    for path in glob.glob(os.path.join(HERE, "prism", "*.py")):
        with open(path, encoding="utf-8") as f:
            for ch in f.read():
                if is_wide(ch) and not ch.isspace():
                    chars.add(ch)
    if not chars:
        raise RuntimeError("no CJK characters found")

    atlas: dict[tuple[str, int], tuple[int, int, tuple]] = {}
    ref_top: dict[int, int] = {}
    for size in SIZES:
        font_path = pick_font(size)
        if font_path is None:
            raise RuntimeError(f"no CJK font found for size {size}")
        font = ImageFont.truetype(font_path, size)
        ref_top[size] = int(font.getbbox("国")[1])
        W, H = size + max(2, size // 10), int(round(size * 1.32)) + 2
        for ch in chars:
            img = Image.new("L", (W, H), 0)
            ImageDraw.Draw(img).text((0, 0), ch, font=font, fill=255)
            data = img.tobytes()
            assert len(data) == W * H
            runs: list[tuple[int, int, int]] = []
            for ry in range(H):
                row = ry * W
                col = 0
                while col < W:
                    if data[row + col] >= 110:
                        start = col
                        while col < W and data[row + col] >= 110:
                            col += 1
                        runs.append((ry, start, col - start))
                    else:
                        col += 1
            atlas[(ch, size)] = (W, H, tuple(runs))

    blob = zlib.compress(marshal.dumps({"ref_top": ref_top, "glyphs": atlas}), 9)
    with open(OUT, "wb") as f:
        f.write(blob)
    print(f"wrote {OUT}: {len(chars)} chars x {len(SIZES)} sizes = {len(atlas)} glyphs, {len(blob)/1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
