"""HUD, start screen, puzzle overlays, manual and victory screen.

All layouts are plain constants so the input layer can reuse the exact same
rectangles for hit-testing.  Nothing here uses a GUI toolkit: panels, dials,
mirrors, keycaps and text are assembled from raster primitives and the 5x7 ROM.

Each modal screen is split into a cached static layer (``build_*``) and a cheap
dynamic pass (``draw_*_dynamic``) so that needles, beams, hover states and
confetti stay smooth while the heavy panels are rasterized only once.
"""
from __future__ import annotations

import math

from . import theme as T
from .font import draw_text, text_width
from .meshes import draw_icosa
from .raster import Framebuffer, clip_line_cohen_sutherland
from .transform import (
    IsoProjector, apply3, euler_core_matrix, m3_mul, m3_rotate, m3_translate, rotate_point_2d,
)
from .ui import (
    draw_button, draw_diamond, draw_divider, draw_keycap, draw_panel, draw_pill,
)

# ---------------------------------------------------------------------------
# Layout constants shared with game.py
# ---------------------------------------------------------------------------
W, H = 1280, 800

PILL_RECTS = {
    "halftone": (28, 22, 92, 35),
    "blueprint": (130, 22, 92, 35),
    "hint": (232, 22, 92, 35),
}
HELP_BTN = (1254, 39, 17)
SETTINGS_BTN = (342, 22, 104, 35)  # "显示设置" pill next to the hint pill
CHIP_CORE = (900, 22, 98, 35)
CHIP_RELAY = (1002, 22, 98, 35)
CHIP_PILLAR = (1104, 22, 98, 35)

# Settings modal layout
SETTINGS_PANEL = (240, 110, 800, 580)
SETTINGS_CLOSE = (960, 132, 62, 36)


def res_presets():
    """Available preset resolutions, capped to the monitor work area."""
    from .glview import preset_resolutions
    return preset_resolutions()


# Up to 5 resolution buttons in a single row (each 184x48)
RES_BUTTONS = [(282 + i * 190, 262, 178, 48) for i in range(5)]
SETTINGS_FS_BTN = (282, 420, 456, 50)

START_BTN = (490, 562, 300, 50)
START_SETTINGS_BTN = (540, 518, 200, 36)  # title-screen display settings button
START_EXIT = (540, 626, 200, 36)          # title-screen exit button


def start_btn_center() -> tuple[float, float]:
    x, y, w, h = START_BTN
    return x + w / 2.0, y + h / 2.0

CORE_PANEL = (130, 84, 1020, 632)
CORE_VIEW = (164, 188, 546, 454)
CORE_BACK = (1010, 104, 100, 36)

RELAY_PANEL = (110, 72, 1060, 656)
RELAY_BACK = (1030, 104, 100, 36)
RELAY_GRID = (160, 176, 64, 8, 7)  # x0, y0, cell, cols, rows
MIRROR_CELLS = [(2, 5), (2, 1), (5, 1)]
MIRROR_NAMES = "ABC"
SOLUTION = ["/", "/", "\\"]
# Four mirror angles, rotated 45 degrees clockwise per click/key:
#   \ (45°) -> | (90°) -> / (135°) -> — (180°) -> \
# Initial mirrors are exactly two steps away from the solution, so every
# mirror requires two rotations instead of a single flip.
MIRROR_ORIENTS = ("\\", "|", "/", "—")
SOURCE_CELL = (0, 5)
RECEIVER_CELL = (5, 6)
BLOCK_CELLS = [(1, 2), (3, 4), (6, 3)]

HELP_PANEL = (210, 112, 860, 576)
HELP_CLOSE = (936, 134, 100, 36)

# Prism pillar (third seal) layout
PILLAR_PANEL = (150, 84, 980, 632)
PILLAR_BACK = (1010, 104, 100, 36)
PILLAR_VIEW = (190, 196, 430, 428)          # left illustration box
PILLAR_RINGS = [(660, 210, 430, 96), (660, 322, 430, 96), (660, 434, 430, 96)]
PILLAR_TARGET = T.PILLAR_TARGET              # wall banner order: cyan, amber, cream
PILLAR_RING_NAMES = ("上环", "中环", "下环")
PILLAR_COLOR_NAMES = ("青", "琥珀", "米白", "珊瑚")

WIN_PANEL = (190, 105, 900, 590)
WIN_RECORD = (430, 586, 420, 56)          # emotion page: single primary button
WIN_EMOTION_BACK = (980, 654, 84, 28)     # tiny ESC hint hit area on emotion page
WIN_AGAIN = (294, 606, 280, 48)
WIN_TITLE = (590, 606, 240, 48)
WIN_EXIT = (846, 606, 140, 48)

# Always-visible audio controls at the top-right corner (clear of the top chips,
# help button and modal back buttons by >= 4 px)
AUDIO_TOGGLE = (1024, 64, 92, 30)
AUDIO_SLIDER = (1124, 64, 130, 30)

# Bottom corner HUD cards on the exploration screen
LOG_CARD = (26, 622, 240, 126)
JUMP_CARD = (1014, 622, 240, 126)


def point_in_rect(px: float, py: float, rect) -> bool:
    x, y, w, h = rect
    return x <= px <= x + w and y <= py <= y + h


def point_in_circle(px: float, py: float, cx: float, cy: float, r: float) -> bool:
    return (px - cx) ** 2 + (py - cy) ** 2 <= r * r


def mirror_center(index: int) -> tuple[float, float]:
    gx0, gy0, cell, _cols, _rows = RELAY_GRID
    gx, gy = MIRROR_CELLS[index]
    return (gx0 + (gx + 0.5) * cell, gy0 + (gy + 0.5) * cell)


def grid_rect() -> tuple[float, float, float, float]:
    gx0, gy0, cell, cols, rows = RELAY_GRID
    return (float(gx0), float(gy0), float(gx0 + cols * cell), float(gy0 + rows * cell))


def cell_center(gx: int, gy: int) -> tuple[float, float]:
    gx0, gy0, cell, _cols, _rows = RELAY_GRID
    return (gx0 + (gx + 0.5) * cell, gy0 + (gy + 0.5) * cell)


def fmt_time(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


# ---------------------------------------------------------------------------
# HUD (live, drawn every frame while exploring)
# ---------------------------------------------------------------------------
def _hud_card(fb: Framebuffer, rect, title: str, accent) -> tuple[int, int, int, int]:
    x, y, w, h = rect
    fb.chamfer_polygon(x, y, w, h, 10, fill=(14, 14, 32), border=(62, 68, 108),
                       border_width=1, alpha=1.0)
    fb.fill_rect(x + 12, y + 12, 3, 14, accent)
    draw_text(fb, x + 22, y + 11, title, T.MUTED, scale=2)
    draw_divider(fb, x + 12, y + 36, w - 24, (54, 60, 98))
    return x, y, w, h


def _draw_corner_cards_raw(fb: Framebuffer, game) -> None:
    """Symmetric bottom-corner telemetry so the isometric room is framed."""
    x, y, w, h = _hud_card(fb, LOG_CARD, "EXPR // OBS.DECK", T.CYAN)
    mode_txt = "航图" if game.mode == "blueprint" else "星海"
    done = sum(1 for v in game.seals.values() if v)
    draw_text(fb, x + 14, y + 48, "视图", T.MUTED, scale=2)
    draw_text(fb, x + 62, y + 48, mode_txt, T.CREAM, scale=2)
    draw_text(fb, x + 14, y + 72, "校准", T.MUTED, scale=2)
    draw_text(fb, x + 62, y + 72, f"{done}/3", T.AMBER_BRIGHT if done == 3 else T.CYAN_SOFT, scale=2)
    # small star-trail motif in the lower-right of the card
    pts = [(x + 118 + k * 14, y + 108 - 9 * math.sin(k * 0.7)) for k in range(8)]
    fb.polyline(pts, T.CYAN_DIM, 1, caps=False)
    for k in (1, 4, 6):
        fb.fill_circle(pts[k][0], pts[k][1], 2, T.CREAM_LIGHT)

    x, y, w, h = _hud_card(fb, JUMP_CARD, "跃迁状态 // JUMP", T.AMBER)
    for i, key in enumerate(("core", "relay", "pillar")):
        cx = x + 30 + i * 68
        on = bool(game.seals.get(key))
        fb.fill_circle(cx, y + 55, 6, T.GREEN if on else (34, 36, 62))
        fb.circle(cx, y + 55, 6, T.GREEN if on else (92, 92, 128), 1)
        draw_text(fb, cx + 12, y + 48, ("引擎", "信标", "滤镜")[i],
                  T.CREAM if on else T.MUTED, scale=2)
    charge = max(0.0, min(1.0, float(game.portal_open)))
    bx, by, bw = x + 14, y + 88, w - 28
    fb.fill_rect(bx, by, bw, 7, (38, 40, 70))
    fb.fill_rect(bx, by, int(bw * charge), 7, T.AMBER if charge >= 0.95 else T.CYAN)
    if charge >= 0.95:
        status = "车门就绪 // 点击传送门"
    elif charge > 0.0:
        status = f"车门充能 {int(charge * 100)}%"
    else:
        status = "三道校准解锁车门"
    draw_text(fb, x + 14, y + 103, status, T.AMBER_BRIGHT if charge >= 0.95 else T.MUTED, scale=2)


def draw_corner_cards(fb: Framebuffer, game) -> None:
    """Cache both opaque corner cards and blit them; avoids ~15 ms/frame at 2x."""
    charge = max(0.0, min(1.0, float(game.portal_open)))
    key = (float(fb.scale), game.mode,
           bool(game.seals.get("core")), bool(game.seals.get("relay")), bool(game.seals.get("pillar")),
           int(charge * 20))
    cache = getattr(game, "_corner_cache", None)
    if cache is None or cache.get("key") != key:
        scratch = Framebuffer(W, H, scale=fb.scale)
        _draw_corner_cards_raw(scratch, game)
        rects = []
        for rect in (LOG_CARD, JUMP_CARD):
            x, y, w, h = rect
            rects.append((fb._c(x), fb._c(y), fb._c(x + w), fb._c(y + h)))
        cache = {"key": key, "left": scratch.px[rects[0][1]:rects[0][3], rects[0][0]:rects[0][2]].copy(),
                 "right": scratch.px[rects[1][1]:rects[1][3], rects[1][0]:rects[1][2]].copy()}
        game._corner_cache = cache
    for rect, patch in zip((LOG_CARD, JUMP_CARD), (cache["left"], cache["right"])):
        x, y, w, h = rect
        x0, y0, x1, y1 = fb._c(x), fb._c(y), fb._c(x + w), fb._c(y + h)
        fb.px[y0:y1, x0:x1] = patch


def draw_hud(fb: Framebuffer, game) -> None:
    for key, label in (("halftone", "星海"), ("blueprint", "航图"), ("hint", "提示")):
        x, y, w, h = PILL_RECTS[key]
        if key == "hint":
            active = bool(game.hint)
            accent = T.AMBER
        else:
            active = (game.mode == key)
            accent = T.CYAN
        hovered = (game.hover_button == f"pill_{key}")
        if active:
            fill, border, txt = accent, accent, T.INK
        else:
            fill = (34, 34, 58) if hovered else (18, 18, 36)
            border = T.WHITE if hovered else (92, 86, 132)
            txt = T.WHITE if hovered else T.MUTED
        draw_pill(fb, x, y, w, h, fill=fill, alpha=0.92, border=border, border_width=2)
        draw_text(fb, x + w // 2, y + 10, label, txt, scale=2, align="center")
        if key == "hint" and active:
            fb.fill_circle(x + 14, y + 17, 3, T.INK)

    for key, label, rect in (("core", "引擎", CHIP_CORE), ("relay", "信标", CHIP_RELAY),
                             ("pillar", "滤镜", CHIP_PILLAR)):
        x, y, w, h = rect
        done = bool(game.seals.get(key))
        border = T.GREEN if done else (92, 86, 132)
        draw_pill(fb, x, y, w, h, fill=(18, 18, 36), alpha=0.9, border=border, border_width=2)
        cy = y + h // 2
        if done:
            draw_diamond(fb, x + 19, cy, 7, fill=T.GREEN, border=T.INK, width=1)
        else:
            draw_diamond(fb, x + 19, cy, 7, fill=(30, 30, 54), border=T.MUTED, width=1)
        draw_text(fb, x + 34, y + 10, label, T.WHITE if done else T.MUTED, scale=2)

    sx, sy, sw, sh = SETTINGS_BTN
    hover_set = (game.hover_button == "settings")
    draw_pill(fb, sx, sy, sw, sh, fill=(34, 34, 58) if hover_set else (18, 18, 36),
              alpha=0.92, border=T.CYAN if hover_set else (104, 98, 144), border_width=2)
    draw_text(fb, sx + sw // 2, sy + 10, "显示设置", T.WHITE if hover_set else T.MUTED, scale=2, align="center")

    hx, hy, hr = HELP_BTN
    hover_help = (game.hover_button == "help")
    fb.fill_circle(hx, hy, hr, (34, 34, 58) if hover_help else (18, 18, 36), 0.94)
    fb.circle(hx, hy, hr, T.CYAN if hover_help else (104, 98, 144), 2)
    draw_text(fb, hx, hy - 7, "?", T.WHITE if hover_help else T.MUTED, scale=2, align="center")

    fb.fill_rect(0, 766, W, 34, (12, 12, 26), 0.86)
    fb.line(0, 766, W, 766, (54, 56, 96), 1, caps=False)
    mode_txt = "航图模式" if game.mode == "blueprint" else "星海模式"
    cur, _fs = _display_info(game)
    draw_text(fb, 22, 779, f"软件光栅化 // {cur[0]}X{cur[1]} // {mode_txt}", T.MUTED, scale=2)
    draw_text(fb, 640, 779, f"用时 {fmt_time(game.elapsed)}", T.CREAM, scale=2, align="center")
    draw_text(fb, 1258, 779, "TAB 模式   H 提示   F1 手册   R 重开", T.MUTED, scale=2, align="right")
    draw_corner_cards(fb, game)

    if game.toast and game.toast_t > 0:
        text = game.toast.upper()
        tw = text_width(text, 2)
        w = tw + 56
        x = (W - w) // 2
        y = 78
        fade = min(1.0, game.toast_t / 0.45)
        good = any(k in text for k in ("完成", "就绪", "全亮", "归位", "开启"))
        col = T.GREEN if good else T.CYAN
        draw_pill(fb, x, y, w, 40, fill=(18, 18, 36), alpha=0.94 * fade, border=col, border_width=2)
        draw_text(fb, 640, y + 13, text, T.WHITE, scale=2, align="center", alpha=fade)
        fb.fill_circle(x + 22, y + 20, 4, col, fade)


# ---------------------------------------------------------------------------
# Start screen
# ---------------------------------------------------------------------------
def _icon_core(fb: Framebuffer, cx: float, cy: float) -> None:
    proj = IsoProjector(cx, cy, 19.0)
    draw_icosa(fb, proj, euler_core_matrix(28, 20, 0), radius=1.0, wire=True,
               edge_color=T.CYAN, edge_width=2, vertex_dots=True, dot_color=T.CREAM_LIGHT)


def _icon_relay(fb: Framebuffer, cx: float, cy: float) -> None:
    pts = [(cx - 34, cy + 4), (cx - 12, cy + 4), (cx - 12, cy - 18), (cx + 10, cy - 18)]
    fb.polyline(pts, T.AMBER, 2, caps=False)
    fb.fill_circle(cx - 34, cy + 4, 5, T.AMBER)
    fb.circle(cx - 34, cy + 4, 5, T.INK, 1)
    fb.fill_circle(cx + 10, cy - 18, 6, T.CYAN)
    fb.circle(cx + 10, cy - 18, 6, T.INK, 2)
    fb.line(cx - 22, cy + 14, cx - 2, cy - 6, T.CREAM_LIGHT, 4, caps=True)
    fb.fill_circle(cx - 12, cy + 4, 13, (26, 36, 64))
    fb.circle(cx - 12, cy + 4, 13, T.CYAN_DIM, 1)


def _icon_pillar(fb: Framebuffer, cx: float, cy: float) -> None:
    fb.fill_rect(cx - 22, cy + 14, 44, 6, (96, 58, 98))
    fb.fill_rect(cx - 13, cy - 16, 26, 30, (232, 140, 114))
    fb.fill_rect(cx - 18, cy - 22, 36, 6, (96, 58, 98))
    for k, col in enumerate((T.CYAN, T.AMBER, T.CREAM_LIGHT)):
        yy = cy - 8 + k * 10
        fb.line(cx - 13, yy, cx + 13, yy, col, 4, caps=False)
    fb.polygon_outline([(cx - 13, cy - 16), (cx + 13, cy - 16), (cx + 13, cy + 14), (cx - 13, cy + 14)],
                       T.INK, 2, closed=True, caps=False)


def _icon_portal(fb: Framebuffer, cx: float, cy: float) -> None:
    def hexpts(r):
        return [(cx + r * math.cos(math.radians(-90 + 60 * k)), cy + r * math.sin(math.radians(-90 + 60 * k))) for k in range(6)]
    fb.polygon(hexpts(21), T.CYAN_DARK)
    fb.polygon_outline(hexpts(21), T.CYAN, 2, closed=True, caps=False)
    fb.polygon_outline(hexpts(14), T.CYAN_BRIGHT, 1, closed=True, caps=False)
    fb.fill_circle(cx, cy, 4, T.WHITE)


def build_start(fb: Framebuffer, game) -> None:
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.50)
    px, py, pw, ph = 180, 102, 920, 606
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.CYAN, cut=24, alpha=1.0)
    # faint hex emblem behind the title
    for r, rot, col, lw, al in ((104, 0, (44, 104, 136), 2, 0.55), (122, 30, (38, 82, 112), 1, 0.45)):
        pts = [(640 + r * math.cos(math.radians(-90 + rot + 60 * k)), 200 + r * math.sin(math.radians(-90 + rot + 60 * k))) for k in range(6)]
        fb.polygon_outline(pts, col, lw, closed=True, caps=False, alpha=al)
    for k in range(6):
        ang = math.radians(-90 + 60 * k)
        draw_diamond(fb, 640 + 122 * math.cos(ang), 200 + 122 * math.sin(ang), 3, fill=(60, 120, 150))

    draw_text(fb, 640, 134, "星穹列车 · 观测车厢", T.CYAN, scale=2, align="center")
    draw_text(fb, 640, 174, "未烬光锥", T.CREAM_LIGHT, scale=8, align="center")
    for sx, dirn in ((400, -1), (880, 1)):
        draw_diamond(fb, sx, 203, 8, fill=T.AMBER, border=T.INK, width=1)
        fb.line(sx + dirn * 22, 203, sx + dirn * 74, 203, T.CYAN_DIM, 2, caps=False)
    draw_text(fb, 640, 248, "UNFADED LIGHTCONE", T.MUTED, scale=2, align="center")
    draw_divider(fb, 250, 280, 780, T.CYAN_DIM)
    draw_text(fb, 640, 298, "完成三道校准，点亮尘封的光锥", T.CYAN_SOFT, scale=2, align="center")

    cards = [
        ("校准引擎", _icon_core),
        ("铺设信标", _icon_relay),
        ("调准滤镜", _icon_pillar),
        ("驶向群星", _icon_portal),
    ]
    card_w, gap, card_h = 196, 20, 110
    x0 = (W - (4 * card_w + 3 * gap)) // 2
    for i, (title, icon) in enumerate(cards):
        cx = x0 + i * (card_w + gap)
        cy = 330
        fb.chamfer_polygon(cx, cy, card_w, card_h, 10, fill=T.CARD, border=T.PANEL_EDGE, border_width=2, alpha=0.96)
        icon(fb, cx + card_w / 2, cy + 42)
        draw_text(fb, cx + card_w // 2, cy + 78, title, T.WHITE, scale=2, align="center")
        if i < 3:
            draw_diamond(fb, cx + card_w + gap // 2, cy + card_h // 2, 5, fill=T.AMBER)

    draw_text(fb, 640, 472, "[点击] 交互   [TAB] 航图   [F1] 手册", T.MUTED, scale=2, align="center")
    draw_text(fb, 640, 674, "按 ENTER 或点击「推开舱门」开始", T.DIM, scale=2, align="center")
    # symmetric corner brackets framing the title panel
    for bx, tag in ((28, "EXPR // OBS.DECK"), (1076, "LINE // 03")):
        fb.line(bx, 742, bx + 176, 742, T.CYAN_DIM, 1, alpha=0.55, caps=False)
        fb.line(bx, 742, bx, 712, T.CYAN_DIM, 1, alpha=0.55, caps=False)
        draw_diamond(fb, bx + 170, 742, 3, fill=T.AMBER, border=T.INK, width=1)
        draw_text(fb, bx + 12, 718, tag, T.DIM, scale=2)


def draw_start_dynamic(fb: Framebuffer, game) -> None:
    draw_button(fb, *START_SETTINGS_BTN, "显示设置", hovered=(game.hover_button == "start_settings"),
                primary=False, color=T.CYAN, scale=2)
    draw_button(fb, *START_BTN, "推开舱门", hovered=(game.hover_button == "start_enter"),
                primary=True, color=T.CYAN, scale=3)
    draw_button(fb, *START_EXIT, "退出", hovered=(game.hover_button == "start_exit"),
                primary=False, color=T.CORAL, scale=2)


# ---------------------------------------------------------------------------
# Core alignment overlay
# ---------------------------------------------------------------------------
def _axis_err(cur: float, tgt: float) -> float:
    return ((cur - tgt + 180.0) % 360.0) - 180.0


def _dial_static(fb: Framebuffer, cx: float, cy: float, r: float, tgt: float) -> None:
    fb.fill_circle(cx, cy, r + 5, (11, 14, 30))
    fb.circle(cx, cy, r + 5, (52, 72, 112), 2)
    fb.circle(cx, cy, r - 8, (30, 44, 76), 1)
    for k in range(24):
        ang = k * 15.0
        major = (k % 3 == 0)
        m = m3_mul(m3_translate(cx, cy), m3_rotate(ang))
        p0 = apply3(m, (0.0, -(r - 2)))
        p1 = apply3(m, (0.0, -(r - (11 if major else 6))))
        fb.line(p0[0], p0[1], p1[0], p1[1], (96, 108, 156) if major else (50, 62, 100), 2 if major else 1, caps=False)
    mt = m3_mul(m3_translate(cx, cy), m3_rotate(tgt))
    p0 = apply3(mt, (0.0, -(r - 2)))
    p1 = apply3(mt, (0.0, -(r - 20)))
    fb.line(p0[0], p0[1], p1[0], p1[1], T.AMBER, 5, caps=False)
    dm = apply3(mt, (0.0, -(r + 11)))
    draw_diamond(fb, dm[0], dm[1], 6, fill=T.AMBER, border=T.INK, width=1)


def _dial_dynamic(fb: Framebuffer, cx: float, cy: float, r: float, cur: float, aligned: bool) -> None:
    col = T.GREEN if aligned else T.CYAN
    if aligned:
        fb.glow(cx, cy, 36, T.GREEN, 0.20, 3)
    mn = m3_mul(m3_translate(cx, cy), m3_rotate(cur))
    tip = apply3(mn, (0.0, -(r - 22)))
    fb.line(cx, cy, tip[0], tip[1], col, 3, caps=True)
    fb.fill_circle(cx, cy, 6, T.CREAM_LIGHT)
    fb.circle(cx, cy, 6, T.INK, 2)
    fb.fill_circle(cx, cy, 2, col)


def build_core(fb: Framebuffer, game) -> None:
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.64)
    px, py, pw, ph = CORE_PANEL
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.CYAN, cut=20, alpha=0.96)
    draw_text(fb, 170, 108, "校准一 // 跃迁引擎", T.WHITE, scale=4)
    quote = "“跃迁前手别抖，咖啡都要洒了。”"
    draw_text(fb, 170, 146, quote, T.AMBER_BRIGHT, scale=2)
    draw_text(fb, 170 + text_width(quote, 2), 146, "——对齐三个旋转轴，使引擎与琥珀色目标线框重合", T.MUTED, scale=2)
    fb.line(170, 172, 1110, 172, T.CYAN_DIM, 1, caps=False)

    vx, vy, vw, vh = CORE_VIEW
    fb.chamfer_polygon(vx, vy, vw, vh, 12, fill=T.PANEL_DEEP, border=T.PANEL_EDGE, border_width=1, alpha=0.96)
    for gx in range(vx + 36, vx + vw, 36):
        fb.line(gx, vy + 6, gx, vy + vh - 6, (22, 30, 58), 1, caps=False)
    for gy in range(vy + 36, vy + vh, 36):
        fb.line(vx + 6, gy, vx + vw - 6, gy, (22, 30, 58), 1, caps=False)
    ccx, ccy = vx + vw // 2, vy + 204
    fb.line(ccx - 26, ccy, ccx + 26, ccy, (48, 70, 104), 1, caps=False)
    fb.line(ccx, ccy - 26, ccx, ccy + 26, (48, 70, 104), 1, caps=False)
    fb.ellipse(ccx, vy + 386, 122, 28, (46, 66, 104), 1)
    fb.ellipse(ccx, vy + 386, 86, 19, (34, 50, 86), 1)

    draw_text(fb, vx + 16, vy + 10, "正交投影 // 等距视角", T.DIM, scale=2)
    draw_text(fb, vx + vw - 16, vy + 10, "目标：琥珀色线框", T.AMBER, scale=2, align="right")
    draw_text(fb, vx + 16, vy + vh - 26, "当前：实体网格", T.CYAN_SOFT, scale=2)
    draw_text(fb, vx + vw - 16, vy + vh - 26, "12 顶点 / 30 棱 / 20 面", T.DIM, scale=2, align="right")

    names = [("偏航", "A/D"), ("俯仰", "W/S"), ("翻滚", "Q/E")]
    targets = game.core["target"]
    dial_x = 812
    for i, (name, keys) in enumerate(names):
        cy = 262 + i * 138
        _dial_static(fb, dial_x, cy, 48, targets[i])
        tx = 886
        draw_text(fb, tx, cy - 48, name, T.WHITE, scale=3)
        draw_keycap(fb, tx + text_width(name, 3) + 14, cy - 46, keys, scale=2, color=T.CREAM)
        if i < 2:
            fb.line(750, cy + 64, 1112, cy + 64, (44, 56, 92), 1, caps=False)

    y = 668
    x = 170
    for keys, label in (("A", None), ("D", "偏航"), ("W", None), ("S", "俯仰"), ("Q", None), ("E", "翻滚")):
        kw = draw_keycap(fb, x, y, keys, scale=2, color=T.CREAM)
        x += kw + 6
        if label:
            draw_text(fb, x, y + 6, label, T.MUTED, scale=2)
            x += text_width(label, 2) + 28
    draw_text(fb, 1110, y + 6, "ESC // 返回", T.MUTED, scale=2, align="right")


def draw_core_dynamic(fb: Framebuffer, game) -> None:
    vx, vy, vw, vh = CORE_VIEW
    ccx, ccy = vx + vw // 2, vy + 204
    yaw, pitch, roll = game.core["yaw"], game.core["pitch"], game.core["roll"]
    tyaw, tpitch, troll = game.core["target"]
    solved = bool(game.seals.get("core"))
    aligned_all = solved or (abs(_axis_err(yaw, tyaw)) < 7.5 and abs(_axis_err(pitch, tpitch)) < 7.5 and abs(_axis_err(roll, troll)) < 7.5)

    if aligned_all:
        fb.glow(ccx, ccy, 176, T.GREEN, 0.20, 4)
    fb.glow(ccx, ccy, 146, T.CYAN, 0.12, 3)

    proj = IsoProjector(ccx, ccy, 104.0)
    cur = euler_core_matrix(yaw, pitch, roll)
    draw_icosa(fb, proj, cur, radius=1.0, fill=True, edge_color=T.INK, edge_width=2,
               vertex_dots=True, dot_color=T.CREAM_LIGHT, tint=(150, 250, 250) if aligned_all else None)
    if not aligned_all:
        # amber ghost edges sit on top so the mismatch with the target is obvious
        ghost = euler_core_matrix(tyaw, tpitch, troll)
        draw_icosa(fb, proj, ghost, radius=1.0, ghost=True, edge_color=T.AMBER, edge_width=2,
                   vertex_dots=False, wire_alpha=1.0)

    values = [("偏航", yaw, tyaw), ("俯仰", pitch, tpitch), ("翻滚", roll, troll)]
    dial_x = 812
    tx = 886
    for i, (name, cur_v, tgt_v) in enumerate(values):
        cy = 262 + i * 138
        err = _axis_err(cur_v, tgt_v)
        aligned = abs(err) < 7.5
        _dial_dynamic(fb, dial_x, cy, 48, cur_v, aligned)
        if aligned:
            status, scol = "已对齐", T.GREEN
        elif err > 0:
            status, scol = "逆时针 -", T.AMBER
        else:
            status, scol = "顺时针 +", T.AMBER
        draw_text(fb, tx, cy - 8, status, scol, scale=2)
        if game.hint:
            detail = f"目标 {int(round(tgt_v)) % 360:03d}  当前 {int(round(cur_v)) % 360:03d}"
            dcol = T.CREAM
        else:
            detail = "对准琥珀刻度"
            dcol = T.MUTED
        draw_text(fb, tx, cy + 16, detail, dcol, scale=2)

    if solved or aligned_all:
        label = "坐标对齐 · 引擎就绪" if solved else "三轴对齐 · 锁定中"
        bw = text_width(label, 2) + 64
        bx = vx + (vw - bw) // 2
        by = vy + vh - 64
        if solved:
            draw_text(fb, vx + vw // 2, by - 32, "“坐标对齐。引擎声听起来还不赖。”", T.AMBER_BRIGHT, scale=2, align="center")
        draw_pill(fb, bx, by, bw, 36, fill=T.GREEN, alpha=1.0, border=T.CYAN_BRIGHT, border_width=2)
        fb.fill_circle(bx + 22, by + 18, 5, T.INK)
        draw_text(fb, vx + vw // 2 + 8, by + 11, label, T.INK, scale=2, align="center")

    draw_button(fb, *CORE_BACK, "返回", hovered=(game.hover_button == "core_back"), primary=False, scale=2)


# ---------------------------------------------------------------------------
# Light relay overlay
# ---------------------------------------------------------------------------
def _draw_source(fb: Framebuffer, cx: float, cy: float, pulse: float) -> None:
    fb.glow(cx, cy, 38, T.AMBER, 0.28 + 0.08 * pulse, 4)
    fb.fill_circle(cx, cy, 23, (24, 32, 58))
    fb.circle(cx, cy, 23, (82, 108, 152), 2)
    fb.fill_circle(cx, cy, 13, T.AMBER)
    fb.circle(cx, cy, 13, T.INK, 2)
    fb.fill_circle(cx - 3, cy - 4, 4, T.AMBER_BRIGHT)
    noz = [(cx + 16, cy - 9), (cx + 29, cy - 5), (cx + 29, cy + 5), (cx + 16, cy + 9)]
    fb.polygon(noz, (62, 50, 78))
    fb.polygon_outline(noz, T.INK, 2, closed=True, caps=False)


def _draw_receiver(fb: Framebuffer, cx: float, cy: float, solved: bool, pulse: float, rotating: float = 0.0) -> None:
    if solved:
        fb.glow(cx, cy, 54 + 4 * pulse, T.CYAN, 0.48, 4)
    fb.fill_circle(cx, cy, 27, (20, 30, 56))
    fb.circle(cx, cy, 27, (82, 108, 152), 2)
    if solved:
        fb.fill_circle(cx, cy, 18, T.CYAN_BRIGHT)
        fb.circle(cx, cy, 18, T.INK, 2)
        fb.circle(cx, cy, 25 + 2 * pulse, T.CYAN, 2)
        fb.fill_circle(cx, cy, 8, T.WHITE)
        for k in range(4):
            ang = math.radians(45 + 90 * k + rotating)
            px, py = cx + 33 * math.cos(ang), cy + 33 * math.sin(ang)
            fb.line(px, py, cx + 39 * math.cos(ang), cy + 39 * math.sin(ang), T.CYAN_BRIGHT, 2, caps=False)
    else:
        fb.fill_circle(cx, cy, 17, (38, 54, 90))
        fb.circle(cx, cy, 17, T.INK, 2)
        fb.circle(cx, cy, 8, (64, 88, 128), 1)
        fb.fill_circle(cx, cy, 3, (100, 130, 168))


def _draw_block(fb: Framebuffer, gx: int, gy: int) -> None:
    x0, y0, cell, _c, _r = RELAY_GRID
    bx, by = x0 + gx * cell, y0 + gy * cell
    fb.chamfer_polygon(bx + 10, by + 10, cell - 20, cell - 20, 6, fill=(42, 38, 70), border=(92, 82, 132), border_width=2)
    fb.line(bx + 18, by + cell - 18, bx + cell - 18, by + 18, (70, 60, 106), 2, caps=False)
    fb.line(bx + 18, by + cell - 30, bx + cell - 30, by + 18, (58, 50, 92), 2, caps=False)
    draw_diamond(fb, bx + cell / 2, by + cell / 2, 7, fill=(28, 26, 52), border=(120, 106, 164), width=1)


def _draw_mirror(fb: Framebuffer, index: int, orient: str, hovered: bool, hint_flip: bool, flash: float, t: float) -> None:
    cx, cy = mirror_center(index)
    pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    if hint_flip:
        fb.circle(cx, cy, 33 + 2 * pulse, T.AMBER, 2)
        draw_diamond(fb, cx + 26, cy - 26, 6, fill=T.AMBER, border=T.INK, width=1)
    fb.fill_circle(cx, cy, 28, (24, 34, 62))
    fb.circle(cx, cy, 28, (84, 114, 160) if not hovered else T.WHITE, 2)
    fb.fill_circle(cx, cy, 22, (14, 23, 46))
    fb.circle(cx, cy, 22, (42, 62, 102), 1)
    if flash > 0:
        fb.circle(cx, cy, 28 + (1.0 - flash) * 28, T.CYAN_BRIGHT, 2)
    angle = {"\\": 45.0, "|": 90.0, "/": 135.0, "—": 180.0}.get(orient, 45.0)
    m = m3_mul(m3_translate(cx, cy), m3_rotate(angle))
    p0 = apply3(m, (-24.0, 0.0))
    p1 = apply3(m, (24.0, 0.0))
    glow_col = (138, 104, 46) if hovered else (28, 104, 130)
    fb.line(p0[0], p0[1], p1[0], p1[1], glow_col, 10, caps=True)
    fb.line(p0[0], p0[1], p1[0], p1[1], T.CREAM_LIGHT, 5, caps=True)
    fb.fill_circle(p0[0], p0[1], 4, T.AMBER if hint_flip else T.CYAN)
    fb.fill_circle(p1[0], p1[1], 4, T.AMBER if hint_flip else T.CYAN)
    fb.fill_circle(cx, cy, 3, (24, 34, 62))


def _draw_beam(fb: Framebuffer, game, solved: bool, t: float) -> None:
    trace = game.relay["trace"]
    if not trace:
        return
    rect = grid_rect()
    drawn: list[tuple[float, float, float, float]] = []
    for (x0, y0, x1, y1) in trace["segments"]:
        clipped = clip_line_cohen_sutherland(x0, y0, x1, y1, *rect)
        if clipped is not None:
            drawn.append(clipped)
    for seg in drawn:
        fb.line(seg[0], seg[1], seg[2], seg[3], (20, 86, 120), 11, caps=True)
    for seg in drawn:
        fb.line(seg[0], seg[1], seg[2], seg[3], (44, 188, 212) if not solved else (120, 246, 240), 6, caps=True)
    for seg in drawn:
        fb.line(seg[0], seg[1], seg[2], seg[3], T.WHITE if solved else T.CYAN_BRIGHT, 2, caps=True)
    total = sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in drawn)
    if total > 1:
        for k in range(3):
            dist = ((t * 190.0 + k * total / 3.0) % total)
            for s in drawn:
                sl = math.hypot(s[2] - s[0], s[3] - s[1])
                if dist <= sl:
                    f = dist / max(1e-6, sl)
                    px, py = s[0] + (s[2] - s[0]) * f, s[1] + (s[3] - s[1]) * f
                    fb.glow(px, py, 15, T.CYAN_BRIGHT, 0.5, 3)
                    fb.fill_circle(px, py, 5, T.WHITE)
                    break
                dist -= sl
    if not solved and drawn:
        ex, ey = drawn[-1][2], drawn[-1][3]
        col = T.AMBER if trace["status"] != "loop" else T.RED
        fb.glow(ex, ey, 20, col, 0.55, 3)
        fb.fill_circle(ex, ey, 5, col)
        fb.fill_circle(ex, ey, 2, T.WHITE)


def build_relay(fb: Framebuffer, game) -> None:
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.66)
    px, py, pw, ph = RELAY_PANEL
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.CYAN, cut=20, alpha=0.96)
    draw_text(fb, 150, 96, "校准二 // 星轨信标", T.WHITE, scale=4)
    quote = "“前方没有航图，得自己把光折射过去。”"
    draw_text(fb, 150, 134, quote, T.AMBER_BRIGHT, scale=2)
    draw_text(fb, 150 + text_width(quote, 2), 134, "——旋转镜面（每次 45 度），把光束引导到接收器中", T.MUTED, scale=2)
    fb.line(150, 160, 1130, 160, T.CYAN_DIM, 1, caps=False)

    gx0, gy0, cell, cols, rows = RELAY_GRID
    gw, gh = cols * cell, rows * cell
    fb.fill_rect(gx0, gy0, gw, gh, (11, 19, 40))
    for gx in range(cols):
        for gy in range(rows):
            if (gx + gy) % 2 == 0:
                fb.fill_rect(gx0 + gx * cell, gy0 + gy * cell, cell, cell, (16, 28, 54))
    for i in range(cols + 1):
        fb.line(gx0 + i * cell, gy0, gx0 + i * cell, gy0 + gh, (44, 72, 112), 1, caps=False)
    for j in range(rows + 1):
        fb.line(gx0, gy0 + j * cell, gx0 + gw, gy0 + j * cell, (44, 72, 112), 1, caps=False)
    for a, b in (((gx0, gy0), (gx0 + gw, gy0)), ((gx0 + gw, gy0), (gx0 + gw, gy0 + gh)),
                 ((gx0 + gw, gy0 + gh), (gx0, gy0 + gh)), ((gx0, gy0 + gh), (gx0, gy0))):
        fb.line(a[0], a[1], b[0], b[1], (70, 116, 166), 3, caps=False)
    for cx, cy, sx, sy in ((gx0 - 4, gy0 - 4, 1, 1), (gx0 + gw + 4, gy0 - 4, -1, 1),
                           (gx0 - 4, gy0 + gh + 4, 1, -1), (gx0 + gw + 4, gy0 + gh + 4, -1, -1)):
        fb.line(cx, cy, cx + 20 * sx, cy, T.CYAN, 2, caps=False)
        fb.line(cx, cy, cx, cy + 20 * sy, T.CYAN, 2, caps=False)

    for gx, gy in BLOCK_CELLS:
        _draw_block(fb, gx, gy)
    scx, scy = cell_center(*SOURCE_CELL)
    _draw_source(fb, scx, scy, 0.5)
    draw_text(fb, scx, scy + 32, "光源", T.DIM, scale=2, align="center")
    rcx, rcy = cell_center(*RECEIVER_CELL)
    solved = bool(game.seals.get("relay"))
    _draw_receiver(fb, rcx, rcy, solved, 0.5, 0.0)
    draw_text(fb, rcx, rcy - 46, "接收器", T.DIM, scale=2, align="center")
    # railway signal housing beside the receiver (bulbs are lit in the dynamic pass)
    sgx, sgy = rcx + 40, rcy - 46
    fb.chamfer_polygon(sgx, sgy, 28, 44, 6, fill=(14, 20, 40), border=(92, 110, 150), border_width=2, alpha=0.96)

    ix, iy, iw, ih = 700, 176, 446, 448
    fb.chamfer_polygon(ix, iy, iw, ih, 12, fill=T.CARD, border=T.PANEL_EDGE, border_width=1, alpha=0.96)
    tx = 724
    draw_text(fb, tx, iy + 16, "镜面阵列", T.CYAN, scale=2)
    fb.line(tx, iy + 38, ix + iw - 24, iy + 38, (44, 62, 100), 1, caps=False)
    draw_text(fb, tx, iy + 52, "点击镜面旋转 45 度", T.WHITE, scale=2)
    draw_text(fb, tx, iy + 74, "或按对应数字键", T.MUTED, scale=2)
    for i in range(3):
        ry = iy + 112 + i * 38
        draw_keycap(fb, tx, ry, str(i + 1), scale=2, color=T.CYAN)
        draw_text(fb, tx + 40, ry + 6, "镜面 " + MIRROR_NAMES[i], T.WHITE, scale=2)
    fb.line(tx, iy + 236, ix + iw - 24, iy + 236, (44, 62, 100), 1, caps=False)
    draw_text(fb, tx, iy + 246, " /  右→上  上→右  左→下  下→左", T.CYAN_SOFT, scale=2)
    draw_text(fb, tx, iy + 268, " \\  右→下  下→右  左→上  上→左", T.AMBER, scale=2)
    draw_text(fb, tx, iy + 290, " |  右→左  左→右   —  上→下  下→上", T.MUTED, scale=2)
    fb.line(tx, iy + 318, ix + iw - 24, iy + 318, (44, 62, 100), 1, caps=False)
    draw_text(fb, tx, iy + 326, "光束状态", T.CYAN_SOFT, scale=2)
    draw_text(fb, tx, iy + 404, "光束越界即裁剪 // COHEN-SUTHERLAND", T.DIM, scale=2)
    draw_text(fb, tx, iy + 430, "网格 8X7 // 3 镜面 // 3 障碍", T.DIM, scale=2)

    y = 660
    x = 160
    for label in ("1", "2", "3"):
        x += draw_keycap(fb, x, y, label, scale=2, color=T.CREAM) + 5
    draw_text(fb, x + 4, y + 6, "旋转镜面 45 度", T.MUTED, scale=2)
    x = 440
    x += draw_keycap(fb, x, y, "ESC", scale=2, color=T.CREAM) + 6
    draw_text(fb, x, y + 6, "返回", T.MUTED, scale=2)
    x = 590
    x += draw_keycap(fb, x, y, "H", scale=2, color=T.CREAM) + 6
    draw_text(fb, x, y + 6, "提示", T.MUTED, scale=2)
    draw_text(fb, 1130, y + 6, "每面镜需旋转 2 次", T.DIM, scale=2, align="right")


def draw_relay_dynamic(fb: Framebuffer, game) -> None:
    solved = bool(game.seals.get("relay"))
    t = game.time
    pulse = 0.5 + 0.5 * math.sin(t * 3.4)
    rcx, rcy = cell_center(*RECEIVER_CELL)
    if solved:
        fb.circle(rcx, rcy, 25 + 2 * pulse, T.CYAN_BRIGHT, 2)
        for k in range(4):
            ang = math.radians(45 + 90 * k + t * 30)
            fb.line(rcx + 33 * math.cos(ang), rcy + 33 * math.sin(ang),
                    rcx + 40 * math.cos(ang), rcy + 40 * math.sin(ang), T.WHITE, 2, caps=False)
    # railway signal: coral = line blocked, green = clear to depart
    cell_sz = RELAY_GRID[2]
    sgx, sgy = rcx + 40, rcy - 46
    r_lamp = max(3, int(cell_sz * 0.12))
    c1x, c1y = sgx + 14, sgy + 13
    c2x, c2y = sgx + 14, sgy + 31
    if solved:
        fb.fill_circle(c1x, c1y, r_lamp, (70, 32, 38))
        fb.glow(c2x, c2y, 18, T.GREEN, 0.55, 3)
        fb.fill_circle(c2x, c2y, r_lamp, T.GREEN)
        fb.fill_circle(c2x, c2y, max(1, r_lamp // 3), T.CREAM_LIGHT)
    else:
        fb.glow(c1x, c1y, 18, T.CORAL_LIGHT, 0.55, 3)
        fb.fill_circle(c1x, c1y, r_lamp, T.CORAL_LIGHT)
        fb.fill_circle(c1x, c1y, max(1, r_lamp // 3), T.CREAM_LIGHT)
        fb.fill_circle(c2x, c2y, r_lamp, (26, 46, 38))
    fb.circle(c1x, c1y, r_lamp, T.INK, 2)
    fb.circle(c2x, c2y, r_lamp, T.INK, 2)

    gx0, gy0, cell, _cols, _rows = RELAY_GRID
    for i, orient in enumerate(game.relay["mirrors"]):
        hint_flip = bool(game.hint) and not solved and orient != SOLUTION[i]
        _draw_mirror(fb, i, orient, game.hover_mirror == i and not solved, hint_flip,
                     float(game.relay["flash"][i]), t)
        gx, gy = MIRROR_CELLS[i]
        draw_text(fb, gx0 + (gx + 1) * cell - 8, gy0 + gy * cell + 5, orient,
                  T.CYAN_BRIGHT if not hint_flip else T.AMBER, scale=1, align="right")

    _draw_beam(fb, game, solved, t)

    if solved:
        label = "信标已全亮"
        bw = text_width(label, 2) + 64
        bx, by, bh = 416 - bw // 2, 185, 36
        draw_pill(fb, bx, by, bw, bh, fill=T.GREEN, alpha=1.0, border=T.CYAN_BRIGHT, border_width=2)
        fb.fill_circle(bx + 22, by + 18, 5, T.INK)
        draw_text(fb, bx + bw // 2 + 8, by + 11, label, T.INK, scale=2, align="center")
        timer = float(game.relay.get("close_timer", 0.0))
        if timer > 0:
            frac = max(0.0, min(1.0, timer / 1.6))
            fb.fill_rect(bx, by + bh + 4, bw, 3, (30, 48, 76))
            fb.fill_rect(bx, by + bh + 4, int(bw * frac), 3, T.AMBER)

    tx = 724
    iy = 176
    for i in range(3):
        ry = iy + 112 + i * 38
        orient = game.relay["mirrors"][i]
        needs = (orient != SOLUTION[i])
        draw_text(fb, tx + 196, ry + 2, orient, T.AMBER if (game.hint and needs and not solved) else T.CYAN_BRIGHT, scale=3)
        if game.hint and not solved:
            draw_text(fb, tx + 246, ry + 6, "旋转" if needs else "已对", T.AMBER if needs else T.GREEN, scale=2)

    trace = game.relay["trace"] or {"status": "routing", "bounces": 0, "clips": 0}
    status = trace["status"]
    if solved or status == "solved":
        st_txt, st_col = "信标全亮。这条新航线，归我们了。", T.GREEN
    elif status == "blocked":
        st_txt, st_col = "光束被阻挡", T.AMBER
    elif status == "loop":
        st_txt, st_col = "光束陷入循环", T.RED
    elif status == "exit":
        st_txt, st_col = "光束逸出网格", T.AMBER
    else:
        st_txt, st_col = "正在追踪……", T.CYAN
    draw_text(fb, tx, iy + 348, st_txt, st_col, scale=2)
    draw_text(fb, tx, iy + 376, f"反射 {trace.get('bounces', 0)}   裁剪 {trace.get('clips', 0)}   旋转 {game.relay['flips']}", T.CREAM, scale=2)

    draw_button(fb, *RELAY_BACK, "返回", hovered=(game.hover_button == "relay_back"), primary=False, scale=2)


# ---------------------------------------------------------------------------
# Prism pillar overlay (third seal)
# ---------------------------------------------------------------------------
PILLAR_RING_Y = (120, 190, 260)  # ring centres, offsets from PILLAR_VIEW top


def pillar_ring_center(index: int) -> tuple[float, float]:
    x, y, w, h = PILLAR_RINGS[index]
    return x + w * 0.30, y + h / 2.0


def build_pillar(fb: Framebuffer, game) -> None:
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.64)
    px, py, pw, ph = PILLAR_PANEL
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.CYAN, cut=20, alpha=0.96)
    draw_text(fb, 190, 108, "校准三 // 星海滤镜", T.WHITE, scale=4)
    quote = "“把多余的杂光滤掉，看清楚前面有什么。”"
    draw_text(fb, 190, 146, quote, T.AMBER_BRIGHT, scale=2)
    draw_text(fb, 190 + text_width(quote, 2), 146, "——对照墙上航标旗，把三枚棱镜环转到对应颜色", T.MUTED, scale=2)
    fb.line(190, 172, 1090, 172, T.CYAN_DIM, 1, caps=False)

    vx, vy, vw, vh = PILLAR_VIEW
    fb.chamfer_polygon(vx, vy, vw, vh, 12, fill=T.PANEL_DEEP, border=T.PANEL_EDGE, border_width=1, alpha=0.96)
    draw_text(fb, vx + vw // 2, vy + vh - 24, "三环同色即校准", T.DIM, scale=2, align="center")

    for i, (x, y, w, h) in enumerate(PILLAR_RINGS):
        fb.chamfer_polygon(x, y, w, h, 10, fill=T.CARD, border=T.PANEL_EDGE, border_width=1, alpha=0.96)
        draw_keycap(fb, x + 18, y + 34, str(i + 1), scale=2, color=T.CREAM)
        draw_text(fb, x + 62, y + 16, PILLAR_RING_NAMES[i], T.WHITE, scale=3)
        draw_text(fb, x + w - 18, y + 16, "目标", T.DIM, scale=2, align="right")
        # target swatch (small diamond) on the far right
        draw_diamond(fb, x + w - 40, y + 58, 13, fill=T.PILLAR_COLORS[PILLAR_TARGET[i]], border=T.INK, width=2)

    y = 668
    x = 190
    for label in ("1", "2", "3"):
        x += draw_keycap(fb, x, y, label, scale=2, color=T.CREAM) + 6
    draw_text(fb, x + 4, y + 6, "旋转棱镜环", T.MUTED, scale=2)
    x = 470
    x += draw_keycap(fb, x, y, "ESC", scale=2, color=T.CREAM) + 6
    draw_text(fb, x, y + 6, "返回", T.MUTED, scale=2)
    draw_text(fb, 1090, y + 6, "点击色环同样可旋转", T.DIM, scale=2, align="right")


def _pillar_body(fb: Framebuffer, vx: float, vy: float, vw: float) -> None:
    """Static shaft/capital/base of the pillar illustration (drawn between the
    back and front arcs of each ring so the rings wrap around the column)."""
    cx = vx + vw // 2
    # capital
    fb.fill_rect(cx - 74, vy + 14, 148, 14, (96, 58, 98))
    fb.fill_rect(cx - 62, vy + 28, 124, 22, (232, 140, 114))
    # shaft
    shaft = [(cx - 44, vy + 50), (cx + 44, vy + 50), (cx + 36, vy + 326), (cx - 36, vy + 326)]
    fb.polygon(shaft, (216, 124, 108))
    fb.polygon([(cx - 44, vy + 50), (cx - 16, vy + 50), (cx - 12, vy + 326), (cx - 36, vy + 326)], (244, 168, 138))
    for k in range(-2, 3):
        fx = cx + k * 15
        fb.line(fx, vy + 54, fx * 0.98 + cx * 0.02, vy + 322, (176, 92, 96), 1, alpha=0.55, caps=False)
    # base
    fb.fill_rect(cx - 58, vy + 326, 116, 24, (96, 58, 98))
    fb.fill_rect(cx - 76, vy + 350, 152, 18, (232, 140, 114))
    fb.polygon_outline(shaft, T.INK, 2, closed=True, caps=False)
    fb.polygon_outline([(cx - 74, vy + 14), (cx + 74, vy + 14), (cx + 74, vy + 28), (cx - 74, vy + 28)], T.INK, 2, closed=True, caps=False)
    fb.polygon_outline([(cx - 76, vy + 350), (cx + 76, vy + 350), (cx + 76, vy + 368), (cx - 76, vy + 368)], T.INK, 2, closed=True, caps=False)


def draw_pillar_dynamic(fb: Framebuffer, game) -> None:
    solved = bool(game.seals.get("pillar"))
    t = game.time
    pulse = 0.5 + 0.5 * math.sin(t * 3.4)
    vx, vy, vw, vh = PILLAR_VIEW
    cx = vx + vw // 2
    steps = 16

    def arc_pts(off: int, rx: float, ry: float, back: bool) -> list[tuple[float, float]]:
        # back = upper half (phi in [pi, 2pi]) drawn behind the shaft,
        # front = lower half (phi in [0, pi]) drawn in front of it.
        a0, a1 = (math.pi, 2.0 * math.pi) if back else (0.0, math.pi)
        return [(cx + rx * math.cos(a0 + (a1 - a0) * k / steps),
                 vy + off + ry * math.sin(a0 + (a1 - a0) * k / steps)) for k in range(steps + 1)]

    # 1) back halves of the rings sit behind the pillar
    for i, off in enumerate(PILLAR_RING_Y):
        ci = game.pillar["rings"][i]
        col = T.PILLAR_COLORS[ci]
        back = arc_pts(off, 64, 19, back=True)
        fb.polyline(back, T.INK, 11, caps=True)
        fb.polyline(back, tuple(int(v * 0.72) for v in col), 7, caps=True)

    # 2) pillar body occludes the back arcs
    _pillar_body(fb, vx, vy, vw)

    # 3) front halves of the rings pass in front of the shaft
    for i, off in enumerate(PILLAR_RING_Y):
        ci = game.pillar["rings"][i]
        col = T.PILLAR_COLORS[ci]
        aligned = (ci == PILLAR_TARGET[i]) or solved
        hovered = (game.hover_ring == i) and not solved
        flash = float(game.pillar["flash"][i])
        front = arc_pts(off, 64, 19, back=False)
        if aligned:
            fb.glow(cx, vy + off + 10, 70, col, 0.26, 4)
        if hovered:
            fb.polyline(arc_pts(off, 72, 24, back=True), T.AMBER, 2, caps=True)
            fb.polyline(arc_pts(off, 72, 24, back=False), T.AMBER, 2, caps=True)
        fb.polyline(front, T.INK, 11, caps=True)
        fb.polyline(front, col, 7, caps=True)
        fb.polyline([(px, py - 3) for px, py in front], tuple(min(255, v + 40) for v in col), 2, caps=False)
        if flash > 0:
            fb.polyline(arc_pts(off, 64 + (1.0 - flash) * 24, 19 + (1.0 - flash) * 8, back=False),
                        col, 2, caps=True, alpha=flash)
        # front rune stud on the ring
        fx, fy = cx + 46, vy + off + 13
        draw_diamond(fb, fx, fy, 8, fill=col, border=T.INK, width=1)

    for i, (x, y, w, h) in enumerate(PILLAR_RINGS):
        ci = game.pillar["rings"][i]
        col = T.PILLAR_COLORS[ci]
        aligned = (ci == PILLAR_TARGET[i]) or solved
        hovered = (game.hover_ring == i) and not solved
        if hovered:
            fb.chamfer_polygon(x, y, w, h, 10, fill=None, border=T.AMBER, border_width=2, alpha=0.9)
        # current colour swatch
        swx, swy = x + w - 150, y + 58
        if aligned:
            fb.glow(swx, swy, 34, T.GREEN, 0.22, 3)
        draw_diamond(fb, swx, swy, 24, fill=col, border=T.CYAN_BRIGHT if hovered else T.INK, width=2)
        draw_text(fb, x + w - 150, y + 16, PILLAR_COLOR_NAMES[ci], T.CREAM, scale=2, align="center")
        draw_text(fb, x + w - 190, y + 46, "→", T.DIM, scale=2, align="center")
        if solved:
            status, scol = "已校准", T.GREEN
        elif aligned:
            status, scol = "已对齐", T.GREEN
        elif game.hint:
            status, scol = "待旋转", T.AMBER
        else:
            status, scol = "待校准", T.MUTED
        draw_text(fb, x + 62, y + 56, status, scol, scale=2)

    if solved:
        label = "视野清爽。窗外的风景，差不多该登场了。"
        bw = text_width(label, 2) + 64
        bx = vx + (vw - bw) // 2
        by = vy + vh - 64
        draw_pill(fb, bx, by, bw, 36, fill=T.GREEN, alpha=1.0, border=T.CYAN_BRIGHT, border_width=2)
        fb.fill_circle(bx + 22, by + 18, 5, T.INK)
        draw_text(fb, vx + vw // 2 + 8, by + 11, label, T.INK, scale=2, align="center")

    draw_button(fb, *PILLAR_BACK, "返回", hovered=(game.hover_button == "pillar_back"), primary=False, scale=2)


# ---------------------------------------------------------------------------
# Manual overlay
# ---------------------------------------------------------------------------
def build_help(fb: Framebuffer, game) -> None:
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.68)
    px, py, pw, ph = HELP_PANEL
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.CYAN, cut=20, alpha=0.96)
    draw_text(fb, 246, 134, "生存手册 // 观测车厢", T.WHITE, scale=4)
    fb.line(246, 176, 1034, 176, T.CYAN_DIM, 1, caps=False)

    lx, rx = 246, 640
    y = 196
    draw_text(fb, lx, y, "目标", T.CYAN, scale=2)
    for line in ("唤醒跃迁车门，需要", "先完成三项校准，然后", "踏入其中即可驶向群星。", "", "1  校准跃迁引擎", "2  铺设星轨信标", "3  调准星海滤镜", "4  点击开启的跃迁车门"):
        y += 24
        col = T.CREAM if line[:1] not in "1234" else T.AMBER
        draw_text(fb, lx, y, line, col, scale=2)
    y += 36
    draw_text(fb, lx, y, "操作", T.CYAN, scale=2)
    for line in ("鼠标   点击物体 / 按钮", "A D    偏航      W S  俯仰", "Q E    翻滚", "1 2 3  翻转镜面 / 棱镜环", "TAB    星海 / 航图", "H      提示      F1  手册", "R      重开      ESC 返回", "F2 分辨率   F11 全屏"):
        y += 24
        draw_text(fb, lx, y, line, T.MUTED, scale=2)

    y = 196
    draw_text(fb, rx, y, "渲染管线", T.CYAN, scale=2)
    rows = [
        ("直线", "Bresenham + 线宽偏移"),
        ("圆", "中点圆 · 八向对称"),
        ("椭圆", "中点椭圆 · 两区域"),
        ("多边形", "扫描线 ET + AET 填充"),
        ("裁剪", "Cohen-Sutherland 光束"),
        ("", "Liang-Barsky 光线"),
        ("", "Sutherland-Hodgman 多边形"),
        ("文字", "5X7 手写点阵 + 中文点阵"),
        ("三维", "多面体 + 画家算法"),
        ("矩阵", "3X3 / 4X4 齐次变换"),
        ("显示", "OpenGL 3.3 单四边形贴图"),
    ]
    for label, text in rows:
        y += 24
        if label:
            draw_text(fb, rx, y, label, T.AMBER, scale=2)
        draw_text(fb, rx + 104, y, text, T.CREAM if label else T.MUTED, scale=2)
    y += 30
    draw_text(fb, rx, y, "拉丁字符：手写 5X7 点阵字库。", T.CYAN_SOFT, scale=2)
    y += 22
    draw_text(fb, rx, y, "中文字形：系统字体转点阵缓存。", T.CYAN_SOFT, scale=2)

    draw_text(fb, 640, 650, "所有像素均由软件光栅化生成，再由 OpenGL 一次贴图显示。", T.DIM, scale=2, align="center")


def draw_help_dynamic(fb: Framebuffer, game) -> None:
    draw_button(fb, *HELP_CLOSE, "关闭", hovered=(game.hover_button == "help_close"), primary=False, scale=2)


# ---------------------------------------------------------------------------
# Victory overlay
# ---------------------------------------------------------------------------
def draw_win_streaks(fb: Framebuffer, game) -> None:
    """Thin amber / cyan light trails skimming right-to-left across the top and
    bottom margins, like starlight sliding past the carriage window."""
    t = float(game.time)
    w = float(W)
    streaks = (
        # (y, length, speed px/s, phase, colour)
        (28, 56, 340, 0.05, T.AMBER),
        (58, 38, 420, 0.42, T.CYAN),
        (84, 68, 300, 0.74, T.AMBER_BRIGHT),
        (722, 44, 400, 0.18, T.CYAN),
        (748, 64, 330, 0.56, T.AMBER),
        (778, 34, 460, 0.88, T.CYAN_BRIGHT),
    )
    for y, ln, spd, ph, col in streaks:
        span = w + ln + 80.0
        xr = w + 40.0 - ((ph * span + spd * t) % span)
        fb.line(xr - ln, y, xr, y, col, 2, alpha=0.55, caps=True)
        fb.line(xr - ln * 0.35, y, xr, y, T.WHITE, 1, alpha=0.30, caps=True)


def draw_confetti(fb: Framebuffer, game) -> None:
    """Stardust fragments: four-point sparkles, streaks and drifting motes that
    twinkle while they fall across the margins of the victory panel."""
    t = float(game.time)
    for p in game.confetti:
        x, y, rot, size = p["x"], p["y"], p["rot"], p["size"]
        col = p["color"]
        tw = 0.62 + 0.38 * math.sin(t * 3.1 + p.get("tw", 0.0))
        if p["shape"] == 0:
            # four-point sparkle
            pts = []
            for k in range(8):
                ang = rot + k * 45.0
                rad = size * 1.5 if k % 2 == 0 else size * 0.40
                dx, dy = rotate_point_2d(rad, 0, ang)
                pts.append((x + dx, y + dy))
            fb.polygon(pts, col, alpha=tw)
        elif p["shape"] == 1:
            dx, dy = rotate_point_2d(size * 1.7, 0, rot)
            fb.line(x - dx, y - dy, x + dx, y + dy, col, 2, alpha=tw, caps=True)
        else:
            fb.fill_circle(x, y, max(2, size * 0.45), col, alpha=tw)
            fb.fill_circle(x, y, max(1, size * 0.20), T.WHITE, alpha=tw * 0.8)


def _build_win_emotion(fb: Framebuffer, game) -> None:
    """Page 0: quiet emotional landing right after the ending video."""
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.66)
    px, py, pw, ph = WIN_PANEL
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.CYAN_DIM, cut=22, alpha=0.97)
    draw_text(fb, px + pw - 34, py + 20, "TICKET VERIFIED", (62, 78, 100), scale=2, align="right")

    draw_text(fb, 640, 204, "愿此行，终抵群星。", T.AMBER_BRIGHT, scale=8, align="center")
    for sx in (330, 950):
        draw_diamond(fb, sx, 232, 9, fill=T.CYAN, border=T.INK, width=1)

    draw_text(fb, 640, 372, "车厢会积灰，航图会褪色，总有人会在某个站台提前下车。", T.CREAM, scale=3, align="center")
    draw_text(fb, 640, 422, "但只要还有人愿意修好这台引擎、泡一杯热咖啡，星穹列车就永远不会停下。",
              T.CYAN_SOFT, scale=3, align="center")


def _build_win_report(fb: Framebuffer, game) -> None:
    """Page 1: crisp engineering log with wider spacing and no redundant hints."""
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.58)
    px, py, pw, ph = WIN_PANEL
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.AMBER, cut=22, alpha=0.96)
    draw_text(fb, 640, 132, "观测车厢 // 三道校准完成", T.AMBER, scale=2, align="center")
    draw_text(fb, px + pw - 34, py + 20, "TICKET VERIFIED", (96, 122, 146), scale=2, align="right")
    draw_text(fb, 640, 164, "航行记录", T.CREAM_LIGHT, scale=7, align="center")
    for sx in (488, 792):
        draw_diamond(fb, sx, 192, 8, fill=T.CYAN, border=T.INK, width=1)

    mode_txt = "航图模式" if game.mode == "blueprint" else "星海模式"
    stats = [
        ("用时", fmt_time(game.elapsed)),
        ("引擎操作", str(game.stats["core_steps"])),
        ("镜面旋转", str(game.stats["mirror_flips"])),
        ("色环旋转", str(game.stats.get("ring_spins", 0))),
        ("最终视图", mode_txt),
    ]
    card_w, gap = 158, 18
    x0 = (W - (5 * card_w + 4 * gap)) // 2
    for i, (label, value) in enumerate(stats):
        cx = x0 + i * (card_w + gap)
        cy = 268
        fb.chamfer_polygon(cx, cy, card_w, 112, 10, fill=T.CARD, border=T.PANEL_EDGE, border_width=2, alpha=0.96)
        draw_text(fb, cx + card_w // 2, cy + 14, label, T.MUTED, scale=2, align="center")
        vs = 3 if len(value) <= 6 else 2
        draw_text(fb, cx + card_w // 2, cy + (48 if vs == 3 else 58), value, T.CREAM_LIGHT, scale=vs, align="center")
        fb.fill_circle(cx + card_w // 2, cy + 100, 3, T.AMBER if i == 0 else T.CYAN)

    # dynamic remark based on total calibration steps (optimal route is 22)
    steps = int(game.stats["core_steps"]) + int(game.stats["mirror_flips"]) + int(game.stats.get("ring_spins", 0))
    if steps <= 28:
        comment = "校准得非常利落。那位红发领航员大概会请你喝一杯她亲手冲的咖啡——祝你好运。"
        ccol = T.AMBER_BRIGHT
    else:
        comment = "多试了几次也没关系。本来就没有谁能一次就找准新航线。"
        ccol = T.CYAN_SOFT
    draw_text(fb, 640, 412, comment, ccol, scale=2, align="center")
    draw_divider(fb, 250, 450, 780, (96, 86, 120))
    draw_text(fb, 640, 472, "这节车厢里的每一个像素，都出自手写算法。", T.CREAM, scale=2, align="center")
    draw_text(fb, 640, 500, "BRESENHAM // 中点 // 扫描线 // 裁剪 // 变换", T.CYAN_SOFT, scale=2, align="center")
    bounces = game.relay["trace"].get("bounces", 3) if game.relay["trace"] else 3
    draw_text(fb, 640, 528, f"校准 3/3   //   光束反射 {bounces} 次   //   引擎已锁定", T.MUTED, scale=2, align="center")


def build_win(fb: Framebuffer, game) -> None:
    if getattr(game, "win_page", 0) == 0:
        _build_win_emotion(fb, game)
    else:
        _build_win_report(fb, game)


def draw_win_dynamic(fb: Framebuffer, game) -> None:
    if getattr(game, "win_page", 0) == 0:
        draw_button(fb, *WIN_RECORD, "查看航行记录 [Space]",
                    hovered=(game.hover_button == "win_record"), primary=True, color=T.AMBER, scale=3)
        draw_text(fb, WIN_EMOTION_BACK[0] + WIN_EMOTION_BACK[2] - 6, WIN_EMOTION_BACK[1] + 7,
                  "ESC 返回标题", T.DIM, scale=1, align="right")
        return
    draw_win_streaks(fb, game)
    draw_button(fb, *WIN_AGAIN, "再玩一次 [R]", hovered=(game.hover_button == "win_again"), primary=True, color=T.AMBER, scale=2)
    draw_button(fb, *WIN_TITLE, "返回标题 [ESC]", hovered=(game.hover_button == "win_title"), primary=False, color=T.CYAN, scale=2)
    draw_button(fb, *WIN_EXIT, "退出", hovered=(game.hover_button == "win_exit"), primary=False, color=T.CORAL, scale=2)


# ---------------------------------------------------------------------------
# Persistent top-right music bar (drawn on every screen)
# ---------------------------------------------------------------------------
def draw_audio_bar(fb: Framebuffer, game) -> None:
    bgm = getattr(game, "bgm", None)
    if bgm is None or game.state in ("ending_video", "ending", "won"):
        return
    tx, ty, tw, th = AUDIO_TOGGLE
    sx, sy, sw, sh = AUDIO_SLIDER
    fb.chamfer_polygon(tx - 8, ty - 3, (sx + sw) - (tx - 8) + 8, th + 6, 8,
                       fill=(14, 14, 30), border=(72, 78, 118), border_width=1, alpha=0.94)

    on = bool(bgm.enabled)
    hover_t = (game.hover_button == "bgm_toggle")
    draw_pill(fb, tx, ty, tw, th, fill=(34, 62, 82) if hover_t else (26, 52, 70),
              alpha=0.96, border=T.CYAN if on else (104, 98, 144), border_width=2)
    draw_text(fb, tx + tw // 2, ty + 8, "音乐 开" if on else "音乐 关",
              T.CREAM_LIGHT if on else T.MUTED, scale=2, align="center")

    draw_text(fb, sx + 6, sy + 8, "音量", T.MUTED, scale=2)
    track_x, track_y, track_w = sx + 40, sy + 14, sw - 52
    fb.fill_rect(track_x, track_y, track_w, 4, (54, 58, 92))
    knob_x = track_x + track_w * max(0.0, min(1.0, float(bgm.volume)))
    fb.fill_rect(track_x, track_y, max(0, int(knob_x - track_x)), 4, T.CYAN if on else (92, 96, 128))
    hover_s = (game.hover_button == "bgm_slider") or getattr(game, "dragging_volume", False)
    fb.fill_circle(knob_x, track_y + 2, 6 if hover_s else 5,
                   T.CREAM_LIGHT if hover_s else T.CYAN, 0.95)
    fb.circle(knob_x, track_y + 2, 6 if hover_s else 5, T.INK, 1)


# ---------------------------------------------------------------------------
# Display settings overlay
# ---------------------------------------------------------------------------
def _display_info(game) -> tuple[tuple[int, int], bool]:
    """Return (current resolution, is_fullscreen) from the display controller."""
    disp = getattr(game, "display", None)
    if disp is None:
        return (1280, 800), False
    return disp.current_resolution(), disp.is_fullscreen()


def build_settings(fb: Framebuffer, game) -> None:
    fb.fill_rect(0, 0, W, H, (8, 8, 22), 0.68)
    px, py, pw, ph = SETTINGS_PANEL
    draw_panel(fb, px, py, pw, ph, fill=T.PANEL, border=T.CYAN, cut=20, alpha=0.96)
    draw_text(fb, 282, 134, "显示设置 // 分辨率与全屏", T.WHITE, scale=4)
    fb.line(282, 180, 998, 180, T.CYAN_DIM, 1, caps=False)

    cur, fs = _display_info(game)
    draw_text(fb, 282, 202, "渲染分辨率（预设档位，真实重绘更清晰）", T.CYAN, scale=2)
    draw_text(fb, 282, 230, f"当前：{cur[0]}×{cur[1]}    逻辑画布：1280×800", T.MUTED, scale=2)
    draw_text(fb, 282, 386, "窗口模式", T.CYAN, scale=2)
    draw_text(fb, 282, 492, "F2 循环预设分辨率   //   F11 全屏 / 窗口   //   右上角按钮可全屏", T.DIM, scale=2)
    draw_text(fb, 282, 522, "ESC 返回", T.MUTED, scale=2)


def draw_settings_dynamic(fb: Framebuffer, game) -> None:
    cur, fs = _display_info(game)
    for i, (w, h) in enumerate(res_presets()):
        if i >= len(RES_BUTTONS):
            break
        rect = RES_BUTTONS[i]
        active = (cur == (w, h)) and not fs
        hovered = (game.hover_button == f"res_{i}")
        draw_button(fb, *rect, f"{w}×{h}", hovered=hovered, primary=active,
                    color=T.CYAN, scale=2)
    draw_button(fb, *SETTINGS_FS_BTN,
                "切换为窗口模式 [F11]" if fs else "切换为全屏 [F11]",
                hovered=(game.hover_button == "settings_fs"), primary=False,
                color=T.AMBER if fs else T.CYAN, scale=2)
    draw_button(fb, *SETTINGS_CLOSE, "返回", hovered=(game.hover_button == "settings_close"),
                primary=False, scale=2)
