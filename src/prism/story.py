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

import numpy as np

from . import theme as T
from .font import draw_text, text_width
from .meshes import draw_icosa
from .raster import Framebuffer, lerp_color
from .transform import IsoProjector, euler_core_matrix, rotate_point_2d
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
STORY_EXIT = (760, 722, 124, 46)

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
        "序章 · 一", "轨道尽头的车厢",
        (
            "很久以前，这节车厢停在荒凉的轨道尽头，",
            "锈得连车门都推不开。",
            "",
            "后来，有个红头发的女人提着工具箱找了过来。",
            "她花了好几年敲打、擦拭、校准，",
            "最后在窗前泡了杯苦得发涩的咖啡。",
            "",
            "“修好它有什么用？”曾经有人问她。",
            "她笑着晃了晃杯子：“当然是为了去看看，",
            "星图的空白处到底画着什么啊。”",
        ),
        "window", "观测车厢 · 星轨窗景与手冲咖啡",
    ),
    StoryPage(
        "序章 · 二", "领航员的笔记本",
        (
            "列车启程后，留下了很多走过的坐标，",
            "也留下了很多还没来得及去的名字。",
            "",
            "领航员的笔记本上没有什么宏大的誓言，",
            "只有一页页潦草的维修记录：",
            "",
            "“三号棱镜容易偏，跃迁前记得核对。”",
            "",
            "最后一页夹着一枚书签，背面写着：",
            "“下一站还没填名字，就留给下一个推门进来的人吧。”",
        ),
        "chart", "旧航图、维修记录与黄铜钥匙",
    ),
    StoryPage(
        "序章 · 三", "推开舱门",
        (
            "今天，我推开了这扇沉睡的舱门。",
            "",
            "窗外群星静静流淌，引擎核心还偏着角度，",
            "信标的光束漏在角落。",
            "操作台被擦得很亮，台角那只白瓷杯干干净净，",
            "杯底只留着一圈浅褐色的旧茶渍。",
            "这里一点也不显得冷清，",
            "反而像上一班领航员只是刚下站去透气。",
        ),
        "cabin", "星光洒落的静谧观测室",
    ),
    StoryPage(
        "序章 · 四", "最后三道校准",
        (
            "前面的门还锁着，只差最后三道启动校准。",
            "",
            "我卷起袖子，把手放上了微凉的控制台。",
            "",
            "既然前人已经把轨道铺到了这里——",
            "那么下一站，就由我来点火吧。",
        ),
        "seals", "三道启动校准，一把钥匙",
    ),
)

ENDING_PAGES: tuple[StoryPage, ...] = (
    StoryPage(
        "尾声 · 一", "鸣笛",
        (
            "最后一道色环扣响时，脚底传来一阵细微而熟悉的震动。",
            "",
            "六边形车门向两侧滑开，暖光顺着接缝漫出来，",
            "把冷青色的星尘染成了琥珀色。",
            "",
            "车厢外响起一声低沉的汽笛——",
            "沉寂了很久的轨道，重新接上了星海。",
        ),
        "gate", "暖光涌出的舱门与星轨",
    ),
    StoryPage(
        "尾声 · 二", "门框上的刻痕",
        (
            "我扶着门框踏出一步，",
            "指尖碰到了金属边缘的刻痕。",
            "",
            "上面是几道浅浅的刻痕，",
            "记着以前那些早已去往别处的旅人留下的记号。",
            "",
            "最底下，是一句被光磨得很柔和的话：",
            "",
            "“别怕走错路。只要还在向前，”",
            "“每一步都在画新的星图。”",
        ),
        "inscription", "刻在门框内侧的两行字",
    ),
    StoryPage(
        "尾声 · 三", "愿此行，终抵群星",
        (
            "我跨过门槛，眼前是铺满整片视野的银白色星海。",
            "",
            "身后的观测室没有熄灭，",
            "它只是安静地亮着灯，等待下一位好奇的乘客。",
            "",
            "我紧了紧背包，迎着光迈开步子——",
            "",
            "“愿此行，终抵群星。”",
        ),
        "starfield", "跃向群星的光门",
    ),
)

PAGES = {"intro": INTRO_PAGES, "ending": ENDING_PAGES}


def page_chars(page: StoryPage) -> int:
    return sum(len(line) for line in page.lines)


def next_label(mode: str, index: int) -> str:
    pages = PAGES[mode]
    if index < len(pages) - 1:
        return "继续"
    return "开始校准" if mode == "intro" else "驶向群星"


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


def _oval_pts(cx: float, cy: float, rx: float, ry: float, n: int = 28) -> list[tuple[float, float]]:
    return [(cx + rx * math.cos(2.0 * math.pi * k / n), cy + ry * math.sin(2.0 * math.pi * k / n)) for k in range(n)]


def _trail(fb: Framebuffer, x0: float, x1: float, y_fn, col, width: int = 2, alpha: float = 0.35,
           steps: int = 14) -> None:
    """A curved star trail drawn as a smooth polyline across the given x range."""
    pts = []
    for k in range(steps + 1):
        u = k / float(steps)
        pts.append((x0 + (x1 - x0) * u, y_fn(u)))
    fb.polyline(pts, col, width, alpha=alpha, caps=True)


# ---------------------------------------------------------------------------
# Illustrations (each draws inside (x, y, w, h))
# ---------------------------------------------------------------------------
def _art_window(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    """Prologue 1: brass-framed observation window full of star trails, with a
    white ceramic pour-over cup steaming on the sill."""
    rng = random.Random(101)
    _vgrad(fb, x, y, w, h, (16, 15, 44), (34, 26, 72))

    # --- brass-framed window ---
    fx, fy, fw, fh = x + 34, y + 26, w - 68, h * 0.60
    fb.fill_rect(fx - 10, fy - 10, fw + 20, fh + 20, (52, 34, 58))
    fb.fill_rect(fx - 10, fy - 10, fw + 20, 4, (214, 160, 112))
    fb.fill_rect(fx - 10, fy + fh + 6, fw + 20, 4, (40, 26, 48))
    fb.fill_rect(fx - 14, fy + fh + 10, fw + 28, 14, (78, 50, 62))
    fb.fill_rect(fx - 14, fy + fh + 10, fw + 28, 3, (226, 172, 122))

    gx0, gy0, gw, gh = fx, fy, fw, fh
    _vgrad(fb, gx0, gy0, gw, gh, (12, 13, 48), (64, 46, 118))
    for _ in range(46):
        sx = gx0 + 6 + rng.random() * (gw - 12)
        sy = gy0 + 6 + rng.random() * (gh - 12)
        fb.fill_circle(sx, sy, 1 if rng.random() < 0.8 else 2, (255, 244, 224), rng.uniform(0.35, 0.95))

    # curved star trails sweeping across the glass (cyan / cream / pale blue / amber)
    _trail(fb, gx0 + 10, gx0 + gw - 10, lambda u: gy0 + gh * (0.56 - 0.30 * u + 0.26 * u * u),
           (120, 232, 240), 2, 0.42)
    _trail(fb, gx0 + 10, gx0 + gw - 10, lambda u: gy0 + gh * (0.74 - 0.34 * u + 0.30 * u * u),
           (255, 236, 200), 2, 0.36)
    _trail(fb, gx0 + 10, gx0 + gw - 10, lambda u: gy0 + gh * (0.34 - 0.22 * u + 0.20 * u * u),
           (150, 200, 255), 2, 0.30)
    _trail(fb, gx0 + 10, gx0 + gw - 10, lambda u: gy0 + gh * (0.90 - 0.30 * u + 0.18 * u * u),
           (255, 206, 140), 2, 0.26)

    # ringed planet in the upper-left of the glass
    px_, py_ = gx0 + gw * 0.20, gy0 + gh * 0.28
    fb.glow(px_, py_, 30, (120, 170, 240), 0.26, 3)
    fb.fill_circle(px_, py_, 13, (86, 104, 190))
    fb.fill_circle(px_ - 4, py_ - 4, 7, (156, 182, 238), 0.9)
    fb.ellipse(px_, py_, 23, 7, (224, 220, 255), 2, alpha=0.55)

    # mullions
    mx = gx0 + gw * 0.5
    fb.fill_rect(mx - 3, gy0, 6, gh, (58, 38, 64))
    fb.fill_rect(mx - 3, gy0, 2, gh, (210, 158, 110), 0.7)
    my = gy0 + gh * 0.52
    fb.fill_rect(gx0, my - 3, gw, 6, (58, 38, 64))
    fb.fill_rect(gx0, my - 3, gw, 2, (210, 158, 110), 0.55)
    fb.polygon_outline([(gx0, gy0), (gx0 + gw, gy0), (gx0 + gw, gy0 + gh), (gx0, gy0 + gh)],
                       (24, 16, 40), 3, closed=True, caps=False)
    # faint diagonal reflection on the glass
    fb.polygon([(gx0 + 10, gy0 + 10), (gx0 + 56, gy0 + 10), (gx0 + 22, gy0 + gh - 10), (gx0 + 10, gy0 + gh - 10)],
               (220, 232, 255), alpha=0.045)

    # --- counter / sill ---
    desk_y = y + h * 0.70
    _vgrad(fb, x, desk_y, w, y + h - desk_y, (86, 54, 64), (40, 26, 46))
    fb.line(x, desk_y, x + w, desk_y, (236, 178, 124), 2, alpha=0.9, caps=False)
    for k in range(4):
        ly = desk_y + 30 + k * 36
        fb.line(x + 12, ly, x + w - 12, ly + 5, (34, 22, 42), 2, alpha=0.4, caps=False)

    # --- white ceramic cup: handle, saucer, body, coffee, steam ---
    cx, top_y = x + w * 0.58, desk_y - 44
    base_y = desk_y + 44
    # handle (drawn first so the cup body overlaps its left half)
    fb.circle(cx + 36, top_y + 40, 17, (242, 236, 228), 7)
    fb.circle(cx + 36, top_y + 40, 17, (198, 190, 188), 1, alpha=0.6)
    # saucer
    fb.polygon(_oval_pts(cx, base_y + 4, 80, 18), (24, 16, 40), alpha=0.5)
    fb.polygon(_oval_pts(cx, base_y, 80, 18), (250, 246, 238), color2=(206, 198, 196))
    fb.polygon_outline(_oval_pts(cx, base_y, 80, 18), (150, 140, 150), 2, closed=True, caps=False)
    fb.polygon(_oval_pts(cx, base_y - 1, 56, 11), (226, 220, 212))
    # cup body (slightly tapered with a rounded foot)
    body = [(cx - 34, top_y), (cx + 34, top_y), (cx + 28, base_y - 14), (cx + 18, base_y - 2),
            (cx - 18, base_y - 2), (cx - 28, base_y - 14)]
    fb.polygon(body, (255, 251, 244), color2=(208, 198, 194))
    fb.polygon([(cx - 34, top_y), (cx - 22, top_y), (cx - 16, base_y - 4), (cx - 28, base_y - 14)],
               (232, 226, 220), alpha=0.8)
    fb.polygon([(cx + 18, top_y), (cx + 34, top_y), (cx + 28, base_y - 14), (cx + 20, base_y - 6)],
               (196, 186, 184), alpha=0.7)
    fb.polygon_outline(body, (58, 42, 56), 2, closed=True, caps=False)
    # rim + coffee surface
    fb.polygon(_oval_pts(cx, top_y, 34, 10), (255, 252, 246))
    fb.polygon_outline(_oval_pts(cx, top_y, 34, 10), (58, 42, 56), 2, closed=True, caps=False)
    fb.polygon(_oval_pts(cx, top_y + 1, 27, 7), (74, 42, 28))
    fb.ellipse(cx - 4, top_y, 17, 4, (156, 100, 64), 2, alpha=0.75)
    # two curling ribbons of steam
    for k, (dx, amp, ph, rise) in enumerate(((-10, 10, 0.0, 108), (10, 12, 1.9, 124))):
        pts = []
        for i in range(13):
            u = i / 12.0
            sy = top_y - 10 - u * rise
            sx = cx + dx + amp * math.sin(u * 5.4 + ph) * (0.35 + 0.65 * u)
            pts.append((sx, sy))
        fb.polyline(pts, (255, 236, 208), 3, alpha=0.62 - 0.20 * k, caps=True)

    # stardust drifting in the foreground
    for _ in range(18):
        mx_ = x + 20 + rng.random() * (w - 40)
        my_ = y + 20 + rng.random() * (h - 40)
        fb.fill_circle(mx_, my_, 1 if rng.random() < 0.75 else 2, (255, 236, 208), rng.uniform(0.15, 0.45))


def _art_chart(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    """Prologue 2: an old star chart with a scribbled notebook note, a red
    bookmark ribbon and a brass key resting under a warm desk lamp."""
    rng = random.Random(202)
    _vgrad(fb, x, y, w, h, (42, 34, 82), (20, 16, 44))
    desk_y = y + h * 0.40
    _vgrad(fb, x, desk_y, w, y + h - desk_y, (84, 54, 64), (42, 27, 46))
    for k in range(8):
        ly = desk_y + 16 + k * 30
        fb.line(x + 10, ly, x + w - 10, ly + 5, (38, 24, 44), 2, alpha=0.35, caps=False)
    fb.line(x, desk_y, x + w, desk_y, (120, 78, 92), 2, alpha=0.85, caps=False)

    # lamp top-right
    lx, ly = x + w - 78, y + 62
    fb.glow(lx, ly + 10, 140, (255, 186, 104), 0.40, 5)
    shade = [(lx - 40, ly + 20), (lx + 40, ly + 20), (lx + 22, ly - 24), (lx - 22, ly - 24)]
    fb.polygon(shade, (255, 196, 116), color2=(226, 132, 88))
    fb.polygon([(lx - 27, ly + 12), (lx + 27, ly + 12), (lx + 15, ly - 16), (lx - 15, ly - 16)], (255, 236, 186))
    fb.polygon_outline(shade, T.INK, 2, closed=True, caps=False)
    fb.line(lx, ly + 20, lx, ly + 74, T.INK, 4, caps=False)
    fb.ellipse(lx, ly + 76, 24, 8, T.INK, 4)
    # warm pool on the desk
    fb.polygon(_oval_pts(lx - 70, desk_y + 66, 150, 30), (255, 206, 140), alpha=0.10)

    # --- star chart sheet (slightly tilted) ---
    p0, p1, p2, p3 = (x + 42, y + 178), (x + 300, y + 158), (x + 330, y + 392), (x + 72, y + 418)
    fb.polygon([(p0[0] + 8, p0[1] + 9), (p1[0] + 8, p1[1] + 9), (p2[0] + 8, p2[1] + 9), (p3[0] + 8, p3[1] + 9)],
               (10, 8, 22), alpha=0.45)
    fb.polygon([p0, p1, p2, p3], (244, 234, 212), color2=(212, 192, 170))
    fb.polygon_outline([p0, p1, p2, p3], (150, 110, 100), 2, closed=True, caps=False)

    def paper_pt(u: float, v: float) -> tuple[float, float]:
        top_x, top_y = p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u
        bot_x, bot_y = p3[0] + (p2[0] - p3[0]) * u, p3[1] + (p2[1] - p3[1]) * u
        return (top_x + (bot_x - top_x) * v, top_y + (bot_y - top_y) * v)

    # faint coordinate grid
    for i in range(1, 7):
        u = i / 7.0
        fb.line(*paper_pt(u, 0.08), *paper_pt(u, 0.92), (148, 132, 148), 1, alpha=0.30, caps=False)
    for i in range(1, 6):
        v = 0.10 + i * 0.13
        fb.line(*paper_pt(0.06, v), *paper_pt(0.94, v), (148, 132, 148), 1, alpha=0.30, caps=False)

    # constellation: linked stars across the sheet
    nodes = ((0.16, 0.74), (0.30, 0.56), (0.45, 0.63), (0.58, 0.42), (0.72, 0.34), (0.84, 0.20))
    pts = [paper_pt(u, v) for u, v in nodes]
    fb.polyline(pts, (104, 74, 112), 2, alpha=0.8, caps=True)
    for i, (sx_, sy_) in enumerate(pts):
        r = 4 if i in (1, 3) else 3
        fb.fill_circle(sx_, sy_, r, (186, 126, 84))
        fb.circle(sx_, sy_, r + 2, (104, 74, 112), 1, alpha=0.7)
    # small orbit sketch
    ox, oy = paper_pt(0.70, 0.72)
    fb.ellipse(ox, oy, 24, 12, (104, 74, 112), 2, alpha=0.65)
    fb.fill_circle(ox, oy, 4, (186, 126, 84))
    # compass rose bottom-left of the sheet
    rx_, ry_ = paper_pt(0.20, 0.26)
    fb.line(rx_ - 18, ry_, rx_ + 18, ry_, (104, 74, 112), 2, alpha=0.7, caps=False)
    fb.line(rx_, ry_ - 18, rx_, ry_ + 18, (104, 74, 112), 2, alpha=0.7, caps=False)
    fb.polygon(_hex_pts(rx_, ry_, 8, 0), (186, 126, 84), alpha=0.85)
    # repair-log scribbles along the lower edge
    for ri, (v, u_end) in enumerate(((0.84, 0.80), (0.90, 0.56))):
        spts = []
        for k in range(11):
            u = 0.12 + (u_end - 0.12) * k / 10.0
            spts.append(paper_pt(u, v + 0.010 * math.sin(k * 2.1 + ri * 1.4)))
        fb.polyline(spts, (92, 58, 88), 2, alpha=0.72, caps=True)

    # --- small note card with a red bookmark ribbon ---
    n0, n1, n2, n3 = (x + 252, y + 322), (x + 368, y + 308), (x + 380, y + 404), (x + 264, y + 418)
    fb.polygon([(n0[0] + 5, n0[1] + 6), (n1[0] + 5, n1[1] + 6), (n2[0] + 5, n2[1] + 6), (n3[0] + 5, n3[1] + 6)],
               (10, 8, 22), alpha=0.4)
    fb.polygon([n0, n1, n2, n3], (252, 240, 212), color2=(228, 204, 170))
    fb.polygon_outline([n0, n1, n2, n3], (150, 110, 100), 2, closed=True, caps=False)

    def note_pt(u: float, v: float) -> tuple[float, float]:
        top_x, top_y = n0[0] + (n1[0] - n0[0]) * u, n0[1] + (n1[1] - n0[1]) * u
        bot_x, bot_y = n3[0] + (n2[0] - n3[0]) * u, n3[1] + (n2[1] - n3[1]) * u
        return (top_x + (bot_x - top_x) * v, top_y + (bot_y - top_y) * v)

    for ri, (v, u_end) in enumerate(((0.26, 0.80), (0.44, 0.66), (0.62, 0.74))):
        spts = []
        for k in range(9):
            u = 0.14 + (u_end - 0.14) * k / 8.0
            spts.append(note_pt(u, v + 0.02 * math.sin(k * 2.0 + ri)))
        fb.polyline(spts, (104, 66, 90), 2, alpha=0.75, caps=True)
    # ribbon hanging off the note's top edge
    ribbon = [note_pt(0.56, 0.0), note_pt(0.70, 0.0), note_pt(0.72, -0.26), note_pt(0.65, -0.17), note_pt(0.58, -0.27)]
    fb.polygon(ribbon, (196, 74, 88))
    fb.polygon_outline(ribbon, (120, 44, 62), 1, closed=True, caps=False)
    fb.polygon(_hex_pts(note_pt(0.63, 0.72)[0], note_pt(0.63, 0.72)[1], 8, 0), (196, 74, 88), alpha=0.9)

    # --- brass key on the desk (bottom-left) ---
    kx, ky = x + 102, y + 434
    tx, ty = x + 216, y + 388
    fb.line(kx, ky, tx, ty, T.INK, 13, caps=True)
    fb.line(kx, ky, tx, ty, (198, 150, 88), 7, caps=True)
    fb.line(kx, ky - 2, tx, ty - 2, (248, 212, 146), 2, alpha=0.8, caps=True)
    fb.circle(kx - 8, ky + 3, 15, T.INK, 12)
    fb.circle(kx - 8, ky + 3, 15, (198, 150, 88), 7)
    fb.circle(kx - 8, ky + 3, 15, (248, 212, 146), 2, alpha=0.7)
    fb.fill_circle(kx - 8, ky + 3, 6, (48, 30, 46))
    for dx in (0, 15):
        px, py = tx - 16 - dx, ty + 8 + dx * 0.45
        fb.line(px, py, px - 8, py + 15, T.INK, 9, caps=False)
        fb.line(px, py, px - 8, py + 15, (198, 150, 88), 4, caps=False)

    # --- golden star-rail ticket (notched edges, perforation, star emblem) ---
    aw, ah = w, h
    tw_, th_ = aw * 0.25, aw * 0.125
    tcx, tcy = x + aw * 0.27, y + ah * 0.165
    tilt = -9.0

    def tp(lx: float, ly: float) -> tuple[float, float]:
        dx, dy = rotate_point_2d(lx, ly, tilt)
        return (tcx + dx, tcy + dy)

    notch = max(2.0, aw * 0.02)
    hw, hh = tw_ / 2.0, th_ / 2.0
    tpts: list[tuple[float, float]] = [tp(-hw, -hh), tp(-notch, -hh)]
    for k in range(1, 8):                       # top notch, cut inward with midpoint-circle arc
        a_ = math.radians(180 - 180 * k / 8.0)
        tpts.append(tp(notch * math.cos(a_), -hh + notch * math.sin(a_)))
    tpts.append(tp(notch, -hh))
    tpts.append(tp(hw, -hh))
    tpts.append(tp(hw, hh))
    tpts.append(tp(notch, hh))
    for k in range(1, 8):                       # bottom notch
        a_ = math.radians(180 * k / 8.0)
        tpts.append(tp(notch * math.cos(a_), hh - notch * math.sin(a_)))
    tpts.append(tp(-notch, hh))
    tpts.append(tp(-hw, hh))
    fb.polygon([(px + 5, py + 6) for px, py in tpts], (10, 8, 22), alpha=0.42)
    fb.polygon(tpts, (255, 216, 142), color2=(234, 174, 96))
    fb.polygon_outline(tpts, (122, 82, 42), 2, closed=True, caps=False)
    # perforation between main coupon and stub
    sep_x = hw - tw_ * 0.32
    vv = -hh + 6.0
    while vv < hh - 6.0:
        a_, b_ = tp(sep_x, vv), tp(sep_x, min(hh - 6.0, vv + 4.5))
        fb.line(a_[0], a_[1], b_[0], b_[1], (140, 98, 50), 2, alpha=0.9, caps=False)
        vv += 8.0
    # main coupon: four-point star emblem + two short text bars
    sx0, sy0 = tp(-hw * 0.44, -2.0)
    star_pts = []
    for k in range(8):
        rad = 9.0 if k % 2 == 0 else 3.4
        dx, dy = rotate_point_2d(rad, 0, tilt + k * 45.0)
        star_pts.append((sx0 + dx, sy0 + dy))
    fb.polygon(star_pts, (124, 84, 44), alpha=0.92)
    for k in range(2):
        a_, b_ = tp(-hw * 0.18, -5.0 + k * 9.0), tp(-hw * 0.18 + tw_ * (0.22 if k == 0 else 0.15), -5.0 + k * 9.0)
        fb.line(a_[0], a_[1], b_[0], b_[1], (140, 98, 50), 2, alpha=0.82, caps=False)
    # stub: three thin barcode bars
    for k in range(3):
        yy = -hh * 0.42 + k * 8.0
        a_, b_ = tp(hw - tw_ * 0.25, yy), tp(hw - tw_ * 0.09, yy)
        fb.line(a_[0], a_[1], b_[0], b_[1], (122, 84, 42), 2, alpha=0.88, caps=False)

    # dust motes in the lamplight
    for _ in range(16):
        mx = lx - 150 + rng.random() * 190
        my = ly - 40 + rng.random() * 150
        fb.fill_circle(mx, my, 1 if rng.random() < 0.7 else 2, (255, 232, 190), rng.uniform(0.3, 0.75))


def _art_cabin(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    """Prologue 3: the quiet observation cabin — star-sea window on the left, a
    wiped-clean console with a steaming cup, and the dormant hex door ahead."""
    rng = random.Random(303)
    _vgrad(fb, x, y, w, h, (40, 32, 80), (20, 18, 48))
    # panelled wall seams
    for k in range(9):
        by = y + 24 + k * 46
        fb.line(x + 4, by, x + w - 4, by, (26, 22, 58), 1, alpha=0.30, caps=False)
    for j in range(6):
        bx = x + 20 + j * 82
        fb.line(bx, y + 10, bx, y + h - 96, (26, 22, 58), 1, alpha=0.20, caps=False)
    floor_y = y + h - 86
    _vgrad(fb, x, floor_y, w, y + h - floor_y, (48, 34, 66), (22, 18, 42))
    fb.line(x, floor_y, x + w, floor_y, (18, 14, 38), 3, caps=False)

    # --- star-sea window (left) ---
    wx, wy, ww, wh = x + 18, y + 34, w * 0.38, h * 0.50
    fb.fill_rect(wx - 6, wy - 6, ww + 12, wh + 12, (58, 38, 62))
    fb.fill_rect(wx - 6, wy - 6, ww + 12, 3, (214, 160, 112))
    fb.fill_rect(wx - 8, wy + wh + 6, ww + 16, 10, (80, 52, 64))
    _vgrad(fb, wx, wy, ww, wh, (12, 13, 48), (58, 42, 112))
    for _ in range(30):
        sx = wx + 4 + rng.random() * (ww - 8)
        sy = wy + 4 + rng.random() * (wh - 8)
        fb.fill_circle(sx, sy, 1 if rng.random() < 0.8 else 2, (255, 244, 224), rng.uniform(0.4, 0.95))
    _trail(fb, wx + 6, wx + ww - 6, lambda u: wy + wh * (0.62 - 0.32 * u + 0.24 * u * u), (120, 232, 240), 2, 0.42)
    _trail(fb, wx + 6, wx + ww - 6, lambda u: wy + wh * (0.80 - 0.30 * u + 0.22 * u * u), (255, 236, 200), 2, 0.34)
    _trail(fb, wx + 6, wx + ww - 6, lambda u: wy + wh * (0.40 - 0.20 * u + 0.18 * u * u), (150, 200, 255), 2, 0.28)
    px_, py_ = wx + ww * 0.72, wy + wh * 0.26
    fb.fill_circle(px_, py_, 9, (86, 104, 190))
    fb.ellipse(px_, py_, 16, 5, (224, 220, 255), 2, alpha=0.55)
    mx_ = wx + ww * 0.5
    fb.fill_rect(mx_ - 2, wy, 4, wh, (58, 38, 64))
    fb.fill_rect(wx, wy + wh * 0.52 - 2, ww, 4, (58, 38, 64))
    fb.polygon_outline([(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh)], (24, 16, 40), 2, closed=True, caps=False)

    # cool starlight shaft spilling from the window onto the floor
    fb.polygon([(wx + ww * 0.18, wy + wh), (wx + ww * 0.86, wy + wh), (x + w * 0.56, floor_y + 20), (x + w * 0.28, floor_y + 20)],
               (176, 214, 255), alpha=0.065)
    fb.polygon([(wx + ww * 0.30, wy + wh), (wx + ww * 0.62, wy + wh), (x + w * 0.44, floor_y + 20), (x + w * 0.34, floor_y + 20)],
               (214, 232, 255), alpha=0.05)

    # --- console desk with a steaming cup (bottom-left) ---
    dx0, dy0, dw, dh = x + 20, floor_y - 62, 150, 62
    fb.fill_rect(dx0, dy0, dw, dh, (58, 38, 62))
    fb.fill_rect(dx0, dy0, dw, 5, (214, 160, 112))
    fb.fill_rect(dx0, dy0 + 5, dw, 2, (36, 24, 46))
    for k, col in enumerate((T.CYAN, T.AMBER, T.GREEN, T.CYAN_BRIGHT)):
        fb.glow(dx0 + 18 + k * 16, dy0 + 24, 8, col, 0.5, 2)
        fb.fill_circle(dx0 + 18 + k * 16, dy0 + 24, 3, col)
    # tiny cup on the console
    ccx, ccy = dx0 + 104, dy0 - 2
    fb.polygon([(ccx - 11, ccy - 18), (ccx + 11, ccy - 18), (ccx + 8, ccy), (ccx - 8, ccy)], (252, 248, 240))
    fb.polygon_outline([(ccx - 11, ccy - 18), (ccx + 11, ccy - 18), (ccx + 8, ccy), (ccx - 8, ccy)], (58, 42, 56), 1, closed=True, caps=False)
    fb.circle(ccx + 12, ccy - 9, 5, (244, 240, 232), 2)
    for k, ph in enumerate((0.0, 1.8)):
        pts = []
        for i in range(7):
            u = i / 6.0
            pts.append((ccx - 3 + k * 6 + 4 * math.sin(u * 4.6 + ph) * (0.3 + 0.7 * u), ccy - 20 - u * 26))
        fb.polyline(pts, (255, 236, 208), 2, alpha=0.55, caps=True)

    # --- dormant hex door (center-right) ---
    cx, cy = x + w * 0.72, y + 206
    fb.glow(cx, cy, 130, (30, 96, 120), 0.22, 4)
    for r, fill, outline, ow in ((126, (42, 30, 66), T.INK, 4), (110, (26, 44, 72), T.INK, 3), (92, (16, 36, 58), T.INK, 2)):
        fb.polygon(_hex_pts(cx, cy, r), fill)
        fb.polygon_outline(_hex_pts(cx, cy, r), outline, ow, closed=True, caps=False)
    for r, col, lw in ((76, (34, 108, 132), 2), (58, (30, 94, 118), 2), (40, (44, 132, 152), 2)):
        fb.polygon_outline(_hex_pts(cx, cy, r), col, lw, closed=True, caps=False)
    for k in range(6):
        ang = math.radians(-90 + 60 * k)
        bx, by = cx + 118 * math.cos(ang), cy + 118 * math.sin(ang)
        fb.fill_circle(bx, by, 5, (230, 196, 160))
        fb.circle(bx, by, 5, T.INK, 2)
    fb.glow(cx, cy, 28, (40, 130, 150), 0.35, 3)
    fb.fill_circle(cx, cy, 5, (64, 160, 180))
    fb.fill_circle(cx, cy, 2, (210, 250, 250))
    # faint reflection on the floor
    refl = [(cx + 100 * math.cos(math.radians(a)), floor_y + 26 + 14 * math.sin(math.radians(a))) for a in range(0, 360, 20)]
    fb.polygon(refl, (54, 150, 170), alpha=0.12)

    # the visitor standing before the door
    fx, fy = x + w * 0.42, floor_y + 34
    _figure(fb, fx, fy, 140, body=(20, 15, 36), rim=(255, 204, 144), rim_side=1)
    # drifting stardust
    for _ in range(18):
        mx = x + 24 + rng.random() * w * 0.44
        my = y + 60 + rng.random() * (h - 190)
        fb.fill_circle(mx, my, 1 if rng.random() < 0.75 else 2, (226, 236, 255), rng.uniform(0.25, 0.65))


def _art_seals(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    _vgrad(fb, x, y, w, h, (22, 24, 52), (13, 13, 32))
    for gx in range(int(x) + 10, int(x + w), 28):
        fb.line(gx, y, gx, y + h, (28, 44, 82), 1, alpha=0.55, caps=False)
    for gy in range(int(y) + 10, int(y + h), 28):
        fb.line(x, gy, x + w, gy, (28, 44, 82), 1, alpha=0.55, caps=False)
    # ---- left: engine core ----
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
    draw_text(fb, c1x, y + 340, "校准引擎", T.CREAM, scale=2, align="center")
    fb.fill_circle(c1x - 62, y + 350, 3, T.AMBER)
    fb.fill_circle(c1x + 62, y + 350, 3, T.AMBER)
    # ---- divider ----
    fb.line(x + w * 0.5, y + 34, x + w * 0.5, y + h - 118, (54, 76, 120), 1, alpha=0.8, caps=False)
    draw_diamond(fb, x + w * 0.5, y + 28, 5, fill=T.AMBER)
    # ---- right: star-trail beacon ----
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
    draw_text(fb, c2x, y + 340, "铺设信标", T.CREAM, scale=2, align="center")
    fb.fill_circle(c2x - 62, y + 350, 3, T.CYAN)
    fb.fill_circle(c2x + 62, y + 350, 3, T.CYAN)
    # ---- bottom: prism filter pillar ----
    pcx, pcy = x + w * 0.5, y + 394
    fb.fill_rect(pcx - 34, pcy - 12, 68, 7, (96, 58, 98))
    fb.fill_rect(pcx - 22, pcy - 5, 44, 34, (226, 134, 112))
    fb.fill_rect(pcx - 22, pcy - 5, 14, 34, (244, 168, 138))
    for k, col in enumerate((T.CYAN, T.AMBER, T.CREAM_LIGHT)):
        ry_ = pcy + 2 + k * 9
        fb.line(pcx - 22, ry_, pcx + 22, ry_, col, 4, caps=False)
    fb.fill_rect(pcx - 30, pcy + 29, 60, 8, (96, 58, 98))
    fb.polygon_outline([(pcx - 22, pcy - 5), (pcx + 22, pcy - 5), (pcx + 22, pcy + 29), (pcx - 22, pcy + 29)],
                       T.INK, 2, closed=True, caps=False)
    draw_text(fb, pcx, y + 448, "调准滤镜", T.CREAM, scale=2, align="center")
    fb.fill_circle(pcx - 62, y + 458, 3, T.CREAM_LIGHT)
    fb.fill_circle(pcx + 62, y + 458, 3, T.CREAM_LIGHT)
    # corner ornaments
    for ox, oy in ((x + 22, y + 22), (x + w - 22, y + 22), (x + 22, y + h - 22), (x + w - 22, y + h - 22)):
        draw_diamond(fb, ox, oy, 4, fill=(72, 94, 138))


def _art_gate(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    """Ending 1: the gate wakes — warm light spills out of the hex door while
    star trails sweep past behind it."""
    rng = random.Random(404)
    _vgrad(fb, x, y, w, h, (10, 10, 36), (22, 28, 68))
    _stars(fb, rng, x + 8, y + 8, w - 16, h * 0.72, 44, col=(255, 244, 224), rmax=2)
    for col, base, amp, alpha in (((120, 232, 240), 0.30, 0.16, 0.30), ((255, 226, 170), 0.44, 0.14, 0.28),
                                  ((170, 200, 255), 0.18, 0.12, 0.22)):
        _trail(fb, x - 8, x + w + 8, lambda u, b=base, a=amp: y + h * (b - 0.20 * u + a * u * u + 0.05 * math.sin(u * 5.2)),
               col, 2, alpha)

    cx, cy = x + w * 0.52, y + 214
    fb.glow(cx, cy, 210, T.CYAN, 0.32, 6)
    fb.glow(cx, cy, 168, (255, 196, 120), 0.22, 5)
    # rays
    for k in range(18):
        ang = math.radians(k * 20 + 7)
        r0 = 150
        r1 = 172 + (10 if k % 2 == 0 else 0)
        ray_col = (255, 220, 160) if k % 2 == 0 else T.CYAN
        fb.line(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang), cx + r1 * math.cos(ang), cy + r1 * math.sin(ang),
                ray_col, 2, alpha=0.30, caps=False)
    # glowing hex core: stepped gradient, cool rim to warm white heart
    steps = 9
    for i in range(steps):
        f = i / (steps - 1)
        r = 140 * (1.0 - 0.80 * f)
        col = lerp_color((18, 84, 124), (255, 246, 224), f ** 0.85)
        fb.polygon(_hex_pts(cx, cy, r), col)
    fb.polygon_outline(_hex_pts(cx, cy, 150, 8), T.CYAN_BRIGHT, 2, closed=True, caps=False)
    fb.polygon_outline(_hex_pts(cx, cy, 128, -10), T.CYAN, 2, closed=True, caps=False)
    fb.polygon_outline(_hex_pts(cx, cy, 152, 0), T.INK, 3, closed=True, caps=False)
    for rr, rot, col, lw in ((98, 20, T.WHITE, 2), (70, -30, T.AMBER_BRIGHT, 2)):
        pts = [(cx + rr * math.cos(math.radians(rot + 90 * k)), cy + rr * math.sin(math.radians(rot + 90 * k))) for k in range(4)]
        fb.polygon_outline(pts, col, lw, closed=True, caps=False)
    for k in range(26):
        f = rng.random()
        ang = rng.random() * 6.283
        rr = 24 + f * 112
        fb.fill_circle(cx + rr * math.cos(ang), cy + rr * math.sin(ang), 1 + int(2 * f),
                       lerp_color(T.CYAN_BRIGHT, T.AMBER_BRIGHT, f), 0.85)
    fb.glow(cx, cy, 44, T.WHITE, 0.6, 3)
    fb.fill_circle(cx, cy, 15, T.WHITE)
    # floor + warm reflection
    floor_y = y + h - 84
    _vgrad(fb, x, floor_y, w, y + h - floor_y, (14, 16, 40), (8, 8, 22))
    fb.line(x, floor_y, x + w, floor_y, (16, 30, 54), 2, caps=False)
    for rr, ry_, al, col in ((150, 22, 0.20, (255, 214, 150)), (96, 14, 0.24, (70, 206, 220))):
        pts = [(cx + rr * math.cos(math.radians(a)), floor_y + 24 + ry_ * math.sin(math.radians(a))) for a in range(0, 360, 20)]
        fb.polygon(pts, col, alpha=al)
    # figure walking into the light
    _figure(fb, cx - 16, floor_y + 16, 122, body=(18, 15, 38), rim=T.AMBER_BRIGHT, rim_side=1)


def _art_inscription(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    _vgrad(fb, x, y, w, h, (48, 38, 78), (22, 18, 46))
    # metal door frame: two posts, a lintel and a recessed panel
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
    _vgrad(fb, px0, y + 66, px1 - px0, h - 156, (30, 26, 60), (18, 15, 40))
    # warm light grazing from the left
    fb.glow(x + 30, y + 90, 190, (255, 186, 110), 0.24, 5)
    # marks left by nameless travellers: two faint rows of scratched initials /
    # voyage number flanked by four-point star marks (no modern names, pure ASCII)
    cx = x + w * 0.5

    def _spark(sx_: float, sy_: float, r_: float) -> None:
        pts = []
        for k in range(8):
            rad = r_ if k % 2 == 0 else r_ * 0.34
            ang = math.radians(k * 45.0)
            pts.append((sx_ + rad * math.cos(ang), sy_ + rad * math.sin(ang)))
        fb.polygon(pts, (176, 150, 160), alpha=0.86)

    for k, txt in enumerate(("TO THE STARS", "A.V.   M.R.   EXP-04")):
        ty_ = y + 108 + k * 24
        draw_text(fb, cx + 1, ty_ + 1, txt, (12, 10, 26), scale=2, align="center", alpha=0.8)
        draw_text(fb, cx, ty_, txt, (176, 150, 160), scale=2, align="center", alpha=0.92)
    for sx_ in (cx - 92, cx + 92):
        _spark(sx_, y + 115, 8.5)
    # carved words: a dark cut + the lit face, like engraving
    l1 = "“别怕走错路。只要还在向前，"
    l2 = "每一步都在画新的星图。”"
    draw_text(fb, cx + 2, y + 172 + 2, l1, (12, 10, 26), scale=2, align="center", alpha=0.9)
    draw_text(fb, cx, y + 172, l1, (246, 228, 200), scale=2, align="center")
    draw_text(fb, cx + 2, y + 216 + 2, l2, (12, 10, 26), scale=2, align="center", alpha=0.9)
    draw_text(fb, cx, y + 216, l2, T.AMBER_BRIGHT, scale=2, align="center")
    # carved ornaments under the words
    for k in (-1, 0, 1):
        draw_diamond(fb, cx + k * 26, y + 274, 6 if k == 0 else 4, fill=T.AMBER if k == 0 else (150, 110, 92), border=T.INK, width=1)
    fb.line(cx - 96, y + 274, cx - 22, y + 274, (150, 110, 92), 1, alpha=0.6, caps=False)
    fb.line(cx + 22, y + 274, cx + 96, y + 274, (150, 110, 92), 1, alpha=0.6, caps=False)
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


def _art_starfield(fb: Framebuffer, x: float, y: float, w: float, h: float) -> None:
    """Ending 3: stepping across the threshold into a silver star sea, the
    traveller (with backpack) walking toward a glowing hex gate."""
    rng = random.Random(606)
    _vgrad(fb, x, y, w, h, (8, 10, 34), (28, 34, 86))
    _stars(fb, rng, x + 6, y + 6, w - 12, h * 0.78, 72, col=(255, 248, 232), rmax=2)
    _stars(fb, rng, x + 6, y + 6, w - 12, h * 0.78, 26, col=(150, 224, 245), rmax=2)
    for col, base, rise, alpha in (((120, 232, 240), 0.30, 0.24, 0.34), ((255, 236, 200), 0.44, 0.22, 0.28),
                                   ((170, 200, 255), 0.18, 0.16, 0.22), ((255, 200, 140), 0.56, 0.18, 0.20)):
        _trail(fb, x - 10, x + w + 10, lambda u, b=base, r=rise: y + h * (b - r * u + 0.16 * u * u), col, 2, alpha)

    # distant mini train gliding along a star trail (wedge nose + 3 cars, warm windows)
    aw = w
    car_w, car_h = aw * 0.035, aw * 0.018
    gap = max(1.0, aw * 0.004)
    win_sz = max(1.0, aw * 0.004)
    tx0, ty0 = x + aw * 0.15, y + h * 0.175
    heading = -10.0

    def tpt(lx: float, ly: float) -> tuple[float, float]:
        dx, dy = rotate_point_2d(lx, ly, heading)
        return (tx0 + dx, ty0 + dy)

    # fading arc of starlight dragged behind the last car
    for k in range(6):
        f0, f1 = k / 6.0, (k + 1) / 6.0
        p0_ = tpt(-aw * 0.11 * f0, aw * 0.012 * f0 * f0)
        p1_ = tpt(-aw * 0.11 * f1, aw * 0.012 * f1 * f1)
        fb.line(p0_[0], p0_[1], p1_[0], p1_[1], lerp_color((120, 210, 230), (56, 48, 104), f1), 2,
                alpha=0.42 * (1.0 - f1), caps=True)
    x_cur = 0.0
    for _k in range(3):
        x0c, x1c = x_cur, x_cur + car_w
        car = [tpt(x0c, -car_h / 2), tpt(x1c, -car_h / 2), tpt(x1c, car_h / 2), tpt(x0c, car_h / 2)]
        fb.polygon(car, (30, 34, 68), alpha=0.88)
        fb.polygon_outline(car, (112, 190, 206), 1, closed=True, caps=False, alpha=0.78)
        wcx = (x0c + x1c) / 2.0
        for ddy in (-car_h * 0.17, car_h * 0.17):
            wx_, wy_ = tpt(wcx, ddy)
            fb.fill_rect(wx_ - win_sz / 2.0, wy_ - win_sz / 2.0, win_sz, win_sz, T.CREAM_LIGHT, alpha=0.95)
        x_cur = x1c + gap
    nose = [tpt(x_cur, -car_h * 0.62), tpt(x_cur + car_w * 1.25, 0.0), tpt(x_cur, car_h * 0.62)]
    fb.polygon(nose, (42, 46, 84), alpha=0.92)
    fb.polygon_outline(nose, (255, 206, 130), 1, closed=True, caps=False, alpha=0.82)
    hw_, hh_ = tpt(x_cur + car_w * 0.42, 0.0)
    fb.fill_rect(hw_ - win_sz / 2.0, hh_ - win_sz / 2.0, win_sz, win_sz, T.AMBER_BRIGHT, alpha=0.95)
    tipx, tipy = tpt(x_cur + car_w * 1.25, 0.0)
    for spread, al in ((0.58, 0.14), (0.30, 0.16)):
        c1 = tpt(x_cur + car_w * 1.25 + aw * 0.12, -car_h * spread)
        c2 = tpt(x_cur + car_w * 1.25 + aw * 0.12, car_h * spread)
        fb.polygon([(tipx, tipy), c1, c2], (255, 236, 190), alpha=al)

    # luminous hex gate on the right
    cx, cy = x + w * 0.66, y + 206
    fb.glow(cx, cy, 190, (255, 214, 150), 0.30, 6)
    fb.glow(cx, cy, 150, T.CYAN, 0.30, 5)
    for k in range(16):
        ang = math.radians(k * 22.5 + 8)
        r0, r1 = 118, 138 + (10 if k % 2 == 0 else 0)
        fb.line(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang), cx + r1 * math.cos(ang), cy + r1 * math.sin(ang),
                (255, 226, 170) if k % 2 == 0 else T.CYAN, 2, alpha=0.30, caps=False)
    steps = 8
    for i in range(steps):
        f = i / (steps - 1)
        r = 112 * (1.0 - 0.80 * f)
        col = lerp_color((36, 96, 140), (255, 250, 236), f ** 0.85)
        fb.polygon(_hex_pts(cx, cy, r), col)
    fb.polygon_outline(_hex_pts(cx, cy, 122), (255, 236, 190), 2, closed=True, caps=False)
    fb.polygon_outline(_hex_pts(cx, cy, 104, -8), T.CYAN, 2, closed=True, caps=False)
    fb.polygon_outline(_hex_pts(cx, cy, 124, 0), T.INK, 3, closed=True, caps=False)
    fb.glow(cx, cy, 40, T.WHITE, 0.55, 3)
    fb.fill_circle(cx, cy, 13, T.WHITE)
    # deck / threshold at the bottom
    floor_y = y + h - 82
    _vgrad(fb, x, floor_y, w, y + h - floor_y, (24, 22, 58), (10, 10, 28))
    fb.line(x, floor_y, x + w, floor_y, (92, 100, 160), 2, alpha=0.6, caps=False)
    for rr, ry_, al, col in ((128, 20, 0.22, (255, 214, 150)), (86, 13, 0.24, (120, 226, 240))):
        pts = [(cx + rr * math.cos(math.radians(a)), floor_y + 26 + ry_ * math.sin(math.radians(a))) for a in range(0, 360, 20)]
        fb.polygon(pts, col, alpha=al)
    # traveller with a backpack walking toward the gate
    fx, fy = x + w * 0.26, floor_y + 24
    _figure(fb, fx, fy, 126, body=(16, 15, 40), rim=(255, 220, 160), rim_side=1)
    pack = [(fx - 26, fy - 90), (fx - 12, fy - 94), (fx - 10, fy - 52), (fx - 24, fy - 48)]
    fb.polygon(pack, (58, 48, 84))
    fb.polygon_outline(pack, (255, 214, 150), 1, closed=True, caps=False, alpha=0.7)
    fb.line(fx - 24, fy - 86, fx - 12, fy - 90, (255, 220, 160), 2, caps=False)


_ART = {
    "window": _art_window,
    "chart": _art_chart,
    "cabin": _art_cabin,
    "seals": _art_seals,
    "gate": _art_gate,
    "inscription": _art_inscription,
    "starfield": _art_starfield,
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
    # backdrop: deep plum gradient
    _vgrad(fb, 0, 0, W, H, (16, 13, 36), (26, 19, 46))

    # illustration card
    ax, ay, aw, ah = ART_RECT
    draw_panel(fb, ax, ay, aw, ah, fill=T.PANEL_DEEP, border=accent, cut=20, alpha=0.96)
    ix, iy, iw, ih = ax + 8, ay + 8, aw - 16, ah - 16
    inner = Framebuffer(iw, ih, (12, 12, 28), scale=fb.scale)
    _ART[page.art](inner, 0, 0, iw, ih)
    py0, py1 = fb._c(iy), fb._c(iy + ih)
    px0, px1 = fb._c(ix), fb._c(ix + iw)
    hh = min(py1 - py0, inner.h)
    ww = min(px1 - px0, inner.w)
    fb.px[py0:py0 + hh, px0:px0 + ww] = inner.px[:hh, :ww]
    draw_text(fb, ax + aw // 2, ay + ah + 10, page.caption, DIMTXT, scale=2, align="center")

    # heading block
    draw_text(fb, TEXT_X, KICKER_Y, page.kicker, accent, scale=2)
    draw_text(fb, TEXT_X + text_width(page.kicker, 2) + 18, KICKER_Y,
              f"共 {total} 页", DIMTXT, scale=2)
    draw_text(fb, TEXT_X, TITLE_Y, page.title, T.CREAM_LIGHT, scale=5)
    fb.line(TEXT_X, DIVIDER_Y, 1180, DIVIDER_Y, accent, 1, alpha=0.55, caps=False)
    fb.line(TEXT_X, DIVIDER_Y, TEXT_X + 120, DIVIDER_Y, accent, 2, alpha=0.95, caps=False)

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

    # fade-in from black on every page turn.  A 256-entry LUT avoids converting
    # the whole framebuffer to float32 (49 MB temporary at 2.0x scale) on every
    # frame of the fade — the main cause of fullscreen page-turn stalls.
    if fade < 1.0:
        a = max(0, min(256, int(round((1.0 - fade) * 256.0))))
        if a:
            lut = (((np.arange(256, dtype=np.uint16)[:, None] * (256 - a)
                     + np.array((6, 5, 14), dtype=np.uint16)[None, :] * a) >> 8)
                   .astype(np.uint8))
            px = fb.px
            for c in range(3):
                px[:, :, c] = lut[:, c][px[:, :, c]]

    # navigation
    if mode == "ending" and index == total - 1:
        draw_button(fb, *STORY_EXIT, "退出", hovered=(game.hover_button == "story_exit"),
                    primary=False, color=T.CORAL, scale=3)
    draw_button(fb, *STORY_SKIP, "跳过", hovered=(game.hover_button == "story_skip"), primary=False, scale=3)
    draw_button(fb, *STORY_NEXT, next_label(mode, index), hovered=(game.hover_button == "story_next"),
                primary=True, color=accent, scale=3)
