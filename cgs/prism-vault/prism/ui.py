"""Reusable HUD widgets built on the software primitives and bitmap ROM."""
from __future__ import annotations

from . import theme as T
from .font import draw_text, text_width
from .raster import Framebuffer, midpoint_circle_points


def chamfer_pts(x: float, y: float, w: float, h: float, cut: float):
    cut = min(cut, w / 2.0, h / 2.0)
    return [
        (x + cut, y), (x + w - cut, y), (x + w, y + cut), (x + w, y + h - cut),
        (x + w - cut, y + h), (x + cut, y + h), (x, y + h - cut), (x, y + cut),
    ]


def draw_panel(
    fb: Framebuffer, x: float, y: float, w: float, h: float,
    fill=T.PANEL, border=T.CYAN, cut: float = 18, alpha: float = 0.96,
    border_width: int = 2, shadow: bool = True, accent: bool = True,
) -> None:
    """Single crisp chamfered surface with one border.

    ``shadow`` / ``accent`` are kept for call compatibility; stacked shadows,
    top sheen bars, inner hairline frames and corner brackets are omitted so
    the sci-fi silhouette stays clean without redundant layering.
    """
    fb.chamfer_polygon(x, y, w, h, cut, fill=fill, border=border,
                       border_width=border_width, alpha=min(alpha, 0.96))


def _half_arc(cx: int, cy: int, r: int, side: str, color, width: int = 1) -> None:
    pts: set[tuple[int, int]] = set()
    for k in range(max(1, width)):
        rr = r - k
        if rr < 0:
            continue
        for px, py in midpoint_circle_points(cx, cy, rr):
            if side == "left" and px <= cx:
                pts.add((px, py))
            elif side == "right" and px >= cx:
                pts.add((px, py))
    for px, py in pts:
        fb.blend_pixel(px, py, color, 1.0)


def draw_pill(
    fb: Framebuffer, x: int, y: int, w: int, h: int,
    fill=None, alpha: float = 1.0, border=None, border_width: int = 2,
) -> None:
    """Stadium / pill shape using rectangle spans + midpoint semicircles."""
    r = h // 2
    cy = y + r
    if fill is not None:
        fb.fill_rect(x + r, y, w - 2 * r, h, fill, alpha)
        fb.fill_circle(x + r, cy, r, fill, alpha)
        fb.fill_circle(x + w - r, cy, r, fill, alpha)
    if border is not None:
        bw = max(1, border_width)
        fb.line(x + r, y, x + w - r, y, border, bw, caps=False)
        fb.line(x + r, y + h - 1, x + w - r, y + h - 1, border, bw, caps=False)
        # left/right arcs, nudged by half the stroke for thicker borders
        for k in range(bw):
            rr = r - k
            if rr < 0:
                continue
            for px, py in midpoint_circle_points(x + r, cy, rr):
                if px <= x + r:
                    fb.set_pixel(px, py, border)
            for px, py in midpoint_circle_points(x + w - r, cy, rr):
                if px >= x + w - r:
                    fb.set_pixel(px, py, border)


def draw_button(
    fb: Framebuffer, x: int, y: int, w: int, h: int, label: str,
    hovered: bool = False, primary: bool = False, color=T.CYAN,
    scale: int = 2, disabled: bool = False, cut: int = 8,
) -> None:
    if primary:
        fill = color if not disabled else T.DIM
        if hovered and not disabled:
            fill = tuple(min(255, v + 28) for v in color)
        border = T.CYAN_BRIGHT if hovered and not disabled else fill
        tx_color = T.INK if not disabled else (220, 220, 230)
    else:
        fill = (34, 38, 66) if hovered else (24, 26, 48)
        border = color if hovered else (72, 86, 128)
        if disabled:
            border = (54, 56, 82)
        tx_color = T.WHITE if not disabled else T.DIM
    fb.chamfer_polygon(x, y, w, h, cut, fill=fill, border=border, border_width=2, alpha=0.96)
    ty = y + (h - 7 * scale) // 2 + 1
    draw_text(fb, x + w // 2, ty, label, tx_color, scale=scale, align="center")


def draw_keycap(fb: Framebuffer, x: int, y: int, label: str, scale: int = 2, color=T.CREAM) -> int:
    tw = text_width(label, scale)
    w = max(26, tw + 14)
    h = 7 * scale + 12
    fb.chamfer_polygon(x, y, w, h, 5, fill=(30, 32, 54), border=(92, 100, 140), border_width=1, alpha=0.96)
    draw_text(fb, x + w // 2, y + 6, label, color, scale=scale, align="center")
    return w


def draw_diamond(fb: Framebuffer, cx: float, cy: float, r: float, fill=None, border=None, width: int = 1) -> None:
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    if fill is not None:
        fb.polygon(pts, fill)
    if border is not None:
        fb.polygon_outline(pts, border, width=width, closed=True)


def draw_divider(fb: Framebuffer, x: int, y: int, w: int, color=T.CYAN_DIM) -> None:
    fb.line(x, y, x + w, y, color, 1, alpha=0.65, caps=False)


def draw_section_label(fb: Framebuffer, x: int, y: int, index: str, text: str, color=T.CYAN) -> None:
    draw_text(fb, x, y, index, color, scale=2)
    draw_text(fb, x + 26, y, text, T.MUTED, scale=2)
