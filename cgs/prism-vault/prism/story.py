"""Story layer: the prologue and the ending, told as illustrated pages.

Every illustration is assembled from the same software primitives as the rest
of the game (gradient polygons, midpoint circles/ellipses, Bresenham strokes,
glows and the bitmap font).  A page is split into a cached static layer
(background, illustration card, heading, page dots) and a cheap dynamic pass
(typewriter body text, fade-in, navigation buttons).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from . import theme as T
from .font import draw_text, text_width
from .meshes import draw_icosa
from .raster import Framebuffer, lerp_color
from .transform import IsoProjector, euler_core_matrix
from .ui import chamfer_pts, draw_button, draw_diamond, draw_panel

W, H = 1280, 800

ART_RECT = (92, 146, 472, 508)      # outer card (x, y, w, h)
TEXT_X = 624
KICKER_Y = 150
TITLE_Y = 176
DIVIDER_Y = 228
BODY_Y = 256
LINE_H = 38
BLANK_H = 18
CPS = 26.0                           # typewriter characters per second

STORY_NEXT = (1036, 722, 168, 46)
STORY_SKIP = (900, 722, 124, 46)

BODY = (240, 232, 222)
DIMTXT = (150, 140, 172)


@dataclass(frozen=True)
class StoryPage:
    kicker: str
    title: str
    lines: tuple[str, ...]
    art: str
    caption: str


INTRO_PAGES: tuple[StoryPage, ...] = (
    StoryPage(
        "序章 · 一", "第七层",
        (
            "雾港的灯塔有七层。小时候，你总坐在",
            "第七层的台阶上，看外公校准棱镜、拨正镜面，",
            "把黄昏切成一片片光，送到每一艘晚归的船上。",
            "",
            "他说，灯不是用来照亮海的。",
            "灯是用来告诉海上的人——有人在等你。",
        ),
        "lighthouse", "雾港 · 第七层",
    ),
    StoryPage(
        "序章 · 二", "最后一个黄昏",
        (
            "后来，船少了，雾散了，灯塔一层层暗下去。",
            "外公走的那天，第七层还亮着。",
            "",
            "他在门上留了一句话：",
            "",
            "“光不会自己找到路。",
            "它得有人记得，它该往哪里去。”",
        ),
        "letter", "他留在桌上的信",
    ),
    StoryPage(
        "序章 · 三", "回到第七层",
        (
            "很多年后，你推开那扇门。",
            "房间里的一切都停在那个黄昏：",
            "晶体偏了角度，镜子倒向一边，",
            "光束在墙角熄灭，传送门沉睡着。",
            "",
            "桌上没有灰。像是有人每天都会来，",
            "擦一遍，再等一等。",
        ),
        "door", "停在黄昏里的密室",
    ),
    StoryPage(
        "序章 · 四", "把光点亮",
        (
            "校准核心，是让心回到它本来的方向；",
            "引光入器，是让光抵达它该去的地方。",
            "",
            "两道封印都亮起时，门会醒来。",
            "别怕——门的那边不是远方，",
            "是你终于愿意带着这盏灯，走进的清晨。",
        ),
        "seals", "两道封印，一把钥匙",
    ),
)

ENDING_PAGES: tuple[StoryPage, ...] = (
    StoryPage(
        "尾声 · 一", "门醒了",
        (
            "传送门亮起的那一刻，整个房间像一只",
            "被点亮的灯笼。",
            "",
            "你听见很远的地方，有船笛响了一声。",
            "光从门里漫出来，落在你肩上，是暖的。",
        ),
        "gate", "第七层的门，终于醒来",
    ),
    StoryPage(
        "尾声 · 二", "门框上的字",
        (
            "门框内侧刻着一行歪歪扭扭的小字，",
            "是你小时候的字迹：",
            "",
            "“外公，我长大了也要当守灯人。”",
            "",
            "下面有人用很轻的刻痕补了一句：",
            "“不用当守灯人。只要记得，替我把灯留着。”",
        ),
        "inscription", "刻在门框上的两行字",
    ),
    StoryPage(
        "尾声 · 三", "走进清晨",
        (
            "你走进清晨。身后的第七层没有熄灭，",
            "它一直亮着。",
            "",
            "你终于明白：你没有修好一盏灯，",
            "你只是带着被照亮过的自己，成了光。",
        ),
        "dawn", "雾港的清晨",
    ),
)

PAGES = {"intro": INTRO_PAGES, "ending": ENDING_PAGES}


def page_chars(page: StoryPage) -> int:
    return sum(len(line) for line in page.lines)


def next_label(mode: str, index: int) -> str:
    pages = PAGES[mode]
    if index < len(pages) - 1:
        return "继续"
    return "踏入密室" if mode == "intro" else "走进清晨"


# ---------------------------------------------------------------------------
# Illustration helpers
# ---------------------------------------------------------------------------
def _vgrad(fb: Framebuffer, x: float, y: float, w: float, h: float, c_top, c_bottom, alpha: float = 1.0) -> None:
    fb.polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], c_top, alpha=alpha, color2=c_bottom)


def _stars(fb: Framebuffer, rng: random.Random, x: float, y: float, w: float, h: float, n: int,
           col=(255, 240, 214), rmax: int = 2) -> None:
    for _ in range(n):
        sx = x + rng.random() * w
        sy = y + rng.random() * h
        r = 1 if rng.random() < 0.78 else rmax
        fb.fill_circle(sx, sy, r, col, rng.uniform(0.35, 0.95))


def _hex_pts(cx: float, cy: float, r: float, rot: float = 0.0) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(math.radians(-90 + rot + 60 * k)), cy + r * math.sin(math.radians(-90 + rot + 60 * k)))
            for k in range(6)]


def _figure(fb: Framebuffer, cx: float, foot_y: float, h: float, body=(22, 17, 40), rim=(255, 200, 140),
            rim_side: int = 1, shadow: bool = True) -> None:
    """A small cloaked silhouette seen from behind, lit from one side."""
    head_r = h * 0.125
    head_cy = foot_y - h + head_r
    if shadow:
        pts = [(cx + h * 0.30 * math.cos(math.radians(a)), foot_y + h * 0.055 * math.sin(math.radians(a)))
               for a in range(0, 360, 30)]
        fb.polygon(pts, (8, 6, 18), alpha=0.45)
    fb.fill_circle(cx, head_cy, head_r, body)
    sy = head_cy + head_r * 0.85
    fb.polygon([(cx - h * 0.105, sy), (cx + h * 0.105, sy), (cx + h * 0.185, foot_y), (cx - h * 0.185, foot_y)], body)
    # rim light on the lit side
    rw = max(2, int(h * 0.028))
    fb.line(cx + rim_side * h * 0.095, sy + 3, cx + rim_side * h * 0.175, foot_y - 3, rim, rw, alpha=0.85, caps=False)
    fb.line(cx + rim_side * head_r * 0.55, head_cy - head_r * 0.75, cx + rim_side * head_r * 0.92, head_cy + head_r * 0.45,
            rim, rw, alpha=0.8, caps=False)


def _lighthouse(fb: Framebuffer, cx: float, base_y: float, s: float, lit: bool = True, beam_left: bool = True,
                beam_scale: float = 2.0) -> None:
    """Tapered lighthouse tower with gallery, lantern room, roof and optional beam."""
    top_w, bot_w = s * 0.125, s * 0.21
    dark = (32, 23, 54)
    body = [(cx - bot_w, base_y), (cx + bot_w, base_y), (cx + top_w, base_y - s * 0.72), (cx - top_w, base_y - s * 0.72)]
    fb.polygon(body, dark)
    # lit face on the left
    fb.polygon([(cx - bot_w, base_y), (cx - bot_w * 0.50, base_y), (cx - top_w * 0.50, base_y - s * 0.72),
                (cx - top_w, base_y - s * 0.72)], (208, 108, 102), alpha=0.9)
    # two painted bands
    for k in (0.30, 0.55):
        yk = base_y - s * 0.72 * k
        wk = bot_w - (bot_w - top_w) * k
        fb.line(cx - wk, yk, cx + wk, yk, (206, 120, 108), max(2, int(s * 0.022)), alpha=0.55, caps=False)
    gy = base_y - s * 0.72
    fb.fill_rect(cx - top_w * 1.55, gy - s * 0.055, top_w * 3.1, s * 0.055, (24, 17, 42))
    ly1 = gy - s * 0.055
    ly0 = ly1 - s * 0.13
    lx0, lx1 = cx - top_w * 0.95, cx + top_w * 0.95
    fb.fill_rect(lx0, ly0, lx1 - lx0, ly1 - ly0, (255, 226, 160) if lit else (70, 56, 92))
    if lit:
        cyb = (ly0 + ly1) / 2.0
        fb.glow(cx, cyb, s * 0.36, (255, 200, 120), 0.5, 4)
        fb.fill_rect(lx0 + 2, ly0 + 2, (lx1 - lx0) - 4, (ly1 - ly0) - 4, (255, 248, 226))
        if beam_left:
            bx0 = cx - top_w * 0.9
            fb.polygon([(bx0, cyb - 3), (bx0 - s * beam_scale, cyb - s * 0.24),
                        (bx0 - s * beam_scale, cyb + s * 0.17), (bx0, cyb + 3)], (255, 236, 190), alpha=0.15)
            fb.polygon([(bx0, cyb - 2), (bx0 - s * beam_scale * 0.62, cyb - s * 0.11),
                        (bx0 - s * beam_scale * 0.62, cyb + s * 0.08), (bx0, cyb + 2)], (255, 240, 200), alpha=0.14)
    else:
        fb.line(cx, ly0, cx, ly1, (40, 32, 62), 2, caps=False)
    roof = [(cx - top_w * 1.28, ly0), (cx + top_w * 1.28, ly0), (cx, ly0 - s * 0.11)]
    fb.polygon(roof, (24, 17, 42))
    fb.fill_circle(cx, ly0 - s * 0.125, max(2, s * 0.018), (24, 17, 42))


def _birds(fb: Framebuffer, x: float, y: float, s: float, col=(34, 26, 58)) -> None:
    fb.line(x - s, y, x, y + s * 0.45, col, 2, caps=False)
    fb.line(x, y + s * 0.45, x + s, y, col, 2, caps=False)


# ---------------------------------------------------------------------------
# Illustrations (each draws inside (x, y, w, h))
# ---------------------------------------------------------------------------
def _art_lighthouse(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random(101)
    horizon = y + h * 0.60
    _vgrad(fb, x, y, w, horizon - y, (40, 30, 88), (248, 140, 114))
    _stars(fb, rng, x + 6, y + 8, w - 12, (horizon - y) * 0.55, 26)
    sun_x = x + w * 0.26
    fb.glow(sun_x, horizon, 92, (255, 196, 128), 0.50, 5)
    fb.fill_circle(sun_x, horizon - 10, 30, (255, 226, 172))
    fb.fill_circle(sun_x, horizon - 10, 21, (255, 246, 222))
    # sea
    _vgrad(fb, x, horizon, w, y + h - horizon, (196, 112, 126), (30, 24, 68))
    for k in range(7):
        gy = horizon + 10 + k * 15
        gw = 22 + k * 9
        fb.line(sun_x - gw, gy, sun_x + gw, gy, (255, 214, 160), 2, alpha=max(0.10, 0.55 - k * 0.07), caps=False)
    for k in range(9):
        wy = horizon + 16 + k * 21
        wx = x + 20 + ((k * 53) % 150)
        fb.line(wx, wy, wx + 34 + (k % 3) * 12, wy, (220, 170, 200), 1, alpha=0.20, caps=False)
    # cliff
    cliff = [(x + w * 0.58, horizon + 34), (x + w * 0.70, horizon + 4), (x + w * 0.86, horizon - 8),
             (x + w, horizon - 16), (x + w, y + h), (x + w * 0.50, y + h)]
    fb.polygon(cliff, (26, 19, 48))
    fb.line(x + w * 0.58, horizon + 34, x + w * 0.86, horizon - 8, (236, 142, 112), 2, alpha=0.55, caps=False)
    # lighthouse + keeper's house
    lx = x + w * 0.80
    _lighthouse(fb, lx, horizon - 2, 218, lit=True, beam_left=True, beam_scale=1.35)
    hx, hy = lx - 86, horizon + 16
    fb.polygon([(hx, hy), (hx + 52, hy), (hx + 52, hy - 30), (hx, hy - 30)], (30, 22, 52))
    fb.polygon([(hx - 6, hy - 30), (hx + 58, hy - 30), (hx + 26, hy - 46)], (22, 16, 40))
    fb.fill_rect(hx + 18, hy - 20, 10, 12, (255, 216, 150))
    fb.glow(hx + 23, hy - 14, 16, (255, 196, 120), 0.5, 3)
    fb.fill_rect(hx + 38, hy - 22, 6, 22, (18, 14, 36))
    # foreground rock + grass line
    fg = [(x, y + h - 34), (x + w * 0.30, y + h - 54), (x + w * 0.56, y + h - 28), (x + w * 0.64, y + h), (x, y + h)]
    fb.polygon(fg, (18, 14, 38))
    fb.line(x + 6, y + h - 34, x + w * 0.30, y + h - 54, (226, 132, 108), 2, alpha=0.45, caps=False)
    _birds(fb, x + w * 0.36, y + h * 0.30, 8)
    _birds(fb, x + w * 0.42, y + h * 0.25, 6)
    _birds(fb, x + w * 0.20, y + h * 0.36, 5)


def _art_letter(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random(202)
    _vgrad(fb, x, y, w, h, (66, 42, 66), (28, 19, 42))
    desk_y = y + h * 0.50
    _vgrad(fb, x, desk_y, w, y + h - desk_y, (80, 48, 62), (42, 27, 46))
    for k in range(7):
        ly = desk_y + 14 + k * 26
        fb.line(x + 10, ly, x + w - 10, ly + 4, (38, 24, 44), 2, alpha=0.35, caps=False)
    fb.line(x, desk_y, x + w, desk_y, (110, 70, 86), 2, alpha=0.8, caps=False)
    # lamp top-right
    lx, ly = x + w - 84, y + 74
    fb.glow(lx, ly + 10, 150, (255, 186, 104), 0.42, 5)
    shade = [(lx - 44, ly + 22), (lx + 44, ly + 22), (lx + 24, ly - 26), (lx - 24, ly - 26)]
    fb.polygon(shade, (255, 196, 116), color2=(226, 132, 88))
    fb.polygon([(lx - 30, ly + 14), (lx + 30, ly + 14), (lx + 17, ly - 18), (lx - 17, ly - 18)], (255, 236, 186))
    fb.polygon_outline(shade, T.INK, 2, closed=True, caps=False)
    fb.line(lx, ly + 22, lx, ly + 82, T.INK, 4, caps=False)
    fb.ellipse(lx, ly + 84, 26, 8, T.INK, 4)
    # warm light pool on the desk
    pool = [(lx - 150 + 90 * math.cos(math.radians(a)), desk_y + 74 + 28 * math.sin(math.radians(a))) for a in range(0, 360, 20)]
    fb.polygon(pool, (255, 206, 140), alpha=0.10)
    # paper sheet (slightly tilted)
    p0, p1, p2, p3 = (x + 48, y + 190), (x + 318, y + 168), (x + 346, y + 398), (x + 76, y + 422)
    fb.polygon([(p0[0] + 8, p0[1] + 9), (p1[0] + 8, p1[1] + 9), (p2[0] + 8, p2[1] + 9), (p3[0] + 8, p3[1] + 9)], (10, 8, 22), alpha=0.45)
    fb.polygon([p0, p1, p2, p3], (252, 236, 206), color2=(230, 198, 162))
    fb.polygon_outline([p0, p1, p2, p3], (150, 104, 92), 1, closed=True, caps=False)
    # handwriting: wavy ink lines that follow the paper tilt
    def paper_pt(u: float, v: float) -> tuple[float, float]:
        top_x, top_y = p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u
        bot_x, bot_y = p3[0] + (p2[0] - p3[0]) * u, p3[1] + (p2[1] - p3[1]) * u
        return (top_x + (bot_x - top_x) * v, top_y + (bot_y - top_y) * v)
    rows = ((0.16, 0.80), (0.27, 0.88), (0.38, 0.72), (0.49, 0.84), (0.60, 0.64), (0.74, 0.42))
    for ri, (v, u_end) in enumerate(rows):
        pts = []
        for k in range(13):
            u = 0.10 + (u_end - 0.10) * k / 12.0
            wob = 0.012 * math.sin(k * 1.9 + ri * 1.3)
            pts.append(paper_pt(u, v + wob))
        fb.polyline(pts, (92, 58, 88), 2, alpha=0.78, caps=True)
    # signature flourish + wax seal
    fb.polyline([paper_pt(0.10, 0.86), paper_pt(0.18, 0.875), paper_pt(0.26, 0.855), paper_pt(0.34, 0.875)], (92, 58, 88), 2, caps=True)
    sx_, sy_ = paper_pt(0.80, 0.78)
    fb.fill_circle(sx_, sy_, 19, (188, 66, 82))
    fb.fill_circle(sx_, sy_, 15, (212, 88, 98))
    fb.polygon_outline(_hex_pts(sx_, sy_, 9), (255, 226, 190), 2, closed=True, caps=False)
    fb.polygon([(sx_ - 12, sy_ + 16), (sx_ - 4, sy_ + 16), (sx_ - 10, sy_ + 40)], (156, 52, 72))
    fb.polygon([(sx_ + 4, sy_ + 16), (sx_ + 12, sy_ + 16), (sx_ + 14, sy_ + 38)], (156, 52, 72))
    # envelope on the left, overlapping the sheet corner
    ex, ey = x + 26, y + 330
    env = [(ex, ey + 14), (ex + 108, ey), (ex + 118, ey + 78), (ex + 10, ey + 92)]
    fb.polygon([(px + 5, py + 6) for px, py in env], (10, 8, 22), alpha=0.4)
    fb.polygon(env, (176, 104, 104), color2=(128, 72, 88))
    fb.polygon_outline(env, T.INK, 2, closed=True, caps=False)
    fb.line(ex + 2, ey + 16, ex + 58, ey + 50, T.INK, 2, caps=False)
    fb.line(ex + 106, ey + 2, ex + 58, ey + 50, T.INK, 2, caps=False)
    fb.fill_circle(ex + 60, ey + 56, 8, (226, 96, 100))
    fb.circle(ex + 60, ey + 56, 8, T.INK, 2)
    # dust in the lamplight
    for _ in range(16):
        mx = lx - 150 + rng.random() * 190
        my = ly - 40 + rng.random() * 150
        fb.fill_circle(mx, my, 1 if rng.random() < 0.7 else 2, (255, 232, 190), rng.uniform(0.3, 0.75))


def _art_door(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random(303)
    _vgrad(fb, x, y, w, h, (78, 50, 84), (34, 24, 54))
    # masonry courses
    for k in range(12):
        by = y + 26 + k * 38
        fb.line(x + 4, by, x + w - 4, by, (40, 26, 60), 1, alpha=0.28, caps=False)
        for j in range(5):
            bx = x + ((j * 96 + (k % 2) * 48) % (w - 20)) + 10
            fb.line(bx, by, bx, by + 38, (40, 26, 60), 1, alpha=0.18, caps=False)
    floor_y = y + h - 96
    _vgrad(fb, x, floor_y, w, y + h - floor_y, (48, 30, 58), (24, 17, 40))
    fb.line(x, floor_y, x + w, floor_y, (18, 13, 36), 3, caps=False)
    # light shaft from the left
    fb.polygon([(x, y + 30), (x + w * 0.20, y + 30), (x + w * 0.54, floor_y), (x + w * 0.30, floor_y)], T.CREAM_LIGHT, alpha=0.07)
    fb.polygon([(x, y + 30), (x + w * 0.10, y + 30), (x + w * 0.40, floor_y), (x + w * 0.30, floor_y)], T.CREAM_LIGHT, alpha=0.05)
    # dormant hex door
    cx, cy = x + w * 0.55, y + 206
    fb.glow(cx, cy, 150, (30, 96, 120), 0.20, 4)
    for r, fill, outline, ow in ((152, (42, 30, 66), T.INK, 4), (134, (26, 44, 72), T.INK, 3), (112, (16, 36, 58), T.INK, 2)):
        fb.polygon(_hex_pts(cx, cy, r), fill)
        fb.polygon_outline(_hex_pts(cx, cy, r), outline, ow, closed=True, caps=False)
    for r, col, lw in ((92, (34, 108, 132), 2), (72, (30, 94, 118), 2), (50, (44, 132, 152), 2)):
        fb.polygon_outline(_hex_pts(cx, cy, r), col, lw, closed=True, caps=False)
    for k in range(6):
        ang = math.radians(-90 + 60 * k)
        bx, by = cx + 143 * math.cos(ang), cy + 143 * math.sin(ang)
        fb.fill_circle(bx, by, 6, (230, 196, 160))
        fb.circle(bx, by, 6, T.INK, 2)
        dx, dy = cx + 122 * math.cos(ang + 0.52), cy + 122 * math.sin(ang + 0.52)
        fb.fill_circle(dx, dy, 3, (54, 140, 160))
    fb.glow(cx, cy, 34, (40, 130, 150), 0.35, 3)
    fb.fill_circle(cx, cy, 6, (64, 160, 180))
    fb.fill_circle(cx, cy, 2, (210, 250, 250))
    # faint reflection on the floor
    refl = [(cx + 120 * math.cos(math.radians(a)), floor_y + 26 + 16 * math.sin(math.radians(a))) for a in range(0, 360, 20)]
    fb.polygon(refl, (54, 150, 170), alpha=0.12)
    # the visitor standing before the door
    fx, fy = x + w * 0.34, floor_y + 34
    _figure(fb, fx, fy, 136, body=(20, 15, 36), rim=(255, 204, 144), rim_side=-1)
    # drifting dust in the shaft
    for _ in range(18):
        mx = x + 20 + rng.random() * w * 0.40
        my = y + 60 + rng.random() * (h - 190)
        fb.fill_circle(mx, my, 1 if rng.random() < 0.75 else 2, (255, 232, 196), rng.uniform(0.25, 0.7))


def _art_seals(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    _vgrad(fb, x, y, w, h, (22, 24, 52), (13, 13, 32))
    for gx in range(int(x) + 10, int(x + w), 28):
        fb.line(gx, y, gx, y + h, (28, 44, 82), 1, alpha=0.55, caps=False)
    for gy in range(int(y) + 10, int(y + h), 28):
        fb.line(x, gy, x + w, gy, (28, 44, 82), 1, alpha=0.55, caps=False)
    # ---- left: core ----
    c1x, c1y = x + w * 0.26, y + 168
    fb.glow(c1x, c1y, 104, T.AMBER, 0.22, 4)
    fb.glow(c1x, c1y, 70, T.CYAN, 0.14, 3)
    proj = IsoProjector(c1x, c1y, 52.0)
    draw_icosa(fb, proj, euler_core_matrix(math.radians(30), math.radians(18), 0), radius=1.0, ghost=True,
               edge_color=T.AMBER, edge_width=2, vertex_dots=True, dot_color=T.AMBER_BRIGHT)
    for i, tgt in enumerate((60.0, 330.0, 45.0)):
        dx = c1x + (i - 1) * 62
        dy = y + 300
        fb.fill_circle(dx, dy, 22, (12, 14, 34))
        fb.circle(dx, dy, 22, (72, 94, 138), 2)
        for k in range(12):
            ang = math.radians(k * 30)
            major = (k % 3 == 0)
            fb.line(dx + 13 * math.sin(ang), dy - 13 * math.cos(ang),
                    dx + (17 if major else 15) * math.sin(ang), dy - (17 if major else 15) * math.cos(ang),
                    (104, 118, 164) if major else (52, 64, 104), 2 if major else 1, caps=False)
        ang = math.radians(tgt)
        fb.line(dx + 13 * math.sin(ang), dy - 13 * math.cos(ang),
                dx + 19 * math.sin(ang), dy - 19 * math.cos(ang), T.AMBER, 4, caps=False)
        fb.line(dx, dy, dx + 12 * math.sin(ang), dy - 12 * math.cos(ang), T.GREEN, 3, caps=True)
        fb.fill_circle(dx, dy, 3, T.CREAM_LIGHT)
    draw_text(fb, c1x, y + 340, "校准核心", T.CREAM, scale=2, align="center")
    fb.fill_circle(c1x - 62, y + 350, 3, T.AMBER)
    fb.fill_circle(c1x + 62, y + 350, 3, T.AMBER)
    # ---- divider ----
    fb.line(x + w * 0.5, y + 34, x + w * 0.5, y + h - 78, (54, 76, 120), 1, alpha=0.8, caps=False)
    draw_diamond(fb, x + w * 0.5, y + 28, 5, fill=T.AMBER)
    # ---- right: light relay ----
    cell = 23
    gx0, gy0 = x + w * 0.75 - 3 * cell, y + 118
    gw, gh = 6 * cell, 5 * cell
    fb.fill_rect(gx0, gy0, gw, gh, (11, 19, 40))
    for i in range(7):
        fb.line(gx0 + i * cell, gy0, gx0 + i * cell, gy0 + gh, (44, 72, 112), 1, caps=False)
    for j in range(6):
        fb.line(gx0, gy0 + j * cell, gx0 + gw, gy0 + j * cell, (44, 72, 112), 1, caps=False)

    def cc(gx: int, gy: int) -> tuple[float, float]:
        return (gx0 + (gx + 0.5) * cell, gy0 + (gy + 0.5) * cell)

    path = [cc(0, 3), cc(3, 3), cc(3, 1), cc(5, 1), cc(5, 4)]
    fb.polyline(path, (18, 84, 118), 8, caps=True)
    fb.polyline(path, (46, 190, 212), 4, caps=True)
    fb.polyline(path, T.WHITE, 1, caps=True)
    for (mgx, mgy), orient in (((3, 3), "/"), ((5, 1), "\\")):
        mx, my = cc(mgx, mgy)
        fb.fill_circle(mx, my, 10, (24, 34, 62))
        fb.circle(mx, my, 10, (100, 130, 176), 2)
        if orient == "/":
            fb.line(mx - 6, my + 6, mx + 6, my - 6, T.CREAM_LIGHT, 3, caps=True)
        else:
            fb.line(mx - 6, my - 6, mx + 6, my + 6, T.CREAM_LIGHT, 3, caps=True)
    sx, sy = cc(0, 3)
    fb.glow(sx, sy, 18, T.AMBER, 0.55, 3)
    fb.fill_circle(sx, sy, 7, T.AMBER)
    fb.circle(sx, sy, 7, T.INK, 2)
    rx, ry = cc(5, 4)
    fb.glow(rx, ry, 22, T.CYAN, 0.6, 3)
    fb.fill_circle(rx, ry, 8, T.CYAN_BRIGHT)
    fb.circle(rx, ry, 8, T.INK, 2)
    fb.fill_circle(rx, ry, 3, T.WHITE)
    c2x = x + w * 0.75
    draw_text(fb, c2x, y + 340, "引光入器", T.CREAM, scale=2, align="center")
    fb.fill_circle(c2x - 62, y + 350, 3, T.CYAN)
    fb.fill_circle(c2x + 62, y + 350, 3, T.CYAN)
    # corner ornaments
    for ox, oy in ((x + 22, y + 22), (x + w - 22, y + 22), (x + 22, y + h - 22), (x + w - 22, y + h - 22)):
        draw_diamond(fb, ox, oy, 4, fill=(72, 94, 138))


def _art_gate(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random(404)
    _vgrad(fb, x, y, w, h, (12, 12, 36), (16, 34, 60))
    cx, cy = x + w * 0.52, y + 214
    fb.glow(cx, cy, 200, T.CYAN, 0.34, 6)
    # rays
    for k in range(18):
        ang = math.radians(k * 20 + 7)
        r0 = 150
        r1 = 172 + (10 if k % 2 == 0 else 0)
        fb.line(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang), cx + r1 * math.cos(ang), cy + r1 * math.sin(ang),
                T.CYAN, 2, alpha=0.28, caps=False)
    # glowing hex core: stepped gradient
    steps = 9
    for i in range(steps):
        f = i / (steps - 1)
        r = 140 * (1.0 - 0.80 * f)
        col = lerp_color((18, 84, 124), (250, 255, 255), f ** 0.85)
        fb.polygon(_hex_pts(cx, cy, r), col)
    fb.polygon_outline(_hex_pts(cx, cy, 150, 8), T.CYAN_BRIGHT, 2, closed=True, caps=False)
    fb.polygon_outline(_hex_pts(cx, cy, 128, -10), T.CYAN, 2, closed=True, caps=False)
    fb.polygon_outline(_hex_pts(cx, cy, 152, 0), T.INK, 3, closed=True, caps=False)
    for rr, rot, col, lw in ((98, 20, T.WHITE, 2), (70, -30, T.CYAN_BRIGHT, 2)):
        pts = [(cx + rr * math.cos(math.radians(rot + 90 * k)), cy + rr * math.sin(math.radians(rot + 90 * k))) for k in range(4)]
        fb.polygon_outline(pts, col, lw, closed=True, caps=False)
    for k in range(26):
        f = rng.random()
        ang = rng.random() * 6.283
        rr = 24 + f * 112
        fb.fill_circle(cx + rr * math.cos(ang), cy + rr * math.sin(ang), 1 + int(2 * f), lerp_color(T.CYAN_BRIGHT, T.WHITE, f), 0.85)
    fb.glow(cx, cy, 44, T.WHITE, 0.6, 3)
    fb.fill_circle(cx, cy, 15, T.WHITE)
    # floor + reflection
    floor_y = y + h - 84
    _vgrad(fb, x, floor_y, w, y + h - floor_y, (14, 16, 40), (8, 8, 22))
    fb.line(x, floor_y, x + w, floor_y, (16, 30, 54), 2, caps=False)
    for rr, ry_, al in ((150, 22, 0.20), (96, 14, 0.24)):
        pts = [(cx + rr * math.cos(math.radians(a)), floor_y + 24 + ry_ * math.sin(math.radians(a))) for a in range(0, 360, 20)]
        fb.polygon(pts, (70, 206, 220), alpha=al)
    # figure walking into the light
    _figure(fb, cx - 16, floor_y + 16, 122, body=(18, 15, 38), rim=T.CYAN_BRIGHT, rim_side=1)


def _art_inscription(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    _vgrad(fb, x, y, w, h, (60, 42, 72), (26, 20, 44))
    # stone door frame: two posts, a lintel and a recessed panel
    for px0 in (x + 26, x + w - 66):
        fb.fill_rect(px0, y, 40, h, (46, 33, 64))
        fb.fill_rect(px0 + 4, y, 4, h, (84, 62, 96))
        fb.fill_rect(px0 + 36, y, 4, h, (26, 18, 42))
        for k in range(9):
            fb.line(px0, y + 30 + k * 52, px0 + 40, y + 30 + k * 52, (30, 22, 48), 1, alpha=0.5, caps=False)
    fb.fill_rect(x + 26, y + 22, w - 52, 42, (52, 38, 70))
    fb.line(x + 26, y + 64, x + w - 26, y + 64, (22, 15, 38), 3, caps=False)
    fb.line(x + 26, y + 22, x + w - 26, y + 22, (96, 72, 108), 2, caps=False)
    px0, px1 = x + 68, x + w - 68
    _vgrad(fb, px0, y + 66, px1 - px0, h - 156, (34, 27, 56), (20, 16, 38))
    # warm light grazing from the left
    fb.glow(x + 30, y + 90, 190, (255, 186, 110), 0.24, 5)
    # carved words: a dark cut + the lit face, like engraving
    cx = x + w * 0.5
    l1 = "“外公，我长大了也要当守灯人。”"
    l2 = "“不用当守灯人。只要记得，替我把灯留着。”"
    draw_text(fb, cx + 2, y + 158 + 2, l1, (12, 10, 26), scale=2, align="center", alpha=0.9)
    draw_text(fb, cx, y + 158, l1, (246, 228, 200), scale=2, align="center")
    draw_text(fb, cx + 2, y + 206 + 2, l2, (12, 10, 26), scale=2, align="center", alpha=0.9)
    draw_text(fb, cx, y + 206, l2, T.AMBER_BRIGHT, scale=2, align="center")
    # carved ornaments under the words
    for k in (-1, 0, 1):
        draw_diamond(fb, cx + k * 26, y + 268, 6 if k == 0 else 4, fill=T.AMBER if k == 0 else (150, 110, 92), border=T.INK, width=1)
    fb.line(cx - 96, y + 268, cx - 22, y + 268, (150, 110, 92), 1, alpha=0.6, caps=False)
    fb.line(cx + 22, y + 268, cx + 96, y + 268, (150, 110, 92), 1, alpha=0.6, caps=False)
    # ledge + a small brass lamp on it
    ly = y + h - 90
    _vgrad(fb, x, ly, w, y + h - ly, (58, 40, 64), (30, 22, 44))
    fb.line(x, ly, x + w, ly, (120, 84, 100), 2, caps=False)
    lx, lyc = x + w - 116, ly - 38
    fb.glow(lx, lyc, 78, (255, 184, 100), 0.40, 4)
    fb.polygon([(lx - 15, lyc + 10), (lx + 15, lyc + 10), (lx + 10, lyc - 16), (lx - 10, lyc - 16)], (255, 196, 110))
    fb.polygon([(lx - 9, lyc + 7), (lx + 9, lyc + 7), (lx + 6, lyc - 12), (lx - 6, lyc - 12)], (255, 240, 196))
    fb.polygon_outline([(lx - 15, lyc + 10), (lx + 15, lyc + 10), (lx + 10, lyc - 16), (lx - 10, lyc - 16)], T.INK, 2, closed=True, caps=False)
    fb.polygon([(lx - 18, lyc - 16), (lx + 18, lyc - 16), (lx, lyc - 30)], T.PLUM_DARK)
    fb.fill_rect(lx - 16, lyc + 10, 32, 8, T.PLUM_DARK)
    fb.fill_rect(lx - 16, lyc + 10, 32, 2, (120, 86, 128))
    rng = random.Random(505)
    for _ in range(14):
        mx = x + 80 + rng.random() * (w - 200)
        my = y + 90 + rng.random() * 230
        fb.fill_circle(mx, my, 1 if rng.random() < 0.7 else 2, (255, 230, 190), rng.uniform(0.2, 0.6))


def _art_dawn(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random(606)
    horizon = y + h * 0.58
    _vgrad(fb, x, y, w, (horizon - y) * 0.52, (40, 42, 98), (156, 100, 146))
    _vgrad(fb, x, y + (horizon - y) * 0.52, w, (horizon - y) * 0.48, (236, 150, 132), (255, 218, 156))
    _stars(fb, rng, x + 8, y + 6, w - 16, 70, 14, col=(255, 244, 224), rmax=1)
    sun_x = x + w * 0.40
    fb.glow(sun_x, horizon - 6, 130, (255, 214, 150), 0.55, 5)
    for k in range(12):
        ang = math.radians(180 + k * 15)
        r0, r1 = 44, 70 + (16 if k % 2 == 0 else 0)
        fb.line(sun_x + r0 * math.cos(ang), horizon - 8 + r0 * math.sin(ang),
                sun_x + r1 * math.cos(ang), horizon - 8 + r1 * math.sin(ang), (255, 234, 190), 2, alpha=0.22, caps=False)
    fb.fill_circle(sun_x, horizon - 12, 36, (255, 234, 184))
    fb.fill_circle(sun_x, horizon - 12, 27, (255, 250, 232))
    # sea
    _vgrad(fb, x, horizon, w, y + h - horizon, (246, 190, 150), (62, 54, 108))
    for k in range(9):
        gy = horizon + 8 + k * 17
        gw = 26 + k * 10
        fb.line(sun_x - gw, gy, sun_x + gw, gy, (255, 238, 200), 2, alpha=max(0.08, 0.55 - k * 0.055), caps=False)
    for k in range(8):
        wy = horizon + 20 + k * 22
        wx = x + 24 + ((k * 61) % 170)
        fb.line(wx, wy, wx + 40, wy, (255, 224, 196), 1, alpha=0.22, caps=False)
    # cliff + lighthouse on the right
    cliff = [(x + w * 0.58, horizon + 30), (x + w * 0.72, horizon - 6), (x + w, horizon - 34), (x + w, y + h), (x + w * 0.50, y + h)]
    fb.polygon(cliff, (30, 24, 54))
    fb.line(x + w * 0.58, horizon + 30, x + w, horizon - 34, (255, 196, 140), 2, alpha=0.55, caps=False)
    _lighthouse(fb, x + w * 0.84, horizon - 30, 150, lit=True, beam_left=True, beam_scale=1.5)
    # foreground hill with the traveller walking toward the sun
    hill = [(x, y + h - 34), (x + w * 0.30, y + h - 74), (x + w * 0.58, y + h - 36), (x + w * 0.64, y + h), (x, y + h)]
    fb.polygon(hill, (18, 15, 40))
    fb.line(x + 4, y + h - 34, x + w * 0.30, y + h - 74, (255, 190, 130), 2, alpha=0.5, caps=False)
    _figure(fb, x + w * 0.30, y + h - 70, 92, body=(22, 17, 42), rim=(255, 214, 160), rim_side=1)
    _birds(fb, x + w * 0.20, y + h * 0.24, 8, col=(52, 38, 74))
    _birds(fb, x + w * 0.27, y + h * 0.19, 6, col=(52, 38, 74))
    _birds(fb, x + w * 0.62, y + h * 0.30, 7, col=(52, 38, 74))


_ART = {
    "lighthouse": _art_lighthouse,
    "letter": _art_letter,
    "door": _art_door,
    "seals": _art_seals,
    "gate": _art_gate,
    "inscription": _art_inscription,
    "dawn": _art_dawn,
}


# ---------------------------------------------------------------------------
# Page rendering
# ---------------------------------------------------------------------------
def _accent(mode: str):
    return T.CYAN if mode == "intro" else T.AMBER


def _mode_title(mode: str) -> str:
    return "序章" if mode == "intro" else "尾声"


def build_story(fb: Framebuffer, page: StoryPage, index: int, total: int, mode: str) -> None:
    """Static layer: backdrop, illustration card, heading, page dots."""
    accent = _accent(mode)
    # backdrop: deep plum gradient with a soft glow behind the illustration
    _vgrad(fb, 0, 0, W, H, (16, 13, 36), (26, 19, 46))
    rng = random.Random(900 + index)
    for _ in range(46):
        fb.fill_circle(rng.random() * W, rng.random() * H * 0.9, 1 if rng.random() < 0.8 else 2, (200, 196, 232), rng.uniform(0.10, 0.40))
    fb.glow(ART_RECT[0] + ART_RECT[2] / 2, ART_RECT[1] + ART_RECT[3] / 2, 330, accent, 0.10, 5)
    fb.glow(TEXT_X + 240, 400, 300, (90, 70, 140), 0.10, 4)

    # illustration card
    ax, ay, aw, ah = ART_RECT
    draw_panel(fb, ax, ay, aw, ah, fill=(13, 15, 32), border=accent, cut=20, alpha=1.0, shadow=True, accent=True)
    ix, iy, iw, ih = ax + 8, ay + 8, aw - 16, ah - 16
    inner = Framebuffer(iw, ih, (12, 12, 28), scale=fb.scale)
    _ART[page.art](inner, 0, 0, iw, ih)
    py0, py1 = fb._c(iy), fb._c(iy + ih)
    px0, px1 = fb._c(ix), fb._c(ix + iw)
    hh = min(py1 - py0, inner.h)
    ww = min(px1 - px0, inner.w)
    fb.px[py0:py0 + hh, px0:px0 + ww] = inner.px[:hh, :ww]
    fb.polygon_outline(chamfer_pts(ax + 6, ay + 6, aw - 12, ah - 12, 15), accent, width=1, closed=True, alpha=0.35, caps=False)
    draw_text(fb, ax + aw // 2, ay + ah + 10, page.caption, DIMTXT, scale=2, align="center")

    # heading block
    draw_diamond(fb, TEXT_X + 5, KICKER_Y + 7, 5, fill=accent)
    draw_text(fb, TEXT_X + 20, KICKER_Y, page.kicker, accent, scale=2)
    draw_text(fb, TEXT_X + 20 + text_width(page.kicker, 2) + 18, KICKER_Y,
              f"共 {total} 页", DIMTXT, scale=2)
    draw_text(fb, TEXT_X, TITLE_Y, page.title, T.CREAM_LIGHT, scale=5,
              shadow=(12, 84, 108) if mode == "intro" else (96, 54, 20), shadow_off=(3, 3))
    fb.line(TEXT_X, DIVIDER_Y, 1180, DIVIDER_Y, accent, 1, alpha=0.55, caps=False)
    fb.line(TEXT_X, DIVIDER_Y, TEXT_X + 120, DIVIDER_Y, accent, 2, alpha=0.95, caps=False)
    draw_diamond(fb, 1180, DIVIDER_Y, 4, fill=accent)

    # page dots + key hint
    for i in range(total):
        dx = 100 + i * 26
        if i == index:
            fb.fill_circle(dx, 746, 6, accent)
            fb.circle(dx, 746, 6, T.INK, 2)
        else:
            fb.circle(dx, 746, 5, (92, 86, 132), 2)
    hint_x = 100 + total * 26 + 14
    draw_text(fb, hint_x, 739, "空格 / 点击 继续   ESC 跳过", DIMTXT, scale=2)


def draw_story_dynamic(fb: Framebuffer, game, page: StoryPage, index: int, total: int, mode: str) -> None:
    accent = _accent(mode)
    t = float(game.story_t)
    total_chars = page_chars(page)
    if game.story_reveal:
        revealed = total_chars
    else:
        revealed = int(t * CPS)
    complete = revealed >= total_chars
    fade = max(0.0, min(1.0, t / 0.45))

    # body text (typewriter)
    y = BODY_Y
    left = revealed
    caret = None
    for line in page.lines:
        if not line:
            y += BLANK_H
            continue
        if left <= 0:
            break
        quote = line.startswith("“")
        col = T.AMBER_BRIGHT if quote else BODY
        if left < len(line):
            part = line[:left]
            end_x = draw_text(fb, TEXT_X, y, part, col, scale=3)
            caret = (end_x + 4, y + 3)
            left = 0
            break
        draw_text(fb, TEXT_X, y, line, col, scale=3)
        left -= len(line)
        y += LINE_H
    if caret is not None and int(t * 3.0) % 2 == 0:
        fb.fill_rect(caret[0], caret[1], 3, 20, accent)
    if complete:
        # small breathing ornament at the end of the text block
        oy = y + 6
        pulse = 0.5 + 0.5 * math.sin(t * 3.0)
        draw_diamond(fb, TEXT_X + 10, oy + 6, 5 + pulse, fill=accent, border=T.INK, width=1)

    # fade-in from black on every page turn
    if fade < 1.0:
        fb.fill_rect(0, 0, W, H, (6, 5, 14), alpha=1.0 - fade)

    # navigation
    draw_button(fb, *STORY_SKIP, "跳过", hovered=(game.hover_button == "story_skip"), primary=False, scale=2)
    nx, ny, nw, nh = STORY_NEXT
    draw_button(fb, *STORY_NEXT, next_label(mode, index), hovered=(game.hover_button == "story_next"),
                primary=True, color=accent, scale=2)
    if complete:
        pulse = 0.5 + 0.5 * math.sin(t * 4.2)
        fb.chamfer_polygon(nx - 4, ny - 4, nw + 8, nh + 8, 11, fill=None, border=accent,
                           border_width=1, alpha=0.20 + 0.30 * pulse)
