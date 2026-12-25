"""The isometric chamber: cached static layers + per-frame animated props.

World coordinates: x runs along the right wall, y along the left wall, z is up.
The static room is rendered once per view mode (halftone / blueprint) and then
copied into the live framebuffer each frame; only the portal, core, relay orb,
conduits and overlays are re-rasterized dynamically.
"""
from __future__ import annotations

import math
import random

import numpy as np

from . import theme as T
from .font import draw_text, text_width
from .meshes import (
    Face, box_faces, draw_faces, draw_icosa, prism_faces,
)
from .raster import (
    Framebuffer, clip_line_liang_barsky, lerp, lerp_color, midpoint_circle_points,
)
from .transform import (
    IsoProjector, apply3, apply3_many, euler_core_matrix, m3_rotate, rotate_point_2d,
)

W, H = 1280, 800
ROOM_W, ROOM_D, ROOM_H = 11.5, 10.0, 6.4
SCALE = 42.0
ORIGIN = (680.0, 300.0)

# Anchor geometry (world space)
PORTAL_Y, PORTAL_Z, PORTAL_R = 4.6, 3.25, 2.05
CORE_XY, CORE_Z = (10.2, 3.6), 3.65
RELAY_XY, RELAY_Z = (1.9, 7.5), 2.25
PILLAR_XY, PILLAR_Z = (4.2, 3.0), 2.4   # centre of the prism pillar shaft
WINDOW = (6.25, 9.35, 2.95, 5.65)  # x0, x1, z0, z1 on the right wall

CONDUIT_CORE = [(9.55, 4.2, 0.05), (7.35, 5.0, 0.05), (5.6, 5.15, 0.05), (2.2, 4.9, 0.05), (0.36, 4.28, 0.05), (0.02, 4.28, 0.55)]
CONDUIT_RELAY = [(2.38, 7.2, 0.05), (3.5, 6.3, 0.05), (5.0, 5.72, 0.05), (2.42, 5.48, 0.05), (0.46, 4.92, 0.05), (0.02, 4.92, 0.55)]
CONDUIT_PILLAR = [(3.9, 3.4, 0.05), (3.2, 4.1, 0.05), (2.6, 4.9, 0.05), (1.2, 4.62, 0.05), (0.32, 4.6, 0.05), (0.02, 4.6, 0.55)]


class RoomRenderer:
    def __init__(self):
        self.P = IsoProjector(ORIGIN[0], ORIGIN[1], SCALE)
        self.cache = Framebuffer(W, H, T.BG)
        self.bp_cache = Framebuffer(W, H, (10, 17, 38))
        # wall lantern anchor points + window light shaft quad + dust motes
        self.sconce_pts = [self.right(4.55, 4.85), self.right(10.55, 4.55),
                           self.P.project(0, 1.05, 4.75), self.P.project(0, 8.55, 4.75)]
        x0w, x1w, z0w, z1w = WINDOW
        self.shaft = [self.P.project(x0w, 0, z0w), self.P.project(x1w, 0, z0w),
                      self.floor(x1w - 2.2, 4.4, 0.02), self.floor(x0w - 1.9, 3.5, 0.02)]
        rng = random.Random(11)
        self._motes = [(rng.random(), rng.random(), rng.uniform(0.0, 6.283), rng.choice((1, 1, 1, 2, 2)))
                       for _ in range(16)]
        self._build_normal()
        self._build_blueprint()

    # ------------------------------------------------------- cache rescaling
    @staticmethod
    def _resize_rgb(src: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
        """Separable bilinear resize in pure NumPy (no Pillow in gameplay)."""
        h, w = src.shape[:2]
        if h == out_h and w == out_w:
            return src.copy()
        ys = np.clip((np.arange(out_h, dtype=np.float32) + 0.5) * (h / out_h) - 0.5, 0, h - 1)
        y0 = np.floor(ys).astype(np.int32)
        y1 = np.minimum(y0 + 1, h - 1)
        wy = (ys - y0).astype(np.float32)[:, None, None]
        tmp = src[y0].astype(np.float32) * (1.0 - wy) + src[y1].astype(np.float32) * wy
        xs = np.clip((np.arange(out_w, dtype=np.float32) + 0.5) * (w / out_w) - 0.5, 0, w - 1)
        x0 = np.floor(xs).astype(np.int32)
        x1 = np.minimum(x0 + 1, w - 1)
        wx = (xs - x0).astype(np.float32)[None, :, None]
        out = tmp[:, x0] * (1.0 - wx) + tmp[:, x1] * wx
        return np.clip(out + 0.5, 0.0, 255.0).astype(np.uint8)

    def _resized_cache(self, src: Framebuffer, scale: float, bg) -> Framebuffer:
        out = Framebuffer(W, H, bg, scale=scale)
        if src.w == out.w and src.h == out.h:
            out.px[:] = src.px
        else:
            # Bilinear upscale of the STATIC layer only (~30-150ms): dynamic props,
            # beams, HUD and text still rasterize natively at full pixel density.
            out.px[:] = self._resize_rgb(src.px, out.h, out.w)
        return out

    def rescale(self, scale: float) -> None:
        """Rescale static caches to *scale* synchronously (pure NumPy, no threads)."""
        scale = max(0.5, float(scale))
        if self.cache.scale != scale:
            self.cache = self._resized_cache(self.cache, scale, T.BG)
        if self.bp_cache is not None and self.bp_cache.scale != scale:
            self.bp_cache = self._resized_cache(self.bp_cache, scale, (10, 17, 38))

    # ------------------------------------------------------------------ helpers
    def left(self, u: float, v: float) -> tuple[float, float]:
        """Point on the left wall in portal-local coordinates (u along y, v up)."""
        return self.P.project(0.0, PORTAL_Y + u, PORTAL_Z + v)

    def right(self, x: float, z: float) -> tuple[float, float]:
        return self.P.project(x, 0.0, z)

    def floor(self, x: float, y: float, z: float = 0.02) -> tuple[float, float]:
        return self.P.project(x, y, z)

    def hex_wall(self, radius: float, rot: float = 0.0) -> list[tuple[float, float]]:
        base = [
            (radius * math.cos(math.radians(-90 + 60 * k)), radius * math.sin(math.radians(-90 + 60 * k)))
            for k in range(6)
        ]
        rot_pts = apply3_many(m3_rotate(rot), base)
        return [self.left(u, v) for u, v in rot_pts]

    def fill_wall_hex(self, fb: Framebuffer, radius: float, color, outline=None, width: int = 2,
                      rot: float = 0.0, alpha: float = 1.0, color2=None) -> list[tuple[float, float]]:
        pts = self.hex_wall(radius, rot)
        fb.polygon(pts, color, alpha=alpha, color2=color2)
        if outline is not None:
            fb.polygon_outline(pts, outline, width=width, closed=True, caps=False)
        return pts

    def wall_ring(self, fb: Framebuffer, r_px: int, color, width: int = 1, alpha: float = 1.0, rot: float = 0.0) -> None:
        pts: set[tuple[int, int]] = set()
        for k in range(max(1, width)):
            rr = int(round(r_px + k - (width - 1) / 2.0))
            if rr < 0:
                continue
            for px, py in midpoint_circle_points(0, 0, rr):
                dx, dy = rotate_point_2d(px, py, rot)
                sx, sy = self.left(dx / SCALE, dy / SCALE)
                pts.add((int(round(sx)), int(round(sy))))
        if alpha >= 0.999:
            for x, y in pts:
                fb.set_pixel(x, y, color)
        else:
            for x, y in pts:
                fb.blend_pixel(x, y, color, alpha)

    def floor_ring(self, fb: Framebuffer, cx: float, cy: float, r_px: int, color, width: int = 1,
                   alpha: float = 1.0, z: float = 0.03) -> None:
        pts: set[tuple[int, int]] = set()
        for k in range(max(1, width)):
            rr = int(round(r_px + k - (width - 1) / 2.0))
            if rr < 0:
                continue
            for px, py in midpoint_circle_points(0, 0, rr):
                sx, sy = self.P.project(cx + px / SCALE, cy + py / SCALE, z)
                pts.add((int(round(sx)), int(round(sy))))
        if alpha >= 0.999:
            for x, y in pts:
                fb.set_pixel(x, y, color)
        else:
            for x, y in pts:
                fb.blend_pixel(x, y, color, alpha)

    def _floor_diamond(self, cx: float, cy: float, r: float, z: float = 0.025) -> list[tuple[float, float]]:
        return [self.floor(cx + r, cy, z), self.floor(cx, cy + r, z), self.floor(cx - r, cy, z), self.floor(cx, cy - r, z)]

    def _object_faces(self) -> list[Face]:
        faces: list[Face] = []
        # ---- central fluted pillar ----
        faces += box_faces(3.35, 2.15, 0.0, 5.05, 3.85, 0.28, (224, 130, 108), top_color=(244, 184, 150))
        faces += box_faces(3.55, 2.35, 0.28, 4.85, 3.65, 0.62, (92, 56, 96), top_color=(120, 76, 112))
        faces += prism_faces(
            4.2, 3.0, 0.62, 3.95, 0.62, 8, (232, 138, 112), top_color=(118, 76, 112),
            phase=math.radians(22.5), side_colors=[(236, 146, 120), (208, 116, 108)],
        )
        faces += box_faces(3.4, 2.2, 3.95, 5.0, 3.8, 4.32, (92, 56, 96), top_color=(124, 80, 116))
        faces += box_faces(3.3, 2.1, 4.32, 5.1, 3.9, 4.55, (232, 140, 114), top_color=(248, 202, 166))

        # ---- core pedestal ----
        faces += box_faces(9.1, 2.5, 0.0, 11.3, 4.7, 0.28, (224, 130, 110), top_color=(244, 184, 150))
        faces += box_faces(9.45, 2.85, 0.28, 10.95, 4.35, 0.62, (96, 58, 98), top_color=(122, 78, 114))
        faces += box_faces(9.82, 3.22, 0.62, 10.58, 3.98, 2.05, (232, 142, 116), top_color=(232, 142, 116))
        faces += box_faces(9.78, 3.18, 1.18, 10.62, 4.02, 1.32, (48, 168, 190), top_color=(56, 190, 208))
        faces += box_faces(9.25, 2.65, 2.05, 11.15, 4.55, 2.32, (92, 56, 98), top_color=(250, 212, 172))

        # ---- light relay console ----
        faces += box_faces(1.25, 6.85, 0.0, 2.55, 8.15, 0.26, (96, 58, 98), top_color=(122, 78, 114))
        faces += box_faces(1.62, 7.22, 0.26, 2.18, 7.78, 1.55, (230, 138, 112), top_color=(230, 138, 112))
        faces += box_faces(1.42, 7.02, 1.55, 2.38, 7.98, 2.0, (92, 56, 98), top_color=(128, 84, 120))
        return faces

    def _sconce(self, fb: Framebuffer, ax: float, ay: float) -> None:
        """Wall lantern: ink bracket, brass cap, warm glass and a soft halo (static)."""
        lx, ly = ax, ay - 40
        fb.glow(lx, ly, 62, (255, 176, 92), 0.34, 5)
        fb.fill_circle(ax, ay, 5, T.PLUM_DARK)
        fb.circle(ax, ay, 5, T.INK, 2)
        fb.line(ax, ay, lx, ly + 14, T.INK, 4, caps=False)
        fb.line(ax, ay, lx, ly + 14, T.PLUM_DARK, 2, caps=False)
        glass = [(lx - 9, ly - 12), (lx + 9, ly - 12), (lx + 6, ly + 14), (lx - 6, ly + 14)]
        fb.polygon(glass, (255, 190, 104))
        fb.polygon([(lx - 6, ly - 10), (lx + 6, ly - 10), (lx + 4, ly + 12), (lx - 4, ly + 12)], (255, 232, 176))
        fb.polygon_outline(glass, T.INK, 2, closed=True, caps=False)
        cap = [(lx - 12, ly - 12), (lx + 12, ly - 12), (lx, ly - 22)]
        fb.polygon(cap, T.PLUM_DARK)
        fb.polygon_outline(cap, T.INK, 2, closed=True, caps=False)
        fb.fill_circle(lx, ly + 2, 4, (255, 248, 224))

    # ------------------------------------------------------------------ static halftone cache
    def _build_normal(self, fb: Framebuffer | None = None) -> None:
        fb = self.cache if fb is None else fb
        P = self.P
        fb.clear(T.BG)
        # deep-space backdrop outside the room
        fb.glow(640, 400, 560, (44, 32, 74), strength=0.35, steps=7)
        for (sx, sy, sr, col) in [
            (90, 120, 2, (94, 80, 128)), (180, 640, 2, (78, 68, 112)), (70, 430, 1, (70, 62, 104)),
            (1190, 110, 2, (86, 76, 124)), (1220, 600, 2, (80, 66, 110)), (1180, 690, 1, (70, 60, 100)),
            (1228, 360, 1, (90, 80, 130)), (44, 250, 1, (72, 64, 108)),
        ]:
            fb.fill_circle(sx, sy, sr, col, 0.8)

        # ---------------- floor ----------------
        floor = [P.project(0, 0), P.project(ROOM_W, 0), P.project(ROOM_W, ROOM_D), P.project(0, ROOM_D)]
        fb.polygon(floor, (236, 162, 126), color2=(200, 98, 92))
        # subtle isometric checker + plank seams
        for ix in range(int(ROOM_W)):
            for iy in range(int(ROOM_D)):
                if (ix + iy) % 2 == 0:
                    tile = [self.floor(ix, iy, 0.005), self.floor(ix + 1, iy, 0.005),
                            self.floor(ix + 1, iy + 1, 0.005), self.floor(ix, iy + 1, 0.005)]
                    fb.polygon(tile, (255, 226, 190), alpha=0.055)
        for ix in range(1, int(ROOM_W)):
            a, b = self.floor(ix, 0, 0.006), self.floor(ix, ROOM_D, 0.006)
            fb.line(a[0], a[1], b[0], b[1], (158, 76, 84), 1, alpha=0.28, caps=False)
        for iy in (2.5, 5.0, 7.5):
            a, b = self.floor(0, iy, 0.006), self.floor(ROOM_W, iy, 0.006)
            fb.line(a[0], a[1], b[0], b[1], (158, 76, 84), 1, alpha=0.16, caps=False)

        # inlaid floor sigil (three stacked diamonds + concentric midpoint rings)
        cx, cy = 5.2, 5.3
        for r, col, w in ((3.6, (250, 218, 180), 3), (2.86, (212, 116, 96), 2), (2.14, (242, 188, 148), 2)):
            pts = self._floor_diamond(cx, cy, r)
            fb.polygon(pts, col)
            fb.polygon_outline(pts, T.INK, width=w, closed=True, caps=False)
        for r_px, col, w in ((66, (112, 60, 92), 3), (52, (112, 60, 92), 2), (22, (112, 60, 92), 2)):
            self.floor_ring(fb, cx, cy, r_px, col, width=w, z=0.04)
        for k in range(8):
            ang = math.radians(45 * k)
            x0, y0 = cx + 54 / SCALE * math.cos(ang), cy + 54 / SCALE * math.sin(ang)
            x1, y1 = cx + 64 / SCALE * math.cos(ang), cy + 64 / SCALE * math.sin(ang)
            a, b = self.floor(x0, y0, 0.04), self.floor(x1, y1, 0.04)
            fb.line(a[0], a[1], b[0], b[1], (112, 60, 92), 2, caps=False)
        # small teal corner studs of the outer diamond
        for wx, wy in ((cx + 3.16, cy), (cx - 3.16, cy), (cx, cy + 3.16), (cx, cy - 3.16)):
            sx, sy = self.floor(wx, wy, 0.04)
            fb.fill_circle(sx, sy, 6, T.CYAN_DIM)
            fb.circle(sx, sy, 6, T.INK, 2)

        # light pools on the floor: cool starlight spill from the window, cyan halo before the portal
        spill = [self.floor(5.1, 2.55, 0.013), self.floor(8.5, 3.55, 0.013),
                 self.floor(8.1, 4.9, 0.013), self.floor(4.7, 3.9, 0.013)]
        fb.polygon(spill, (176, 214, 255), alpha=0.075)
        pool = [self.floor(1.75 + 1.55 * math.cos(math.radians(a)), 4.6 + 1.35 * math.sin(math.radians(a)), 0.013)
                for a in range(0, 360, 20)]
        fb.polygon(pool, (70, 190, 208), alpha=0.11)
        pool2 = [self.floor(1.75 + 0.95 * math.cos(math.radians(a)), 4.6 + 0.8 * math.sin(math.radians(a)), 0.013)
                 for a in range(0, 360, 20)]
        fb.polygon(pool2, (120, 230, 236), alpha=0.09)

        # soft shadows under the props
        for sh in (
            [(8.85, 2.25), (11.55, 2.25), (11.55, 4.95), (8.85, 4.95)],
            [(3.05, 1.85), (5.35, 1.85), (5.35, 4.15), (3.05, 4.15)],
            [(0.95, 6.55), (2.85, 6.55), (2.85, 8.45), (0.95, 8.45)],
        ):
            pts = [self.floor(x, y, 0.012) for x, y in sh]
            fb.polygon(pts, (88, 42, 68), alpha=0.26)

        # conduit grooves
        for path in (CONDUIT_CORE, CONDUIT_RELAY, CONDUIT_PILLAR):
            sp = [P.project3(p) for p in path]
            fb.polyline(sp, (112, 56, 78), width=8, alpha=0.55, caps=True)
            fb.polyline(sp, (74, 38, 68), width=3, alpha=0.8, caps=True)
            for x, y in (sp[1], sp[2], sp[3]):
                fb.fill_circle(x, y, 7, (88, 44, 72))
                fb.fill_circle(x, y, 3, (58, 32, 62))

        # red-gold aisle runner from the jump gate to the central sigil (floor-space anchors)
        rx0, rx1, ry0, ry1 = 0.10, 2.30, 4.18, 5.02
        runner = [self.floor(rx0, ry0, 0.030), self.floor(rx1, ry0, 0.030),
                  self.floor(rx1, ry1, 0.030), self.floor(rx0, ry1, 0.030)]
        fb.polygon(runner, (98, 42, 48), alpha=0.94)
        inner = [self.floor(rx0 + 0.06, ry0 + 0.11, 0.031), self.floor(rx1 - 0.06, ry0 + 0.11, 0.031),
                 self.floor(rx1 - 0.06, ry1 - 0.11, 0.031), self.floor(rx0 + 0.06, ry1 - 0.11, 0.031)]
        fb.polygon(inner, (128, 54, 56), alpha=0.55)
        for y_edge in (ry0 + 0.035, ry1 - 0.035):
            a, b = self.floor(rx0, y_edge, 0.033), self.floor(rx1, y_edge, 0.033)
            fb.line(a[0], a[1], b[0], b[1], T.AMBER, 2, alpha=0.92, caps=False)
        for xk in (0.30, 0.46):          # platform safety lines before the gate
            a, b = self.floor(xk, ry0 + 0.06, 0.034), self.floor(xk, ry1 - 0.06, 0.034)
            fb.line(a[0], a[1], b[0], b[1], T.AMBER, 2, alpha=0.78, caps=False)

        # ---------------- walls ----------------
        left_wall = [P.project(0, 0, 0), P.project(0, ROOM_D, 0), P.project(0, ROOM_D, ROOM_H), P.project(0, 0, ROOM_H)]
        right_wall = [P.project(0, 0, 0), P.project(ROOM_W, 0, 0), P.project(ROOM_W, 0, ROOM_H), P.project(0, 0, ROOM_H)]
        fb.polygon(left_wall, (247, 190, 156), color2=(224, 138, 118))
        fb.polygon(right_wall, (202, 122, 122), color2=(156, 86, 108))

        # wainscot (dado) band + chair rail with a highlight edge on both walls
        lband = [P.project(0, 0, 0.34), P.project(0, ROOM_D, 0.34), P.project(0, ROOM_D, 1.42), P.project(0, 0, 1.42)]
        fb.polygon(lband, (150, 82, 98), alpha=0.20)
        a, b = P.project(0, 0, 1.42), P.project(0, ROOM_D, 1.42)
        fb.line(a[0], a[1], b[0], b[1], (96, 54, 86), 3, alpha=0.75, caps=False)
        fb.line(a[0], a[1] + 3, b[0], b[1] + 3, (255, 224, 190), 1, alpha=0.22, caps=False)
        rband = [P.project(0, 0, 0.34), P.project(ROOM_W, 0, 0.34), P.project(ROOM_W, 0, 1.42), P.project(0, 0, 1.42)]
        fb.polygon(rband, (104, 58, 88), alpha=0.24)
        a, b = P.project(0, 0, 1.42), P.project(ROOM_W, 0, 1.42)
        fb.line(a[0], a[1], b[0], b[1], (66, 38, 72), 3, alpha=0.75, caps=False)
        fb.line(a[0], a[1] + 3, b[0], b[1] + 3, (255, 214, 196), 1, alpha=0.20, caps=False)

        # plaster grain: deterministic speckles so the big walls are not flat fills
        rng = random.Random(20261224)
        for _ in range(170):
            sx, sy = P.project(0, rng.uniform(0.4, ROOM_D - 0.3), rng.uniform(1.5, ROOM_H - 0.4))
            light = rng.random() < 0.5
            fb.fill_rect(int(sx), int(sy), rng.choice((1, 1, 2)), 1,
                         (255, 232, 206) if light else (160, 88, 104), rng.uniform(0.06, 0.16))
        for _ in range(190):
            sx, sy = P.project(rng.uniform(0.2, ROOM_W - 0.2), 0, rng.uniform(1.5, ROOM_H - 0.4))
            light = rng.random() < 0.5
            fb.fill_rect(int(sx), int(sy), rng.choice((1, 1, 2)), 1,
                         (255, 214, 196) if light else (104, 54, 84), rng.uniform(0.06, 0.15))

        # soft shade hanging under the cornice
        for a, b, c, d in (
            (P.project(0, 0, ROOM_H - 0.32), P.project(0, ROOM_D, ROOM_H - 0.32), P.project(0, ROOM_D, ROOM_H - 1.05), P.project(0, 0, ROOM_H - 1.05)),
            (P.project(0, 0, ROOM_H - 0.32), P.project(ROOM_W, 0, ROOM_H - 0.32), P.project(ROOM_W, 0, ROOM_H - 1.05), P.project(0, 0, ROOM_H - 1.05)),
        ):
            fb.polygon([a, b, c, d], (60, 32, 72), alpha=0.15)

        # left wall panel seams + wainscot line
        for yy in (0.9, 1.8, 2.7, 3.6, 4.5, 5.4, 6.3, 7.2, 8.1, 9.1):
            a, b = P.project(0, yy, 0.32), P.project(0, yy, ROOM_H - 0.32)
            fb.line(a[0], a[1], b[0], b[1], (188, 106, 108), 1, alpha=0.28, caps=False)
        for xx in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0):
            a, b = P.project(xx, 0, 0.32), P.project(xx, 0, ROOM_H - 0.32)
            fb.line(a[0], a[1], b[0], b[1], (136, 74, 104), 1, alpha=0.25, caps=False)
        for wall_pts, col in ((left_wall, (190, 108, 108)), (right_wall, (136, 74, 104))):
            a = (wall_pts[0][0] + (wall_pts[3][0] - wall_pts[0][0]) * 0.18, wall_pts[0][1] + (wall_pts[3][1] - wall_pts[0][1]) * 0.18)
            b = (wall_pts[1][0] + (wall_pts[2][0] - wall_pts[1][0]) * 0.18, wall_pts[1][1] + (wall_pts[2][1] - wall_pts[1][1]) * 0.18)
            fb.line(a[0], a[1], b[0], b[1], col, 2, alpha=0.5, caps=False)

        # cool starlight shaft from the right-wall window, clipped to the room silhouette
        x0, x1, z0, z1 = WINDOW
        shaft = self.shaft
        fb.polygon(shaft, (176, 214, 255), alpha=0.075)
        fb.line(shaft[0][0], shaft[0][1], shaft[3][0], shaft[3][1], (196, 224, 255), 1, alpha=0.18, caps=False)
        fb.line(shaft[1][0], shaft[1][1], shaft[2][0], shaft[2][1], (196, 224, 255), 1, alpha=0.18, caps=False)

        # baseboards + cornices
        lb = [P.project(0, 0, 0), P.project(0, ROOM_D, 0), P.project(0, ROOM_D, 0.34), P.project(0, 0, 0.34)]
        rb = [P.project(0, 0, 0), P.project(ROOM_W, 0, 0), P.project(ROOM_W, 0, 0.34), P.project(0, 0, 0.34)]
        fb.polygon(lb, (74, 44, 80)); fb.polygon_outline(lb, T.INK, 2, closed=True, caps=False)
        fb.polygon(rb, (60, 38, 72)); fb.polygon_outline(rb, T.INK, 2, closed=True, caps=False)
        lc = [P.project(0, 0, ROOM_H - 0.32), P.project(0, ROOM_D, ROOM_H - 0.32), P.project(0, ROOM_D, ROOM_H), P.project(0, 0, ROOM_H)]
        rc = [P.project(0, 0, ROOM_H - 0.32), P.project(ROOM_W, 0, ROOM_H - 0.32), P.project(ROOM_W, 0, ROOM_H), P.project(0, 0, ROOM_H)]
        fb.polygon(lc, (98, 60, 98)); fb.polygon_outline(lc, T.INK, 2, closed=True, caps=False)
        fb.polygon(rc, (78, 48, 88)); fb.polygon_outline(rc, T.INK, 2, closed=True, caps=False)

        # room silhouettes
        for wall_pts in (left_wall, right_wall):
            fb.polygon_outline(wall_pts, T.INK, width=3, closed=True, caps=False)
        fb.line(P.project(0, 0, 0)[0], P.project(0, 0, 0)[1], P.project(0, 0, ROOM_H)[0], P.project(0, 0, ROOM_H)[1], T.INK, 4, caps=False)
        fb.line(P.project(0, 0, 0)[0], P.project(0, 0, 0)[1], P.project(0, ROOM_D, 0)[0], P.project(0, ROOM_D, 0)[1], T.INK, 3, caps=False)
        fb.line(P.project(0, 0, 0)[0], P.project(0, 0, 0)[1], P.project(ROOM_W, 0, 0)[0], P.project(ROOM_W, 0, 0)[1], T.INK, 3, caps=False)

        # ---------------- right wall: window ----------------
        fx0, fz0, fx1, fz1 = x0 - 0.24, z0 - 0.24, x1 + 0.24, z1 + 0.24
        frame = [self.right(fx0, fz0), self.right(fx1, fz0), self.right(fx1, fz1), self.right(fx0, fz1)]
        fb.polygon(frame, T.PLUM_DARK); fb.polygon_outline(frame, T.INK, 3, closed=True, caps=False)
        inner = [self.right(x0, z0), self.right(x1, z0), self.right(x1, z1), self.right(x0, z1)]
        # star-sea window: deep indigo above, violet-blue below, drifting star trails
        fb.polygon(inner, (12, 13, 46), color2=(58, 42, 112))
        rs = random.Random(7)
        for _ in range(44):
            sx, sy = self.right(x0 + (x1 - x0) * rs.uniform(0.02, 0.98), z0 + (z1 - z0) * rs.uniform(0.03, 0.97))
            fb.fill_circle(sx, sy, 1 if rs.random() < 0.78 else 2, (255, 244, 224), rs.uniform(0.45, 0.95))
        # curved star trails sweeping up-right across the glass (cyan / cream / pale blue)
        for k, (col, base, rise, bend, alpha) in enumerate((
                ((120, 232, 240), 0.30, 0.22, 0.26, 0.40),
                ((255, 236, 200), 0.46, 0.24, 0.22, 0.34),
                ((150, 200, 255), 0.16, 0.16, 0.24, 0.28))):
            pts = []
            for i in range(13):
                u = i / 12.0
                wx = x0 + (x1 - x0) * (0.03 + 0.94 * u)
                wz = z0 + (z1 - z0) * (base + rise * u + bend * u * u + 0.03 * math.sin(u * 6.0 + k))
                pts.append(self.right(wx, wz))
            fb.polyline(pts, col, 2, alpha=alpha, caps=True)
        # ringed planet near the upper-left corner of the window
        px_, py_ = self.right(x0 + (x1 - x0) * 0.20, z0 + (z1 - z0) * 0.78)
        fb.glow(px_, py_, 24, (120, 170, 240), 0.26, 3)
        fb.fill_circle(px_, py_, 10, (86, 104, 190))
        fb.fill_circle(px_ - 3, py_ - 3, 5, (156, 182, 238), 0.9)
        fb.ellipse(px_, py_, 17, 5, (224, 220, 255), 2, alpha=0.55)
        fb.polygon_outline(inner, T.INK, 2, closed=True, caps=False)
        fb.polygon_outline([self.right(x0 + 0.05, z0 + 0.05), self.right(x1 - 0.05, z0 + 0.05),
                            self.right(x1 - 0.05, z1 - 0.05), self.right(x0 + 0.05, z1 - 0.05)],
                           T.CREAM_LIGHT, 1, closed=True, caps=False, alpha=0.32)
        # mullions (drawn as thick projected strokes)
        mx, mz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
        a, b = self.right(mx, z0), self.right(mx, z1)
        fb.line(a[0], a[1], b[0], b[1], T.PLUM_DARK, 6, caps=False)
        fb.line(a[0], a[1], b[0], b[1], T.INK, 2, caps=False)
        a, b = self.right(x0, mz), self.right(x1, mz)
        fb.line(a[0], a[1], b[0], b[1], T.PLUM_DARK, 6, caps=False)
        fb.line(a[0], a[1], b[0], b[1], T.INK, 2, caps=False)
        # sill
        sill = [self.right(fx0 - 0.16, fz0 - 0.16), self.right(fx1 + 0.16, fz0 - 0.16), self.right(fx1 + 0.16, fz0), self.right(fx0 - 0.16, fz0)]
        fb.polygon(sill, T.CREAM_DEEP); fb.polygon_outline(sill, T.INK, 2, closed=True, caps=False)

        # hanging rune banner on the right wall near the corner
        bx0, bx1, bz0, bz1 = 1.18, 2.08, 3.25, 5.5
        banner = [self.right(bx0, bz0), self.right(bx1, bz0), self.right(bx1, bz1), self.right(bx0, bz1)]
        fb.polygon(banner, T.PLUM_DARK); fb.polygon_outline(banner, T.INK, 3, closed=True, caps=False)
        inset = [self.right(bx0 + 0.1, bz0 + 0.12), self.right(bx1 - 0.1, bz0 + 0.12), self.right(bx1 - 0.1, bz1 - 0.12), self.right(bx0 + 0.1, bz1 - 0.12)]
        fb.polygon(inset, (44, 30, 64)); fb.polygon_outline(inset, (108, 72, 118), 1, closed=True, caps=False)
        for k, col in enumerate((T.CYAN, T.AMBER, T.CREAM)):
            sx, sy = self.right((bx0 + bx1) / 2, bz1 - 0.55 - k * 0.7)
            r = 15
            fb.polygon([(sx, sy - r), (sx + r * 0.8, sy), (sx, sy + r), (sx - r * 0.8, sy)], col)
            fb.polygon_outline([(sx, sy - r), (sx + r * 0.8, sy), (sx, sy + r), (sx - r * 0.8, sy)], T.INK, 2, closed=True, caps=False)
        # little connecting thread between runes
        for k in range(2):
            a = self.right((bx0 + bx1) / 2, bz1 - 0.55 - k * 0.7 - 0.25)
            b = self.right((bx0 + bx1) / 2, bz1 - 0.55 - (k + 1) * 0.7 + 0.25)
            fb.line(a[0], a[1], b[0], b[1], (120, 86, 128), 2, caps=False)

        # wall lanterns: two on each wall, framing the window and the portal
        for ax_, ay_ in self.sconce_pts:
            self._sconce(fb, ax_, ay_)

        # ---------------- left wall: portal ----------------
        self.fill_wall_hex(fb, 2.72, T.PLUM_DARK, outline=T.INK, width=4)
        self.fill_wall_hex(fb, 2.42, T.CYAN, outline=T.INK, width=2)
        self.fill_wall_hex(fb, 2.18, T.PLUM_DARK, outline=T.INK, width=2)
        self.fill_wall_hex(fb, 2.06, T.TEAL_DEEP, outline=T.INK, width=3)
        # bolts on the six outer vertices
        for k in range(6):
            ang = math.radians(-90 + 60 * k)
            sx, sy = self.left(2.72 * math.cos(ang), 2.72 * math.sin(ang))
            fb.fill_circle(sx, sy, 6, T.CREAM_LIGHT)
            fb.circle(sx, sy, 6, T.INK, 2)
            fb.fill_circle(sx, sy, 2, T.CYAN_DIM)
        # dormant static rings (dynamic pass redraws the interior)
        for rr, w, col in ((1.78, 2, (32, 108, 130)), (1.48, 2, (28, 94, 118)), (1.16, 3, (38, 130, 150))):
            fb.polygon_outline(self.hex_wall(rr), col, width=w, closed=True, caps=False)
        # little cyan diodes around the frame
        for k in range(6):
            ang = math.radians(-60 + 60 * k)
            sx, sy = self.left(2.30 * math.cos(ang), 2.30 * math.sin(ang))
            fb.fill_circle(sx, sy, 3, T.CYAN_BRIGHT)
        # short wall conduit from plate to floor
        a, b = self.left(0, -2.74), P.project(0, PORTAL_Y, 0.34)
        fb.line(a[0], a[1], b[0], b[1], T.PLUM_DARK, 7, caps=False)
        fb.line(a[0], a[1], b[0], b[1], T.INK, 2, caps=False)

        # ---------------- 3D props (painter's algorithm) ----------------
        faces = self._object_faces()
        draw_faces(fb, faces, P, outline=T.INK, outline_width=2, cull=True, sort=True)
        # static details: pedestal top shadow + relay socket
        px, py = P.project(CORE_XY[0], CORE_XY[1], 2.325)
        fb.fill_rect(int(px - 26), int(py - 5), 52, 9, (126, 78, 96), alpha=0.35)
        rx, ry = P.project(RELAY_XY[0], RELAY_XY[1], 2.0)
        fb.fill_circle(rx, ry, 13, (44, 30, 62))
        fb.circle(rx, ry, 13, T.INK, 2)
        # cinematic colour grade: darkened corners keep the eye on the warm chamber
        fb.vignette(0.40, (12, 8, 28))

    # ------------------------------------------------------------------ static blueprint cache
    def _build_blueprint(self, fb: Framebuffer | None = None) -> None:
        fb = self.bp_cache if fb is None else fb
        P = self.P
        fb.clear((10, 17, 38))
        # blueprint grid
        for x in range(0, W + 1, 32):
            major = (x % 160 == 0)
            fb.line(x, 0, x, H, (32, 64, 104) if major else (19, 38, 70), 1, caps=False)
        for y in range(0, H + 1, 32):
            major = (y % 160 == 0)
            fb.line(0, y, W, y, (32, 64, 104) if major else (19, 38, 70), 1, caps=False)
        # crop marks in the corners
        for cx, cy, sx, sy in ((24, 24, 1, 1), (W - 24, 24, -1, 1), (24, H - 24, 1, -1), (W - 24, H - 24, -1, -1)):
            fb.line(cx, cy, cx + 26 * sx, cy, T.CYAN_DIM, 2, caps=False)
            fb.line(cx, cy, cx, cy + 26 * sy, T.CYAN_DIM, 2, caps=False)

        dim = (42, 104, 148)
        mid = (72, 170, 208)
        bright = (104, 232, 244)
        cream = (255, 220, 176)

        # floor outline, checker + seams, inlay
        floor = [P.project(0, 0), P.project(ROOM_W, 0), P.project(ROOM_W, ROOM_D), P.project(0, ROOM_D)]
        fb.polygon_outline(floor, mid, 2, closed=True, caps=False)
        for ix in range(0, int(ROOM_W) + 1, 2):
            for iy in range(0, int(ROOM_D) + 1, 2):
                tile = [self.floor(ix, iy, 0.005), self.floor(ix + 1, iy, 0.005),
                        self.floor(ix + 1, iy + 1, 0.005), self.floor(ix, iy + 1, 0.005)]
                fb.polygon_outline(tile, (24, 52, 88), 1, closed=True, caps=False)
        for ix in range(1, int(ROOM_W)):
            a, b = self.floor(ix, 0, 0.006), self.floor(ix, ROOM_D, 0.006)
            fb.line(a[0], a[1], b[0], b[1], dim, 1, alpha=0.65, caps=False)
        cx, cy = 5.2, 5.3
        for r, w in ((3.6, 2), (2.86, 1), (2.14, 1)):
            fb.polygon_outline(self._floor_diamond(cx, cy, r), cream, w, closed=True, caps=False)
        for r_px, w in ((66, 2), (52, 1), (22, 1)):
            self.floor_ring(fb, cx, cy, r_px, mid, width=w, z=0.04)
        # conduits
        for path in (CONDUIT_CORE, CONDUIT_RELAY, CONDUIT_PILLAR):
            sp = [P.project3(p) for p in path]
            fb.polyline(sp, dim, 2, alpha=0.9, caps=False)
            for x, y in (sp[1], sp[2], sp[3]):
                fb.circle(x, y, 5, dim, 1)

        # aisle runner outline + platform safety lines
        rx0, rx1, ry0, ry1 = 0.10, 2.30, 4.18, 5.02
        runner = [self.floor(rx0, ry0, 0.030), self.floor(rx1, ry0, 0.030),
                  self.floor(rx1, ry1, 0.030), self.floor(rx0, ry1, 0.030)]
        fb.polygon_outline(runner, cream, 1, closed=True, caps=False)
        for xk in (0.30, 0.46):
            a, b = self.floor(xk, ry0 + 0.06, 0.032), self.floor(xk, ry1 - 0.06, 0.032)
            fb.line(a[0], a[1], b[0], b[1], cream, 1, alpha=0.7, caps=False)

        # walls
        left_wall = [P.project(0, 0, 0), P.project(0, ROOM_D, 0), P.project(0, ROOM_D, ROOM_H), P.project(0, 0, ROOM_H)]
        right_wall = [P.project(0, 0, 0), P.project(ROOM_W, 0, 0), P.project(ROOM_W, 0, ROOM_H), P.project(0, 0, ROOM_H)]
        fb.polygon_outline(left_wall, mid, 2, closed=True, caps=False)
        fb.polygon_outline(right_wall, mid, 2, closed=True, caps=False)
        for z in (0.34, ROOM_H - 0.32):
            a, b = P.project(0, ROOM_D, z), P.project(0, 0, z)
            fb.line(a[0], a[1], b[0], b[1], dim, 1, caps=False)
            a, b = P.project(0, 0, z), P.project(ROOM_W, 0, z)
            fb.line(a[0], a[1], b[0], b[1], dim, 1, caps=False)
        for yy in (0.9, 1.8, 2.7, 3.6, 4.5, 5.4, 6.3, 7.2, 8.1, 9.1):
            a, b = P.project(0, yy, 0.34), P.project(0, yy, ROOM_H - 0.32)
            fb.line(a[0], a[1], b[0], b[1], dim, 1, alpha=0.55, caps=False)
        for xx in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0):
            a, b = P.project(xx, 0, 0.34), P.project(xx, 0, ROOM_H - 0.32)
            fb.line(a[0], a[1], b[0], b[1], dim, 1, alpha=0.55, caps=False)

        # window wireframe + shaft outline
        x0, x1, z0, z1 = WINDOW
        for inset, col, w in ((0.24, cream, 2), (0.0, mid, 1)):
            pts = [self.right(x0 - inset, z0 - inset), self.right(x1 + inset, z0 - inset),
                   self.right(x1 + inset, z1 + inset), self.right(x0 - inset, z1 + inset)]
            fb.polygon_outline(pts, col, w, closed=True, caps=False)
        mx, mz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
        a, b = self.right(mx, z0), self.right(mx, z1); fb.line(a[0], a[1], b[0], b[1], mid, 1, caps=False)
        a, b = self.right(x0, mz), self.right(x1, mz); fb.line(a[0], a[1], b[0], b[1], mid, 1, caps=False)
        shaft = [P.project(x0, 0, z0), P.project(x1, 0, z0), self.floor(x1 - 2.2, 4.4, 0.02), self.floor(x0 - 1.9, 3.5, 0.02)]
        fb.polygon_outline(shaft, dim, 1, closed=True, caps=False)
        # banner
        bx0, bx1, bz0, bz1 = 1.18, 2.08, 3.25, 5.5
        banner = [self.right(bx0, bz0), self.right(bx1, bz0), self.right(bx1, bz1), self.right(bx0, bz1)]
        fb.polygon_outline(banner, cream, 2, closed=True, caps=False)
        for k in range(3):
            sx, sy = self.right((bx0 + bx1) / 2, bz1 - 0.55 - k * 0.7)
            r = 12
            fb.polygon_outline([(sx, sy - r), (sx + r * 0.8, sy), (sx, sy + r), (sx - r * 0.8, sy)], bright, 1, closed=True, caps=False)

        # portal wireframe
        for rr, col, w in ((2.72, bright, 2), (2.42, mid, 2), (2.18, bright, 1), (2.06, bright, 2),
                           (1.78, dim, 1), (1.48, dim, 1), (1.16, mid, 2)):
            fb.polygon_outline(self.hex_wall(rr), col, w, closed=True, caps=False)
        for k in range(6):
            ang = math.radians(-90 + 60 * k)
            sx, sy = self.left(2.72 * math.cos(ang), 2.72 * math.sin(ang))
            fb.circle(sx, sy, 6, bright, 2)
            fb.fill_circle(sx, sy, 2, cream)
        for k in range(6):
            ang = math.radians(-90 + 60 * k)
            sx, sy = self.left(2.30 * math.cos(ang), 2.30 * math.sin(ang))
            fb.fill_circle(sx, sy, 3, bright)

        # props as wireframe meshes
        faces = self._object_faces()
        draw_faces(fb, faces, P, wire=True, wire_color=(86, 210, 236), wire_width=1,
                   vertex_color=T.CREAM_LIGHT, dot_radius=2)
        fb.vignette(0.38, (4, 8, 20))

    # ------------------------------------------------------------------ dynamic passes
    def _draw_conduits(self, fb: Framebuffer, game, wire: bool, t: float) -> None:
        P = self.P
        for key, path, phase in (("core", CONDUIT_CORE, 0.0), ("relay", CONDUIT_RELAY, 0.37),
                                 ("pillar", CONDUIT_PILLAR, 0.71)):
            if not game.seals.get(key):
                continue
            sp = [P.project3(p) for p in path]
            if wire:
                fb.polyline(sp, T.CYAN, 2, caps=False)
                for x, y in sp:
                    fb.fill_circle(x, y, 3, T.CREAM_LIGHT)
                continue
            fb.polyline(sp, (24, 104, 128), 8, caps=True)
            fb.polyline(sp, (42, 168, 188), 4, caps=True)
            fb.polyline(sp, T.CYAN_BRIGHT, 2, caps=True)
            # moving energy pulse along the path
            segs = [math.hypot(sp[i + 1][0] - sp[i][0], sp[i + 1][1] - sp[i][1]) for i in range(len(sp) - 1)]
            total = sum(segs)
            if total > 1:
                dist = ((t * 0.22 + phase) % 1.0) * total
                for i, sl in enumerate(segs):
                    if dist <= sl:
                        f = dist / sl
                        px = sp[i][0] + (sp[i + 1][0] - sp[i][0]) * f
                        py = sp[i][1] + (sp[i + 1][1] - sp[i][1]) * f
                        fb.glow(px, py, 18, T.CYAN, 0.45, 3)
                        fb.fill_circle(px, py, 4, T.CYAN_BRIGHT)
                        fb.fill_circle(px, py, 2, T.WHITE)
                        break
                    dist -= sl
            for x, y in sp[1:-1]:
                fb.fill_circle(x, y, 6, T.CYAN)
                fb.fill_circle(x, y, 3, T.WHITE)

    def _draw_portal(self, fb: Framebuffer, game, wire: bool, t: float) -> None:
        P = self.P
        cx, cy = P.project(0, PORTAL_Y, PORTAL_Z)
        open_t = float(game.portal_open)
        pulse = 0.5 + 0.5 * math.sin(t * 3.2)
        hover = (game.hover == "portal" and game.state == "playing")
        safe = (64.0, 64.0, 1216.0, 748.0)

        if not wire:
            if open_t > 0.01:
                fb.glow(cx, cy, 150 + 14 * math.sin(t * 2.4), T.CYAN, strength=0.30 * open_t + 0.04, steps=6)
                # rotating light rays, clipped by Liang-Barsky to the safe viewport
                for k in range(10):
                    ang = math.radians(t * 26.0 + k * 36.0)
                    r0, r1 = 2.44 * SCALE, (3.15 + 0.22 * math.sin(t * 2 + k)) * SCALE
                    a = self.left(r0 * math.cos(ang) / SCALE, r0 * math.sin(ang) / SCALE)
                    b = self.left(r1 * math.cos(ang) / SCALE, r1 * math.sin(ang) / SCALE)
                    clipped = clip_line_liang_barsky(a[0], a[1], b[0], b[1], *safe)
                    if clipped:
                        fb.line(clipped[0], clipped[1], clipped[2], clipped[3], T.CYAN, 2, alpha=0.38 * open_t, caps=False)
            elif hover:
                fb.glow(cx, cy, 112, T.CYAN, 0.13, 4)

            self.fill_wall_hex(fb, 2.06, lerp_color(T.TEAL_DEEP, (18, 102, 132), open_t), outline=T.INK, width=3)

            if open_t <= 0.01:
                # dormant state: concentric hex rings + counter-rotating diamonds
                for rr, w, col in ((1.78, 2, (34, 116, 138)), (1.48, 2, (28, 96, 120)), (1.16, 3, (42, 140, 160))):
                    fb.polygon_outline(self.hex_wall(rr), col, width=w, closed=True, caps=False)
                for radius_px, rot, col, w in ((1.26 * SCALE, t * 22.0, (48, 164, 184), 3), (0.95 * SCALE, -t * 15.0, (36, 122, 144), 2)):
                    pts = [rotate_point_2d(0, -radius_px, rot), rotate_point_2d(radius_px, 0, rot),
                           rotate_point_2d(0, radius_px, rot), rotate_point_2d(-radius_px, 0, rot)]
                    fb.polygon_outline([self.left(x / SCALE, y / SCALE) for x, y in pts], col, width=w, closed=True, caps=False)
                self.wall_ring(fb, 0.56 * SCALE, (40, 138, 160), width=2, rot=0)
                self.wall_ring(fb, 0.36 * SCALE, (64, 190, 204), width=3, rot=0)
                cxs, cys = self.left(0, 0)
                fb.fill_circle(cxs, cys, 5 + 2 * pulse, T.CYAN)
                fb.fill_circle(cxs, cys, 2, T.WHITE)
                for k in range(6):
                    ang = math.radians(-90 + 60 * k)
                    sx, sy = self.left(1.78 * math.cos(ang), 1.78 * math.sin(ang))
                    fb.fill_circle(sx, sy, 3, (64, 170, 186))
            else:
                # awake state: concentric hex gradient, rotating rings, particles
                steps = 11
                for i in range(steps):
                    f = i / (steps - 1)
                    rr = 2.0 * (1.0 - f * 0.92)
                    if f < 0.58:
                        col = lerp_color((18, 98, 136), (38, 214, 226), f / 0.58)
                    else:
                        col = lerp_color((38, 214, 226), (226, 255, 250), (f - 0.58) / 0.42)
                    # pulse brightness slightly
                    col = tuple(min(255, int(v * (0.9 + 0.1 * open_t + 0.04 * pulse))) for v in col)
                    self.fill_wall_hex(fb, rr, col)
                for rr, rot, col, w in (
                    (1.82, t * 32.0, (176, 255, 250), 3), (1.54, -t * 44.0, (72, 232, 238), 2),
                    (1.22, t * 58.0, (210, 255, 252), 3),
                ):
                    fb.polygon_outline(self.hex_wall(rr, rot), col, width=w, closed=True, caps=False)
                for radius_px, rot, col, w in ((1.40 * SCALE, -t * 50.0, T.CYAN_BRIGHT, 2), (1.0 * SCALE, t * 66.0, T.WHITE, 2)):
                    pts = [rotate_point_2d(0, -radius_px, rot), rotate_point_2d(radius_px, 0, rot),
                           rotate_point_2d(0, radius_px, rot), rotate_point_2d(-radius_px, 0, rot)]
                    fb.polygon_outline([self.left(x / SCALE, y / SCALE) for x, y in pts], col, width=w, closed=True, caps=False)
                # spiralling sparks (perspective is handled by the wall mapping)
                for k in range(18):
                    phase = k * 0.6180339
                    f = (t * 0.33 + phase) % 1.0
                    radius_px = (0.28 + 1.55 * f) * SCALE
                    ang = phase * 6.283 + t * (1.2 + 1.1 * f)
                    sx, sy = self.left(radius_px * math.cos(ang) / SCALE, radius_px * math.sin(ang) / SCALE)
                    col = lerp_color(T.CYAN_BRIGHT, T.WHITE, f)
                    fb.fill_circle(sx, sy, 2 + int(2.5 * f), col, 0.85 * open_t)
                    if k % 4 == 0:
                        fb.glow(sx, sy, 10, T.CYAN, 0.35, 2)
                cxs, cys = self.left(0, 0)
                fb.glow(cxs, cys, 46, T.CYAN_BRIGHT, 0.55, 4)
                fb.fill_circle(cxs, cys, 13 + 3 * pulse, T.WHITE)
                fb.fill_circle(cxs, cys, 7, T.CYAN_BRIGHT)

            if hover:
                col = T.AMBER if open_t > 0.95 else T.CYAN_BRIGHT
                fb.polygon_outline(self.hex_wall(2.12 + 0.03 * pulse), col, width=3, closed=True, caps=False)
        else:
            # blueprint portal: animated wireframe only
            if open_t > 0.01:
                for k in range(8):
                    ang = math.radians(t * 24.0 + k * 45.0)
                    a = self.left(2.44 * math.cos(ang), 2.44 * math.sin(ang))
                    b = self.left(3.3 * math.cos(ang), 3.3 * math.sin(ang))
                    clipped = clip_line_liang_barsky(a[0], a[1], b[0], b[1], *safe)
                    if clipped:
                        fb.line(clipped[0], clipped[1], clipped[2], clipped[3], T.CYAN, 1, alpha=0.55, caps=False)
                for rr, rot, col, w in (
                    (1.82, t * 32.0, T.CYAN_BRIGHT, 2), (1.54, -t * 44.0, T.CYAN, 1),
                    (1.22, t * 58.0, T.CREAM_LIGHT, 2), (0.9, -t * 70.0, T.CYAN, 1),
                ):
                    fb.polygon_outline(self.hex_wall(rr, rot), col, width=w, closed=True, caps=False)
                for k in range(12):
                    phase = k * 0.618
                    f = (t * 0.33 + phase) % 1.0
                    r = 0.25 + 1.5 * f
                    ang = phase * 6.283 + t * (1.1 + f)
                    sx, sy = self.left(r * math.cos(ang), r * math.sin(ang))
                    fb.fill_circle(sx, sy, 2, T.WHITE)
            else:
                for radius_px, rot, col, w in ((1.26 * SCALE, t * 22.0, T.CYAN, 2), (0.95 * SCALE, -t * 15.0, T.CYAN_DIM, 1)):
                    pts = [rotate_point_2d(0, -radius_px, rot), rotate_point_2d(radius_px, 0, rot),
                           rotate_point_2d(0, radius_px, rot), rotate_point_2d(-radius_px, 0, rot)]
                    fb.polygon_outline([self.left(x / SCALE, y / SCALE) for x, y in pts], col, width=w, closed=True, caps=False)
                cxs, cys = self.left(0, 0)
                fb.fill_circle(cxs, cys, 4 + int(2 * pulse), T.CYAN_BRIGHT)
            if hover:
                fb.polygon_outline(self.hex_wall(2.12), T.AMBER, 2, closed=True, caps=False)

    def _draw_crystal(self, fb: Framebuffer, game, wire: bool, t: float) -> None:
        P = self.P
        solved = bool(game.seals.get("core"))
        hover = (game.hover == "core" and game.state == "playing")
        target = game.core["target"]
        if solved:
            yaw, pitch, roll = target
        else:
            yaw, pitch, roll = t * 22.0, 18.0 + 10.0 * math.sin(t * 0.8), 8.0 * math.sin(t * 0.5)
        bob = 0.055 * math.sin(t * 1.8)
        cx, cy = P.project(CORE_XY[0], CORE_XY[1], CORE_Z + bob)
        proj_c = IsoProjector(cx, cy, SCALE)
        mat = euler_core_matrix(yaw, pitch, roll)
        pulse = 0.5 + 0.5 * math.sin(t * 2.6)

        if wire:
            fb.ellipse(cx, cy + 4, 62, 22, T.CYAN_DIM, 1, 0.9)
            fb.ellipse(cx, cy, 44, 14, T.CYAN_DIM, 1, 0.6)
            draw_icosa(fb, proj_c, mat, radius=0.95, wire=True, edge_color=T.CYAN, edge_width=2,
                       vertex_dots=True, dot_color=T.CREAM_LIGHT)
            if hover:
                fb.circle(cx, cy, 54 + 3 * pulse, T.AMBER, 2)
            return

        fb.glow(cx, cy, 78 + 7 * math.sin(t * 2.2), T.CYAN, 0.36 if solved else 0.26, 5)
        ring_col = T.CYAN_BRIGHT if solved else T.CYAN_SOFT
        fb.ellipse(cx, cy + 6, 66, 20, ring_col, 2, 1.0)
        fb.ellipse(cx, cy - 1, 48, 14, T.CYAN_DIM, 1, 1.0)
        # orbiting sparks
        for k in range(3):
            ang = t * (1.1 if solved else 0.75) + k * 2.094
            sx = cx + 66 * math.cos(ang)
            sy = cy + 6 + 20 * math.sin(ang)
            fb.glow(sx, sy, 11, T.CYAN_BRIGHT, 0.45, 2)
            fb.fill_circle(sx, sy, 3, T.WHITE)
        draw_icosa(
            fb, proj_c, mat, radius=0.95, fill=True, edge_color=T.INK, edge_width=2,
            vertex_dots=True, dot_color=T.CREAM_LIGHT, tint=(152, 250, 250) if solved else None,
        )
        if hover:
            fb.circle(cx, cy, 54 + 3 * pulse, T.AMBER, 2)
            fb.glow(cx, cy, 60, T.AMBER, 0.12, 2)

    def _draw_relay_orb(self, fb: Framebuffer, game, wire: bool, t: float) -> None:
        P = self.P
        solved = bool(game.seals.get("relay"))
        hover = (game.hover == "relay" and game.state == "playing")
        bob = 0.05 * math.sin(t * 2.4 + 1.0)
        cx, cy = P.project(RELAY_XY[0], RELAY_XY[1], RELAY_Z + bob)
        col = T.CYAN if solved else T.AMBER
        bright = T.CYAN_BRIGHT if solved else T.AMBER_BRIGHT
        pulse = 0.5 + 0.5 * math.sin(t * 3.0)

        if wire:
            fb.circle(cx, cy, 14, col, 2)
            fb.circle(cx, cy, 22 + 2 * pulse, col, 1)
            fb.line(cx - 20, cy, cx + 20, cy, col, 1, caps=False)
            fb.line(cx, cy - 20, cx, cy + 20, col, 1, caps=False)
            if hover:
                fb.circle(cx, cy, 32, T.AMBER, 2)
            return

        fb.glow(cx, cy, 40 + 5 * pulse, col, 0.36, 5)
        if solved:
            fb.circle(cx, cy, 21 + 2 * pulse, col, 2, alpha=0.7)
        fb.fill_circle(cx, cy, 12, col)
        fb.circle(cx, cy, 12, T.INK, 2)
        fb.fill_circle(cx - 3, cy - 4, 4, bright)
        fb.fill_circle(cx + 4, cy + 4, 2, (255, 255, 255))
        if hover:
            fb.circle(cx, cy, 31 + 3 * pulse, T.AMBER, 2)

    def _draw_pillar(self, fb: Framebuffer, game, wire: bool, t: float) -> None:
        """Three glowing rune bands on the central prism pillar (third seal).

        Each band is drawn as the FRONT half of the projected ellipse only:
        the back half is hidden behind the pillar shaft, so the rings read as
        wrapping around the column instead of floating in front of it.
        """
        P = self.P
        solved = bool(game.seals.get("pillar"))
        hover = (game.hover == "pillar" and game.state == "playing")
        pulse = 0.5 + 0.5 * math.sin(t * 2.8)
        cwx, cwy = PILLAR_XY
        # iso-projected horizontal circles: rx = r*sqrt2*cos30*SCALE, ry = r*sqrt2*0.5*SCALE
        rx, ry = 0.62 * 1.4142 * math.cos(math.radians(30.0)) * SCALE, 0.62 * 1.4142 * 0.5 * SCALE
        steps = 18
        for i, z in enumerate((1.5, 2.3, 3.1)):
            ci = game.pillar["rings"][i]
            col = T.PILLAR_COLORS[ci]
            aligned = (ci == T.PILLAR_TARGET[i]) or solved
            flash = float(game.pillar["flash"][i])
            cx, cy = P.project(cwx, cwy, z)
            # front arc: phi in [0, pi] maps to the lower (camera-facing) half
            arc = [(cx + rx * math.cos(math.pi * k / steps),
                    cy + ry * math.sin(math.pi * k / steps)) for k in range(steps + 1)]
            if wire:
                fb.polyline(arc, T.CYAN if solved else T.CYAN_DIM, 2, caps=False)
                continue
            if aligned:
                fb.glow(cx, cy + ry * 0.5, 40, col, 0.24 + 0.06 * pulse, 3)
            fb.polyline(arc, T.INK, 11, caps=True)
            fb.polyline(arc, col, 7, caps=True)
            # thin highlight along the top edge of the band
            fb.polyline([(px, py - 3) for px, py in arc], tuple(min(255, v + 40) for v in col), 2, caps=False)
            if flash > 0:
                fb.ellipse(cx, cy, rx + (1.0 - flash) * 14, ry + (1.0 - flash) * 6, col, 2, alpha=flash)
            # front rune stud
            fx, fy = cx + rx * 0.72, cy + ry * 0.62
            fb.fill_circle(fx, fy, 5, col)
            fb.circle(fx, fy, 5, T.INK, 2)
        if hover:
            cx, cy = P.project(cwx, cwy, 2.3)
            arc = [(cx + (rx + 12) * math.cos(math.pi * k / steps),
                    cy + (ry + 6) * math.sin(math.pi * k / steps)) for k in range(steps + 1)]
            fb.polyline(arc, T.AMBER, 2, caps=True)
            fb.glow(cx, cy + ry * 0.5, 74, T.AMBER, 0.10, 2)

    # ------------------------------------------------------------------ ambient life
    def _draw_ambient(self, fb: Framebuffer, game, wire: bool, t: float) -> None:
        if wire:
            return
        # lantern flicker
        for i, (ax, ay) in enumerate(self.sconce_pts):
            lx, ly = ax, ay - 40
            k = 0.12 + 0.04 * math.sin(t * (6.3 + i * 0.7) + i * 1.7)
            fb.glow(lx, ly, 34, (255, 190, 110), k, 3)
        # stardust drifting up-right through the window shaft; once all three
        # calibrations are done and the gate slides open, the stream speeds up
        # and stretches into short streaks — the carriage has left the platform
        p0, p1, p2, p3 = self.shaft
        launched = bool(game.seals.get("core") and game.seals.get("relay") and game.seals.get("pillar")) \
            and float(game.portal_open) >= 0.95
        speed = 2.5 if launched else 1.0
        du_dx, du_dy = (p1[0] - p0[0]) * 0.040, (p1[1] - p0[1]) * 0.040
        dv_dx, dv_dy = -(p3[0] - p0[0]) * 0.018, -(p3[1] - p0[1]) * 0.018
        vnorm = math.hypot(du_dx + dv_dx, du_dy + dv_dy) or 1.0
        ux, uy = (du_dx + dv_dx) / vnorm, (du_dy + dv_dy) / vnorm
        for i, (u0, v0, ph, sz) in enumerate(self._motes):
            u = (u0 + 0.040 * speed * t * (0.5 + 0.5 * math.sin(ph)) + 0.04 * math.sin(t * 0.32 + ph)) % 1.0
            v = (v0 - 0.018 * speed * t * (0.6 + 0.4 * math.sin(ph))) % 1.0
            tx = p0[0] + (p1[0] - p0[0]) * u
            ty = p0[1] + (p1[1] - p0[1]) * u
            bx_ = p3[0] + (p2[0] - p3[0]) * u
            by_ = p3[1] + (p2[1] - p3[1]) * u
            mx = tx + (bx_ - tx) * v
            my = ty + (by_ - ty) * v
            a = 0.28 + 0.45 * (0.5 + 0.5 * math.sin(t * 1.1 + ph * 2.0))
            if launched:
                # 9..18 px streak (logical 1280-wide canvas, scales with framebuffer)
                slen = 9.0 + 9.0 * (0.5 + 0.5 * math.sin(ph * 1.7))
                col = lerp_color((150, 232, 245), T.CREAM_LIGHT, 0.5 + 0.5 * math.sin(ph + i * 1.3))
                a_streak = min(1.0, a * 1.35)
                for seg in range(4):
                    f0, f1 = seg / 4.0, (seg + 1) / 4.0
                    fb.line(mx - ux * slen * f0, my - uy * slen * f0,
                            mx - ux * slen * f1, my - uy * slen * f1,
                            col, 2, alpha=a_streak * (1.0 - 0.24 * seg), caps=False)
            else:
                col = T.CREAM_LIGHT if i % 3 else (150, 230, 245)
                fb.fill_circle(mx, my, sz, col, a)
        # floor spill under the portal / crystal
        open_t = float(game.portal_open)
        if open_t > 0.01:
            px_, py_ = self.floor(1.5, 4.6, 0.05)
            fb.glow(px_, py_, 86, T.CYAN, 0.22 * open_t, 4)
        cx_, cy_ = self.floor(CORE_XY[0], CORE_XY[1], 0.05)
        fb.glow(cx_, cy_, 66, T.CYAN, 0.20 if game.seals.get("core") else 0.10, 3)
        kx_, ky_ = self.floor(PILLAR_XY[0], PILLAR_XY[1], 0.05)
        fb.glow(kx_, ky_, 70, T.CYAN, 0.16 if game.seals.get("pillar") else 0.06, 3)

    # ------------------------------------------------------------------ hover labels / hints
    def _hover_label(self, fb: Framebuffer, game, wire: bool) -> None:
        if game.state != "playing" or not game.hover:
            return
        P = self.P
        portal_c = P.project(0, PORTAL_Y, PORTAL_Z)
        core_c = P.project(CORE_XY[0], CORE_XY[1], CORE_Z)
        relay_c = P.project(RELAY_XY[0], RELAY_XY[1], RELAY_Z)
        if game.hover == "core":
            title = "跃迁引擎"
            sub = "已对齐 · 点击查看" if game.seals["core"] else "“引擎还在低频嗡鸣，像在等一个出发的口令”"
            ax, ay = core_c[0], core_c[1] + 106
            border = T.GREEN if game.seals["core"] else T.CYAN
        elif game.hover == "relay":
            title = "星轨信标"
            sub = "已全亮 · 点击查看" if game.seals["relay"] else "“星轨光束偏了半寸，黄铜镜沿被擦得很亮”"
            ax, ay = relay_c[0], relay_c[1] + 100
            border = T.GREEN if game.seals["relay"] else T.AMBER
        elif game.hover == "pillar":
            title = "星海滤镜"
            sub = "已归位 · 点击查看" if game.seals["pillar"] else "“色环乱了，墙上的旧航标旗还记着顺序”"
            pillar_c = P.project(PILLAR_XY[0], PILLAR_XY[1], PILLAR_Z)
            ax, ay = pillar_c[0], pillar_c[1] - 96
            border = T.GREEN if game.seals["pillar"] else T.CYAN
        else:
            title = "跃迁车门"
            done = int(game.seals["core"]) + int(game.seals["relay"]) + int(game.seals["pillar"])
            if game.portal_open >= 0.95:
                sub = "已开启 · 点击启程"
                border = T.CYAN_BRIGHT
            elif game.portal_open > 0.01:
                sub = "正在充能……"
                border = T.AMBER
            else:
                sub = f"未解锁 · 校准 {done}/3"
                border = T.AMBER
            ax, ay = portal_c[0] - 165, portal_c[1] + 122
        tw = max(text_width(title, 2), text_width(sub, 2))
        w, h = tw + 32, 56
        x = int(max(12, min(W - w - 12, ax - w / 2)))
        y = int(max(70, min(H - 90, ay - h / 2)))
        fb.chamfer_polygon(x, y, w, h, 9, fill=(18, 18, 36), border=border, border_width=2, alpha=0.93)
        draw_text(fb, x + w // 2, y + 9, title, T.WHITE, 2, align="center")
        draw_text(fb, x + w // 2, y + 32, sub, border, 2, align="center")
        # tiny pointer diamond toward the anchor
        d = T.AMBER if border in (T.AMBER, T.CYAN_BRIGHT) else border
        fb.fill_circle(x + w // 2, y + h + 4, 3, d)

    def _callout(self, fb: Framebuffer, x: float, y: float, num: str, text: str, done: bool) -> None:
        tw = text_width(text, 2)
        w, h = tw + 52, 34
        x = max(10, min(W - w - 10, x))
        y = max(72, min(H - 80, y))
        border = T.GREEN if done else T.AMBER
        fb.chamfer_polygon(x, y, w, h, 8, fill=(18, 18, 36), border=border, border_width=2, alpha=0.9)
        fb.fill_circle(x + 17, y + 17, 10, border)
        draw_text(fb, x + 17, y + 14, num, T.INK, 1, align="center")
        draw_text(fb, x + 34, y + 10, text, T.WHITE, 2)
        if done:
            draw_text(fb, x + w - 8, y + 10, "*", border, 2, align="right")

    def _draw_hints(self, fb: Framebuffer, game) -> None:
        if not game.hint or game.state != "playing":
            return
        P = self.P
        portal_c = P.project(0, PORTAL_Y, PORTAL_Z)
        core_c = P.project(CORE_XY[0], CORE_XY[1], CORE_Z)
        relay_c = P.project(RELAY_XY[0], RELAY_XY[1], RELAY_Z)
        pillar_c = P.project(PILLAR_XY[0], PILLAR_XY[1], PILLAR_Z)
        self._callout(fb, core_c[0] + 78, core_c[1] - 66, "1", "校准引擎", bool(game.seals["core"]))
        self._callout(fb, relay_c[0] + 48, relay_c[1] - 76, "2", "铺设信标", bool(game.seals["relay"]))
        self._callout(fb, pillar_c[0] - 60, pillar_c[1] - 130, "3", "调准滤镜", bool(game.seals["pillar"]))
        gate_done = bool(game.seals["core"] and game.seals["relay"] and game.seals["pillar"])
        self._callout(fb, portal_c[0] - 70, portal_c[1] - 132, "4", "驶向群星", gate_done)

    # ------------------------------------------------------------------ public
    def render(self, fb: Framebuffer, game) -> None:
        wire = game.mode == "blueprint"
        fb.copy_from(self.bp_cache if wire else self.cache)
        t = game.time
        self._draw_conduits(fb, game, wire, t)
        self._draw_portal(fb, game, wire, t)
        self._draw_crystal(fb, game, wire, t)
        self._draw_relay_orb(fb, game, wire, t)
        self._draw_pillar(fb, game, wire, t)
        self._draw_ambient(fb, game, wire, t)
        self._draw_hints(fb, game)
        self._hover_label(fb, game, wire)
