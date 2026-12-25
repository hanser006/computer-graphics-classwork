"""Software rasterizer primitives.

Everything visible in UNFADED LIGHTCONE is produced by this module.  OpenGL is only
used at the very end to blit the finished RGB framebuffer to the window as one
textured quad.  Algorithms intentionally follow the course material:

* Bresenham line drawing (with arbitrary stroke width)
* midpoint circle / midpoint ellipse
* scan-line polygon fill with an edge table + active edge table
* Cohen-Sutherland, Liang-Barsky line clipping
* Sutherland-Hodgman polygon clipping
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Iterable, Sequence

import numpy as np

Color = tuple[int, int, int]
Point = tuple[float, float]

# Outcode bits used by Cohen-Sutherland (screen coordinates, y grows down).
INSIDE = 0
LEFT = 1
RIGHT = 2
TOP = 4
BOTTOM = 8


@lru_cache(maxsize=1024)
def _circle_spans(r: int) -> tuple[tuple[int, int], ...]:
    """Return (dy, half_width) for every row of a filled circle.

    Outlines use the integer midpoint circle below.  For solid fills we want
    exact pixel-centre coverage (dx^2 + dy^2 <= r^2), so each row half-width is
    obtained with an integer square root.  This avoids the slightly flat top
    that a naive span conversion of the 8-symmetric outline produces.
    """
    return tuple((dy, math.isqrt(max(0, r * r - dy * dy))) for dy in range(r + 1))


def midpoint_circle_points(cx: int, cy: int, r: int) -> list[tuple[int, int]]:
    """Integer midpoint circle, 8-connected symmetric points."""
    r = int(round(r))
    if r < 0:
        return []
    pts: list[tuple[int, int]] = []
    x, y, d = 0, r, 1 - r
    while x <= y:
        pts.extend(
            (
                (cx + x, cy + y),
                (cx - x, cy + y),
                (cx + x, cy - y),
                (cx - x, cy - y),
                (cx + y, cy + x),
                (cx - y, cy + x),
                (cx + y, cy - x),
                (cx - y, cy - x),
            )
        )
        if d < 0:
            d += 2 * x + 3
        else:
            d += 2 * (x - y) + 5
            y -= 1
        x += 1
    return pts


def midpoint_ellipse_points(cx: int, cy: int, rx: int, ry: int) -> list[tuple[int, int]]:
    """Integer midpoint ellipse (two regions), returned as 4-way symmetric points."""
    rx, ry = abs(int(round(rx))), abs(int(round(ry)))
    if rx == 0 or ry == 0:
        return []
    pts: list[tuple[int, int]] = []

    def plot(x: int, y: int) -> None:
        pts.extend(((cx + x, cy + y), (cx - x, cy + y), (cx + x, cy - y), (cx - x, cy - y)))

    rx2, ry2 = rx * rx, ry * ry
    x, y = 0, ry
    px, py = 0, 2 * rx2 * y
    p = ry2 - rx2 * ry + 0.25 * rx2
    while px < py:
        plot(x, y)
        x += 1
        px += 2 * ry2
        if p < 0:
            p += ry2 + px
        else:
            y -= 1
            py -= 2 * rx2
            p += ry2 + px - py
    p = ry2 * (x + 0.5) ** 2 + rx2 * (y - 1) ** 2 - rx2 * ry2
    while y > 0:
        plot(x, y)
        y -= 1
        py -= 2 * rx2
        if p > 0:
            p += rx2 - py
        else:
            x += 1
            px += 2 * ry2
            p += rx2 - py + px
    return pts


# ---------------------------------------------------------------------------
# Clipping
# ---------------------------------------------------------------------------
def _outcode(x: float, y: float, xmin: float, ymin: float, xmax: float, ymax: float) -> int:
    code = INSIDE
    if x < xmin:
        code |= LEFT
    elif x > xmax:
        code |= RIGHT
    if y < ymin:
        code |= TOP
    elif y > ymax:
        code |= BOTTOM
    return code


def clip_line_cohen_sutherland(
    x0: float, y0: float, x1: float, y1: float,
    xmin: float, ymin: float, xmax: float, ymax: float,
) -> tuple[float, float, float, float] | None:
    """Cohen-Sutherland endpoint clipping.  Returns (x0,y0,x1,y1) or None."""
    c0 = _outcode(x0, y0, xmin, ymin, xmax, ymax)
    c1 = _outcode(x1, y1, xmin, ymin, xmax, ymax)
    while True:
        if not (c0 | c1):
            return (x0, y0, x1, y1)
        if c0 & c1:
            return None
        c = c0 or c1
        if c & TOP:
            x = x0 + (x1 - x0) * (ymin - y0) / (y1 - y0)
            y = ymin
        elif c & BOTTOM:
            x = x0 + (x1 - x0) * (ymax - y0) / (y1 - y0)
            y = ymax
        elif c & RIGHT:
            y = y0 + (y1 - y0) * (xmax - x0) / (x1 - x0)
            x = xmax
        else:  # LEFT
            y = y0 + (y1 - y0) * (xmin - x0) / (x1 - x0)
            x = xmin
        if c == c0:
            x0, y0 = x, y
            c0 = _outcode(x0, y0, xmin, ymin, xmax, ymax)
        else:
            x1, y1 = x, y
            c1 = _outcode(x1, y1, xmin, ymin, xmax, ymax)


def clip_line_liang_barsky(
    x0: float, y0: float, x1: float, y1: float,
    xmin: float, ymin: float, xmax: float, ymax: float,
) -> tuple[float, float, float, float] | None:
    """Liang-Barsky parametric line clipping."""
    dx, dy = x1 - x0, y1 - y0
    p = (-dx, dx, -dy, dy)
    q = (x0 - xmin, xmax - x0, y0 - ymin, ymax - y0)
    u0, u1 = 0.0, 1.0
    for pi, qi in zip(p, q):
        if pi == 0:
            if qi < 0:
                return None
            continue
        r = qi / pi
        if pi < 0:
            if r > u1:
                return None
            if r > u0:
                u0 = r
        else:
            if r < u0:
                return None
            if r < u1:
                u1 = r
    return (x0 + u0 * dx, y0 + u0 * dy, x0 + u1 * dx, y0 + u1 * dy)


def clip_polygon_sutherland_hodgman(
    points: Sequence[Point],
    xmin: float, ymin: float, xmax: float, ymax: float,
) -> list[Point]:
    """Clip a polygon against an axis-aligned rectangle (4 half-plane passes)."""

    def clip_edge(poly: list[Point], inside, intersect) -> list[Point]:
        if not poly:
            return []
        out: list[Point] = []
        prev = poly[-1]
        prev_in = inside(prev)
        for cur in poly:
            cur_in = inside(cur)
            if cur_in:
                if not prev_in:
                    out.append(intersect(prev, cur))
                out.append(cur)
            elif prev_in:
                out.append(intersect(prev, cur))
            prev, prev_in = cur, cur_in
        return out

    def ix(x_edge: float):
        def f(a: Point, b: Point) -> Point:
            t = (x_edge - a[0]) / (b[0] - a[0])
            return (x_edge, a[1] + t * (b[1] - a[1]))
        return f

    def iy(y_edge: float):
        def f(a: Point, b: Point) -> Point:
            t = (y_edge - a[1]) / (b[1] - a[1])
            return (a[0] + t * (b[0] - a[0]), y_edge)
        return f

    poly = [(float(x), float(y)) for x, y in points]
    poly = clip_edge(poly, lambda p: p[0] >= xmin, ix(xmin))
    poly = clip_edge(poly, lambda p: p[0] <= xmax, ix(xmax))
    poly = clip_edge(poly, lambda p: p[1] >= ymin, iy(ymin))
    poly = clip_edge(poly, lambda p: p[1] <= ymax, iy(ymax))
    return poly


@lru_cache(maxsize=256)
def _radial_mask(r: int) -> np.ndarray:
    """Smooth radial falloff mask: (1 - d^2/r^2)^2 inside the circle."""
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    d2 = (xx * xx + yy * yy) / float(max(1, r * r))
    return np.clip(1.0 - d2, 0.0, 1.0) ** 2


@lru_cache(maxsize=8)
def _vignette_mask(w: int, h: int, power: float) -> np.ndarray:
    """Edge falloff mask (0 in the centre, 1 at the corners) for the vignette."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - (w - 1) / 2.0) / ((w - 1) / 2.0)
    ny = (yy - (h - 1) / 2.0) / ((h - 1) / 2.0)
    d = np.sqrt(nx * nx * 0.94 + ny * ny * 0.98)
    m = np.clip((d - 0.52) / 0.78, 0.0, 1.0) ** power
    return m[..., None]


# ---------------------------------------------------------------------------
# Framebuffer
# ---------------------------------------------------------------------------
class Framebuffer:
    """RGB8 framebuffer with software primitives.  Row 0 is the top row.

    All public drawing methods take *logical* coordinates (default 1280x800
    design space).  The physical pixel buffer is ``logical_size * scale`` so
    higher resolutions re-rasterize every primitive at real pixel density
    instead of stretching a low-resolution image.
    """

    GLOBAL_SCALE = 1.0

    @classmethod
    def set_global_scale(cls, scale: float) -> None:
        cls.GLOBAL_SCALE = max(0.5, float(scale))

    def __init__(self, width: int, height: int, bg: Color = (0, 0, 0), scale: float | None = None):
        self.scale = self.GLOBAL_SCALE if scale is None else float(scale)
        self.lw, self.lh = int(width), int(height)  # logical design size
        self.w = max(1, int(round(width * self.scale)))   # physical pixels
        self.h = max(1, int(round(height * self.scale)))
        self.px = np.empty((self.h, self.w, 3), dtype=np.uint8)
        self.px[:] = bg
        self.fill_pixels = 0
        self.line_pixels = 0

    def _c(self, v: float) -> int:
        """Logical coordinate -> physical pixel."""
        return int(round(v * self.scale))

    # -- basic pixel access -------------------------------------------------
    def clear(self, color: Color) -> None:
        self.px[:] = color

    def copy_from(self, other: "Framebuffer") -> None:
        np.copyto(self.px, other.px)

    def set_pixel(self, x: float, y: float, color: Color) -> None:
        self._set_pixel(self._c(x), self._c(y), color)

    def _set_pixel(self, x: int, y: int, color: Color) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y, x] = color

    def blend_pixel(self, x: float, y: float, color: Color, alpha: float = 1.0) -> None:
        self._blend_pixel(self._c(x), self._c(y), color, alpha)

    def _blend_pixel(self, x: int, y: int, color: Color, alpha: float = 1.0) -> None:
        if not (0 <= x < self.w and 0 <= y < self.h):
            return
        try:
            vals = list(color)[:3]
        except TypeError:
            vals = [color] * 3
        c = np.array([int(v) & 0xFF for v in (vals + [0, 0, 0])[:3]], dtype=np.float32)
        if alpha >= 0.999:
            self.px[y, x] = c.astype(np.uint8)
            return
        a = max(0.0, min(1.0, alpha))
        old = self.px[y, x].astype(np.float32)
        self.px[y, x] = (old * (1.0 - a) + c * a + 0.5).astype(np.uint8)

    # -- spans / rectangles ------------------------------------------------
    def hline(self, xa: float, xb: float, y: float, color: Color, alpha: float = 1.0) -> None:
        self._hline(self._c(xa), self._c(xb), self._c(y), color, alpha)

    def _hline(self, xa: int, xb: int, y: int, color: Color, alpha: float = 1.0) -> None:
        if y < 0 or y >= self.h:
            return
        if xa > xb:
            xa, xb = xb, xa
        if xb < 0 or xa >= self.w:
            return
        xa = max(0, xa)
        xb = min(self.w - 1, xb)
        if alpha >= 0.999:
            self.px[y, xa:xb + 1] = color
        else:
            a = max(0, min(255, int(round(alpha * 256))))
            seg = self.px[y, xa:xb + 1].astype(np.uint16)
            c = np.asarray(color, dtype=np.uint16)
            self.px[y, xa:xb + 1] = ((seg * (256 - a) + c * a) >> 8).astype(np.uint8)
        self.fill_pixels += xb - xa + 1

    def fill_rect(self, x: float, y: float, w: float, h: float, color: Color, alpha: float = 1.0) -> None:
        self._fill_rect(self._c(x), self._c(y), self._c(w), self._c(h), color, alpha)

    def _fill_rect(self, x: int, y: int, w: int, h: int, color: Color, alpha: float = 1.0) -> None:
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        if alpha >= 0.999:
            self.px[y0:y1, x0:x1] = color
        else:
            a = max(0, min(1.0, alpha))
            reg = self.px[y0:y1, x0:x1].astype(np.float32)
            self.px[y0:y1, x0:x1] = (reg * (1.0 - a) + np.asarray(color, dtype=np.float32) * a + 0.5).astype(np.uint8)
        self.fill_pixels += (x1 - x0) * (y1 - y0)

    # -- Bresenham line ----------------------------------------------------
    def line(
        self, x0: float, y0: float, x1: float, y1: float,
        color: Color, width: int = 1, alpha: float = 1.0, caps: bool = True,
    ) -> None:
        """Bresenham line.  width > 1 draws offset parallel Bresenham strokes."""
        self._line(self._c(x0), self._c(y0), self._c(x1), self._c(y1),
                   color, max(1, self._c(width)), alpha, caps)

    def _line(self, ix0: int, iy0: int, ix1: int, iy1: int,
              color: Color, width: int, alpha: float, caps: bool) -> None:
        if width == 1:
            self._bresenham(ix0, iy0, ix1, iy1, color, alpha)
            return
        dx, dy = ix1 - ix0, iy1 - iy0
        length = math.hypot(dx, dy)
        if length < 1e-6:
            self._fill_circle_px(ix0, iy0, width // 2, color, alpha)
            return
        nx, ny = -dy / length, dx / length
        for k in range(width):
            off = k - (width - 1) / 2.0
            ox, oy = int(round(nx * off)), int(round(ny * off))
            self._bresenham(ix0 + ox, iy0 + oy, ix1 + ox, iy1 + oy, color, alpha)
        if caps:
            r = width // 2
            if r > 0:
                self._fill_circle_px(ix0, iy0, r, color, alpha)
                self._fill_circle_px(ix1, iy1, r, color, alpha)

    def _bresenham(self, x0: int, y0: int, x1: int, y1: int, color: Color, alpha: float) -> None:
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        # Normalize color to exactly 3 uint8-safe channels; malformed colors
        # must never reach numpy indexing/assignment.
        try:
            vals = list(color)[:3]
        except TypeError:
            vals = [color] * 3
        c = tuple(int(v) & 0xFF for v in (vals + [0, 0, 0])[:3])
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        px = self.px
        w, h = self.w, self.h
        if alpha >= 0.999:
            while True:
                if 0 <= x0 < w and 0 <= y0 < h:
                    px[y0, x0] = c
                    self.line_pixels += 1
                if x0 == x1 and y0 == y1:
                    break
                e2 = 2 * err
                if e2 >= dy:
                    err += dy
                    x0 += sx
                if e2 <= dx:
                    err += dx
                    y0 += sy
        else:
            while True:
                self._blend_pixel(x0, y0, color, alpha)
                if x0 == x1 and y0 == y1:
                    break
                e2 = 2 * err
                if e2 >= dy:
                    err += dy
                    x0 += sx
                if e2 <= dx:
                    err += dx
                    y0 += sy

    def polyline(
        self, points: Sequence[Point], color: Color, width: int = 1,
        closed: bool = False, alpha: float = 1.0, caps: bool = True,
    ) -> None:
        if len(points) < 2:
            return
        pw = max(1, self._c(width))
        n = len(points)
        for i in range(n - 1 + (1 if closed else 0)):
            a, b = points[i], points[(i + 1) % n]
            self._line(self._c(a[0]), self._c(a[1]), self._c(b[0]), self._c(b[1]),
                       color, pw, alpha, caps)

    # -- circles / ellipses ------------------------------------------------
    def circle(self, cx: float, cy: float, r: float, color: Color, width: int = 1, alpha: float = 1.0) -> None:
        cx_i, cy_i = self._c(cx), self._c(cy)
        r_i = self._c(r)
        if r_i < 0:
            return
        pts: set[tuple[int, int]] = set()
        width = max(1, self._c(width))
        for k in range(width):
            rr = int(r_i + k - (width - 1) / 2.0 + (0.5 if width > 1 else 0))
            if rr < 0:
                continue
            pts.update(midpoint_circle_points(cx_i, cy_i, rr))
        if alpha >= 0.999:
            for x, y in pts:
                self._set_pixel(x, y, color)
                self.line_pixels += 1
        else:
            for x, y in pts:
                self._blend_pixel(x, y, color, alpha)
                self.line_pixels += 1

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, color: Color, width: int = 1, alpha: float = 1.0) -> None:
        cx_i, cy_i = self._c(cx), self._c(cy)
        rx_i, ry_i = self._c(rx), self._c(ry)
        pts: set[tuple[int, int]] = set()
        for k in range(max(1, self._c(width))):
            pts.update(midpoint_ellipse_points(cx_i, cy_i, rx_i + k, ry_i + k))
        if alpha >= 0.999:
            for x, y in pts:
                self._set_pixel(x, y, color)
                self.line_pixels += 1
        else:
            for x, y in pts:
                self._blend_pixel(x, y, color, alpha)
                self.line_pixels += 1

    def fill_circle(self, cx: float, cy: float, r: float, color: Color, alpha: float = 1.0) -> None:
        self._fill_circle_px(self._c(cx), self._c(cy), self._c(r), color, alpha)

    def _fill_circle_px(self, cx_i: int, cy_i: int, r_i: int, color: Color, alpha: float) -> None:
        if r_i < 0:
            return
        for dy, half in _circle_spans(r_i):
            self._hline(cx_i - half, cx_i + half, cy_i + dy, color, alpha)
            if dy:
                self._hline(cx_i - half, cx_i + half, cy_i - dy, color, alpha)

    def glow(self, cx: float, cy: float, r: float, color: Color, strength: float = 0.3, steps: int = 5) -> None:
        """Soft radial halo blended from a cached falloff mask (numpy patch blend)."""
        if r <= 0 or strength <= 0:
            return
        ri = int(math.ceil(r * self.scale))
        if ri > 1200:
            ri = 1200
        mask = _radial_mask(ri) * float(strength)
        x0 = self._c(cx) - ri
        y0 = self._c(cy) - ri
        x1 = x0 + 2 * ri + 1
        y1 = y0 + 2 * ri + 1
        sx0, sy0 = max(0, x0), max(0, y0)
        sx1, sy1 = min(self.w, x1), min(self.h, y1)
        if sx1 <= sx0 or sy1 <= sy0:
            return
        sub = mask[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0, None]
        reg = self.px[sy0:sy1, sx0:sx1].astype(np.float32)
        col = np.asarray(color, dtype=np.float32)
        delta = col - reg
        delta *= sub
        reg += delta
        reg += 0.5
        np.clip(reg, 0.0, 255.0, out=reg)
        self.px[sy0:sy1, sx0:sx1] = reg.astype(np.uint8)

    # -- scan-line polygon fill -------------------------------------------
    def polygon(
        self, points: Sequence[Point], color: Color, alpha: float = 1.0,
        color2: Color | None = None,
    ) -> int:
        points = [(self._c(x), self._c(y)) for x, y in points]
        return self._polygon_px(points, color, alpha, color2)

    def _polygon_px(
        self, points: Sequence[Point], color: Color, alpha: float = 1.0,
        color2: Color | None = None,
    ) -> int:
        """Even-odd scan-line fill using an edge table and active edge table.

        points: polygon vertices in screen space.  color2 enables a vertical
        gradient from the top-most scan-line (color) to the bottom (color2).
        Returns the number of filled pixels.
        """
        pts = [(float(x), float(y)) for x, y in points]
        if len(pts) < 3:
            return 0
        ys = [p[1] for p in pts]
        ymin, ymax = min(ys), max(ys)
        y_start_raw = math.ceil(ymin - 0.5)
        y_end_raw = math.ceil(ymax - 0.5) - 1
        if y_end_raw < y_start_raw:
            return 0
        # Clamp the scan range to the framebuffer: a stray huge coordinate must
        # never turn the edge-table loop into a multi-second stall.
        y_start = max(0, y_start_raw)
        y_end = min(self.h - 1, y_end_raw)
        if y_end < y_start:
            return 0

        buckets: dict[int, list[list[float]]] = {}
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if y0 == y1:
                continue
            if y0 > y1:
                x0, x1, y0, y1 = x1, x0, y1, y0
            first = max(y_start, math.ceil(y0 - 0.5))
            last = min(y_end, math.ceil(y1 - 0.5) - 1)
            if last < first:
                continue
            inv = (x1 - x0) / (y1 - y0)
            x_at_first = x0 + (first + 0.5 - y0) * inv
            buckets.setdefault(first, []).append([float(last), x_at_first, inv])

        active: list[list[float]] = []
        c_top = np.asarray(color, dtype=np.float32)
        c_bot = np.asarray(color2 if color2 is not None else color, dtype=np.float32)
        span = max(1, y_end_raw - y_start_raw)
        total = 0
        for y in range(y_start, y_end + 1):
            new_edges = buckets.get(y)
            if new_edges:
                active.extend(new_edges)
            if active:
                active = [e for e in active if e[0] >= y]
                active.sort(key=lambda e: e[1])
            if not active:
                continue
            if color2 is not None:
                t = (y - y_start_raw) / span
                row_color = tuple(int(round(c_top[k] * (1.0 - t) + c_bot[k] * t)) for k in range(3))
            else:
                row_color = color
            for j in range(0, len(active) - 1, 2):
                xl, xr = active[j][1], active[j + 1][1]
                xa = math.ceil(xl - 0.5)
                xb = math.floor(xr - 0.5)
                if xb >= xa:
                    self._hline(xa, xb, y, row_color, alpha)
                    total += xb - xa + 1
            for e in active:
                e[1] += e[2]
        return total

    def polygon_outline(
        self, points: Sequence[Point], color: Color, width: int = 1, closed: bool = True,
        alpha: float = 1.0, caps: bool = True,
    ) -> None:
        self.polyline(points, color, width, closed=closed, alpha=alpha, caps=caps)

    def chamfer_polygon(
        self, x: float, y: float, w: float, h: float, cut: float,
        fill: Color | None = None, border: Color | None = None,
        border_width: int = 2, alpha: float = 1.0, fill2: Color | None = None,
    ) -> list[Point]:
        cut = min(cut, w / 2.0, h / 2.0)
        pts = [
            (x + cut, y), (x + w - cut, y), (x + w, y + cut), (x + w, y + h - cut),
            (x + w - cut, y + h), (x + cut, y + h), (x, y + h - cut), (x, y + cut),
        ]
        if fill is not None:
            self.polygon(pts, fill, alpha=alpha, color2=fill2)
        if border is not None:
            self.polygon_outline(pts, border, width=border_width, closed=True, alpha=1.0, caps=False)
        return pts

    def save(self, path: str) -> None:
        from PIL import Image
        Image.fromarray(self.px, "RGB").save(path)

    def vignette(self, strength: float = 0.42, color: Color = (10, 8, 24), power: float = 2.2) -> None:
        """Darken the corners with a cached radial mask (whole-frame colour grade)."""
        m = _vignette_mask(self.w, self.h, float(power)) * float(strength)
        arr = self.px.astype(np.float32)
        c = np.asarray(color, dtype=np.float32)
        arr = arr * (1.0 - m) + c * m
        self.px[:] = np.clip(arr + 0.5, 0.0, 255.0).astype(np.uint8)


# ---------------------------------------------------------------------------
# Small geometry helpers used by UI and effects
# ---------------------------------------------------------------------------
def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(a: Color, b: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def scale_color(c: Color, factor: float) -> Color:
    return tuple(max(0, min(255, int(round(v * factor)))) for v in c)  # type: ignore[return-value]
