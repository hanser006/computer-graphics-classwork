"""Generate the deliverable screenshots in docs/screenshots/.

    python tools/make_screenshots.py

* 00_algorithms.png  - a poster sheet exercising every hand-written primitive
* 01..10_*.png       - real game states reached by driving the public input
                        handlers (clicks / keys), not by poking internals;
                        includes the 4 prologue pages (01a-01d), the three
                        seals (core, relay, prism pillar 07b/07c) and the
                        3 epilogue pages (09a-09c) before summary (09_win)
* gl_live.png        - produced separately by `python main.py --gl-test`
"""
from __future__ import annotations

import math
import os
import sys

import glfw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from prism import overlays as O
from prism import theme as T
from prism.font import draw_text
from prism.game import Game
from prism.meshes import draw_icosa
from prism.raster import (
    Framebuffer, clip_line_cohen_sutherland, clip_polygon_sutherland_hodgman,
    lerp_color, midpoint_circle_points,
)
from prism.room import (
    CORE_XY, CORE_Z, PILLAR_XY, PILLAR_Z, PORTAL_Y, PORTAL_Z, RELAY_XY, RELAY_Z,
    RoomRenderer,
)
from prism.transform import IsoProjector, euler_core_matrix

OUT = os.path.join(ROOT, "docs", "screenshots")


# --------------------------------------------------------------------------- poster
def _panel(fb: Framebuffer, x: int, y: int, w: int, h: int, index: str, title: str, caption: str) -> None:
    fb.chamfer_polygon(x, y, w, h, cut=14, fill=T.PANEL, border=T.PANEL_EDGE, border_width=1, fill2=T.PANEL_DEEP)
    # corner accents
    fb.line(x + 14, y, x + 64, y, T.CYAN_DIM, 2, caps=False)
    fb.line(x, y + 14, x, y + 54, T.CYAN_DIM, 2, caps=False)
    draw_text(fb, x + 18, y + 14, index, T.AMBER, 1)
    draw_text(fb, x + 38, y + 14, title, T.CYAN, 1)
    fb.hline(x + 18, x + w - 19, y + 28, T.CYAN_DARK)
    draw_text(fb, x + 18, y + h - 24, caption, T.MUTED, 1)


def make_algorithm_sheet(path: str) -> None:
    fb = Framebuffer(1280, 800, T.BG)
    # subtle backdrop bands
    fb.fill_rect(0, 0, 1280, 70, T.BG_DEEP)
    fb.fill_rect(0, 776, 1280, 24, T.BG_DEEP)
    fb.hline(32, 1247, 70, T.CYAN_DARK)
    fb.hline(32, 1247, 776, T.CYAN_DARK)
    draw_text(fb, 34, 18, "ALGORITHM SHEET // SOFTWARE RASTERIZER", T.CREAM_LIGHT, 2)
    draw_text(fb, 36, 46, "NO GPU PRIMITIVES: EVERY PIXEL IS WRITTEN BY HAND, THEN BLITTED BY ONE OPENGL TEXTURE",
              T.MUTED, 1)
    draw_text(fb, 1246, 24, "UNFADED LIGHTCONE", T.CYAN, 1, align="right")
    draw_text(fb, 1246, 40, "CS GRAPHICS // COURSE PROJECT", T.DIM, 1, align="right")

    W, H = 392, 340
    xs = [32, 444, 856]
    ys = [84, 436]

    # ---------------------------------------------------------------- 01 lines
    x, y = xs[0], ys[0]
    _panel(fb, x, y, W, H, "01", "BRESENHAM LINES + WIDTH", "INTEGER DDA // WIDTH 1..6 BY OFFSET STROKES")
    ox, oy = x + 92, y + 168
    for k in range(12):
        ang = math.radians(k * 30)
        col = T.AMBER if k == 1 else (T.CYAN if k % 3 == 0 else T.CYAN_DIM)
        fb.line(ox, oy, ox + math.cos(ang) * 100, oy + math.sin(ang) * 100, col, 1)
    fb.fill_circle(ox, oy, 4, T.CREAM_LIGHT)
    for i in range(6):
        w = i + 1
        yy = y + 92 + i * 27
        col = lerp_color(T.CORAL_LIGHT, T.CREAM, i / 5.0)
        fb.line(x + 214, yy + 24, x + 362, yy - 10, col, width=w)
    draw_text(fb, x + 52, y + 286, "8 OCTANTS", T.DIM, 1)
    draw_text(fb, x + 214, y + 286, "WIDTH 1..6", T.DIM, 1)

    # ---------------------------------------------------------------- 02 circles / ellipses
    x, y = xs[1], ys[0]
    _panel(fb, x, y, W, H, "02", "MIDPOINT CIRCLE / ELLIPSE", "8-WAY SYMMETRY // ELLIPSE SPLIT IN TWO REGIONS")
    cx, cy = x + 100, y + 164
    for px, py in midpoint_circle_points(cx, cy, 74):
        fb.set_pixel(px, py, T.GREEN)
    fb.circle(cx, cy, 56, T.CYAN, 1)
    fb.circle(cx, cy, 36, T.AMBER, 3)
    fb.fill_circle(cx, cy, 15, T.CORAL)
    fb.set_pixel(cx, cy, T.CREAM_LIGHT)
    ex, ey = x + 282, y + 150
    fb.ellipse(ex, ey, 86, 48, T.AMBER_BRIGHT, 1)
    fb.ellipse(ex, ey, 64, 32, T.CREAM, 2)
    fb.ellipse(ex, ey, 42, 17, T.CYAN_SOFT, 1)
    fb.fill_circle(ex, ey, 5, T.CORAL_LIGHT)
    fb.hline(ex - 92, ex + 92, ey, T.PLUM_DARK)
    fb.line(ex, ey - 56, ex, ey + 56, T.PLUM_DARK, 1)
    draw_text(fb, x + 50, y + 286, "R=74 DOTTED: SYMMETRY", T.DIM, 1)
    draw_text(fb, x + 226, y + 286, "RX=86 RY=48", T.DIM, 1)

    # ---------------------------------------------------------------- 03 polygon fill
    x, y = xs[2], ys[0]
    _panel(fb, x, y, W, H, "03", "SCAN-LINE POLYGON FILL", "EDGE TABLE + ACTIVE EDGE TABLE // EVEN-ODD RULE")
    scx, scy = x + 138, y + 168
    star = []
    for k in range(10):
        ang = math.radians(-90 + k * 36)
        r = 94 if k % 2 == 0 else 42
        star.append((scx + math.cos(ang) * r, scy + math.sin(ang) * r))
    fb.polygon(star, T.AMBER_BRIGHT, color2=T.CORAL_DEEP)
    fb.polygon_outline(star, T.CYAN_SOFT, 1, closed=True, caps=False)
    fb.chamfer_polygon(x + 244, y + 112, 128, 112, cut=20, fill=T.PLUM, border=T.CYAN_SOFT,
                       border_width=2, fill2=T.PLUM_DEEP)
    draw_text(fb, x + 282, y + 156, "CONCAVE", T.CREAM, 1, align="center")
    draw_text(fb, x + 282, y + 172, "GRADIENT", T.CREAM, 1, align="center")
    draw_text(fb, x + 56, y + 286, "10-VERTEX STAR", T.DIM, 1)
    draw_text(fb, x + 240, y + 286, "CHAMFERED BOX", T.DIM, 1)

    # ---------------------------------------------------------------- 04 line clipping
    x, y = xs[0], ys[1]
    _panel(fb, x, y, W, H, "04", "LINE CLIPPING", "COHEN-SUTHERLAND (BEAM) // LIANG-BARSKY (RAYS)")
    wx, wy, ww, wh = x + 128, y + 74, 160, 132
    fb.fill_rect(wx, wy, ww, wh, T.TEAL_DEEP)
    fb.polygon_outline([(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh)], T.GREEN, 1, closed=True, caps=False)
    lines = [
        (x + 28, y + 96, x + 372, y + 244, T.AMBER_BRIGHT),
        (x + 40, y + 262, x + 252, y + 40, T.CYAN),
        (x + 302, y + 56, x + 366, y + 232, T.RED),          # fully outside -> rejected
        (x + 170, y + 122, x + 252, y + 166, T.GREEN),       # fully inside
        (x + 56, y + 44, x + 368, y + 62, T.RED),            # fully outside -> rejected
        (x + 60, y + 230, x + 200, y + 282, T.AMBER_BRIGHT),
    ]
    for x0, y0, x1, y1, col in lines:
        fb.line(x0, y0, x1, y1, T.RED, 1, alpha=0.30)
        clipped = clip_line_cohen_sutherland(x0, y0, x1, y1, wx, wy, wx + ww, wy + wh)
        if clipped is not None:
            fb.line(*clipped, col, 2)
    draw_text(fb, x + 138, y + 88, "CLIP WINDOW", T.GREEN, 1)
    draw_text(fb, x + 28, y + 290, "DIM RED = RAW SEGMENT   BRIGHT = CLIPPED", T.DIM, 1)

    # ---------------------------------------------------------------- 05 polygon clipping
    x, y = xs[1], ys[1]
    _panel(fb, x, y, W, H, "05", "POLYGON CLIPPING", "SUTHERLAND-HODGMAN // FOUR HALF-PLANE PASSES")
    wx, wy, ww, wh = x + 118, y + 72, 158, 146
    poly = [(x + 34, y + 150), (x + 104, y + 48), (x + 184, y + 86), (x + 246, y + 42),
            (x + 330, y + 112), (x + 280, y + 196), (x + 348, y + 268), (x + 212, y + 240),
            (x + 122, y + 290), (x + 72, y + 214)]
    fb.fill_rect(wx, wy, ww, wh, T.TEAL_DEEP)
    fb.polygon_outline(poly, T.RED, 1, closed=True, alpha=0.55, caps=False)
    for i, (px, py) in enumerate(poly):
        fb.fill_circle(px, py, 2, T.RED, 0.8)
    clipped = clip_polygon_sutherland_hodgman(poly, wx, wy, wx + ww, wy + wh)
    if len(clipped) >= 3:
        fb.polygon(clipped, T.AMBER, alpha=0.40)
        fb.polygon_outline(clipped, T.AMBER_BRIGHT, 2, closed=True, caps=False)
        for px, py in clipped:
            fb.fill_circle(px, py, 3, T.CREAM_LIGHT)
    fb.polygon_outline([(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh)], T.GREEN, 1, closed=True, caps=False)
    draw_text(fb, x + 24, y + 290, "RED = ORIGINAL   AMBER = CLIPPED POLYGON", T.DIM, 1)

    # ---------------------------------------------------------------- 06 3D + text
    x, y = xs[2], ys[1]
    _panel(fb, x, y, W, H, "06", "3D MESH + GLYPH ROM", "ICOSAHEDRON: 12 VERTICES / 30 EDGES / 20 FACES")
    proj = IsoProjector(x + 98, y + 166, 64.0)
    fb.glow(x + 98, y + 166, 96, T.CYAN, 0.16, 3)
    draw_icosa(fb, proj, euler_core_matrix(math.radians(28), math.radians(20), math.radians(6)),
               radius=1.0, fill=True, edge_color=T.INK, edge_width=2,
               vertex_dots=True, dot_color=T.CREAM_LIGHT)
    tx = x + 192
    draw_text(fb, tx, y + 84, "5X7 ROM", T.CYAN, 2)
    draw_text(fb, tx, y + 118, "ABCDEFGHIJKLM", T.CREAM, 1)
    draw_text(fb, tx, y + 134, "NOPQRSTUVWXYZ", T.CREAM, 1)
    draw_text(fb, tx, y + 150, "0123456789", T.CREAM, 1)
    draw_text(fb, tx, y + 166, ".,:;!?-+/[]<>", T.CREAM, 1)
    draw_text(fb, tx, y + 190, "PROJECTED BY 4X4", T.DIM, 1)
    draw_text(fb, tx, y + 204, "HOMOGENEOUS MATRIX", T.DIM, 1)
    draw_text(fb, tx, y + 218, "PAINTER SORT + CULL", T.DIM, 1)
    draw_text(fb, x + 50, y + 290, "ORTHOGRAPHIC", T.DIM, 1)
    draw_text(fb, x + 220, y + 290, "LAMBERT SHADING", T.DIM, 1)

    fb.hline(32, 1247, 782, T.CYAN_DARK)
    draw_text(fb, 36, 786, "UNFADED LIGHTCONE // PYTHON + NUMPY SOFTWARE RASTERIZER // 1280 X 800 RGB8 FRAMEBUFFER", T.DIM, 1)
    draw_text(fb, 1246, 786, "OPENGL 3.3 // ONE TEXTURED QUAD", T.CYAN_DIM, 1, align="right")

    fb.save(path)
    print("saved", path)


# --------------------------------------------------------------------------- game shots
def _advance(game: Game, seconds: float, dt: float = 1.0 / 60.0) -> None:
    for _ in range(int(round(seconds / dt))):
        game.update(dt)


def _press(game: Game, key: int) -> None:
    game.on_key(key, glfw.PRESS, 0)


def make_game_shots() -> None:
    room = RoomRenderer()
    fb = Framebuffer(O.W, O.H)
    game = Game(room)

    def shot(name: str) -> None:
        game.render(fb)
        p = os.path.join(OUT, name)
        fb.save(p)
        print("saved", p)

    # 01 start screen
    _advance(game, 0.9)
    shot("01_start.png")

    # 01a-01d prologue: four story pages, each allowed to finish typing
    game.on_mouse_down(*O.start_btn_center())
    assert game.state == "intro", game.state
    for i in range(4):
        _advance(game, 6.0)                       # typewriter completes
        assert game.story_reveal or game.story_t * 26.0 > 100
        shot(f"01{'abcd'[i]}_prologue_{i + 1}.png")
        _press(game, glfw.KEY_SPACE)              # reveal is complete -> turn the page
        _advance(game, 0.3)
    assert game.state == "playing", game.state

    # 02 chamber
    _advance(game, 0.35)
    shot("02_room.png")

    # 03 blueprint mode
    _press(game, glfw.KEY_TAB)
    _advance(game, 0.1)
    shot("03_blueprint.png")
    _press(game, glfw.KEY_TAB)

    # 04/05 aether core
    game.on_mouse_down(*room.P.project(*CORE_XY, CORE_Z))
    _advance(game, 0.25)
    shot("04_core.png")
    for _ in range(4):
        _press(game, glfw.KEY_D)
    for _ in range(2):
        _press(game, glfw.KEY_S)
    for _ in range(3):
        _press(game, glfw.KEY_E)
    _advance(game, 0.30)
    shot("05_core_aligned.png")
    _advance(game, 1.2)

    # 06/07 light relay
    game.on_mouse_down(*room.P.project(*RELAY_XY, RELAY_Z))
    _advance(game, 0.15)
    shot("06_relay.png")
    for key in (glfw.KEY_1, glfw.KEY_2, glfw.KEY_3):
        # Four 45-degree angles: each mirror needs two rotations from the start.
        for _ in range(2):
            _press(game, key)
            _advance(game, 0.05)
    _advance(game, 0.12)
    shot("07_relay_solved.png")
    _advance(game, 1.8)

    # 07b/07c prism pillar (third seal)
    game.on_mouse_down(*room.P.project(*PILLAR_XY, PILLAR_Z))
    assert game.state == "pillar", game.state
    _advance(game, 0.2)
    shot("07b_pillar.png")
    n_col = len(T.PILLAR_COLORS)
    for i, key in enumerate((glfw.KEY_1, glfw.KEY_2, glfw.KEY_3)):
        for _ in range((O.PILLAR_TARGET[i] - game.pillar["rings"][i]) % n_col):
            _press(game, key)
            _advance(game, 0.05)
    assert game.seals["pillar"], "pillar should be solved"
    _advance(game, 0.2)
    shot("07c_pillar_solved.png")
    _advance(game, 1.6)                           # wait for auto-close

    # 08 portal open in the chamber (with hint callouts on)
    _press(game, glfw.KEY_H)
    game.on_mouse_move(640, 742)
    _advance(game, 2.6)
    assert game.portal_open >= 0.99, game.portal_open
    shot("08_portal_open.png")
    _press(game, glfw.KEY_H)

    # 09 epilogue (3 pages) then the two-page victory summary
    from prism.video import EndingVideo
    EndingVideo.ENABLED = False                   # document the static fallback path
    game.on_mouse_down(*room.P.project(0.0, PORTAL_Y, PORTAL_Z))
    assert game.state == "ending", game.state
    for i in range(3):
        _advance(game, 6.0)                       # typewriter + fade-in complete
        shot(f"09{'abc'[i]}_epilogue_{i + 1}.png")
        _press(game, glfw.KEY_SPACE)
        _advance(game, 0.2)
    assert game.state == "won" and game.win_page == 0, game.state
    _advance(game, 0.55)
    shot("09_win_emotion.png")
    _press(game, glfw.KEY_SPACE)
    assert game.win_page == 1
    _advance(game, 0.55)
    shot("09_win.png")

    # 10 field manual
    _press(game, glfw.KEY_F1)
    _advance(game, 0.1)
    shot("10_manual.png")


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    make_algorithm_sheet(os.path.join(OUT, "00_algorithms.png"))
    make_game_shots()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
