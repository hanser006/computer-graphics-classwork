"""Unit tests for the hand-written graphics core (run: python -m unittest discover -s tests -v)."""
from __future__ import annotations

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from prism import font, meshes
from prism.raster import (
    Framebuffer, clip_line_cohen_sutherland, clip_line_liang_barsky,
    clip_polygon_sutherland_hodgman, midpoint_circle_points, midpoint_ellipse_points,
)
from prism.transform import (
    apply3, apply4, euler_core_matrix, m3_mul, m3_rotate, m3_scale, m3_translate, m4_mul, m4_rot_z,
)


class TestLines(unittest.TestCase):
    def test_bresenham_endpoints_and_count(self):
        fb = Framebuffer(64, 64)
        fb.line(3, 4, 40, 25, (255, 255, 255))
        self.assertEqual(tuple(fb.px[4, 3]), (255, 255, 255))
        self.assertEqual(tuple(fb.px[25, 40]), (255, 255, 255))
        # 8-connected, every consecutive pixel touches
        ys, xs = (fb.px[:, :, 0] > 0).nonzero()
        self.assertGreater(len(xs), 30)
        self.assertEqual(len(xs), max(abs(40 - 3), abs(25 - 4)) + 1)
        # symmetry
        fb2 = Framebuffer(64, 64)
        fb2.line(40, 25, 3, 4, (255, 255, 255))
        self.assertTrue((fb.px == fb2.px).all())

    def test_thick_line_has_width(self):
        fb = Framebuffer(64, 64)
        fb.line(10, 32, 50, 32, (200, 100, 50), width=5, caps=False)
        col = (fb.px[:, :, 0] == 200).sum(axis=0)
        self.assertEqual(int(col.max()), 5)
        self.assertEqual(int((col > 0).sum()), 41)

    def test_line_clipping_agreement(self):
        rect = (10, 10, 50, 40)
        cases = [
            (0, 0, 60, 60), (20, 20, 30, 30), (0, 25, 25, 25),
            (-10, 50, 60, -5), (5, 5, 9, 9), (0, 20, 100, 20),
            (20, 0, 20, 100), (-5, 15, 15, -5),
        ]
        for c in cases:
            a = clip_line_cohen_sutherland(*c, *rect)
            b = clip_line_liang_barsky(*c, *rect)
            if a is None or b is None:
                self.assertIsNone(a, c)
                self.assertIsNone(b, c)
            else:
                for u, v in zip(a, b):
                    self.assertAlmostEqual(u, v, places=7, msg=str(c))
                self.assertGreaterEqual(min(a[0], a[2]), rect[0] - 1e-7)
                self.assertLessEqual(max(a[0], a[2]), rect[2] + 1e-7)
                self.assertGreaterEqual(min(a[1], a[3]), rect[1] - 1e-7)
                self.assertLessEqual(max(a[1], a[3]), rect[3] + 1e-7)

    def test_sutherland_hodgman(self):
        poly = [(-10, 20), (30, -10), (70, 20), (30, 60)]
        clipped = clip_polygon_sutherland_hodgman(poly, 10, 10, 50, 40)
        self.assertGreaterEqual(len(clipped), 3)
        for x, y in clipped:
            self.assertGreaterEqual(x, 10 - 1e-7)
            self.assertLessEqual(x, 50 + 1e-7)
            self.assertGreaterEqual(y, 10 - 1e-7)
            self.assertLessEqual(y, 40 + 1e-7)
        # a huge square clipped to a rect must have the rect's area
        sq = [(-100, -100), (200, -100), (200, 200), (-100, 200)]
        c = clip_polygon_sutherland_hodgman(sq, 0, 0, 30, 20)
        area = abs(sum(c[i][0] * c[(i + 1) % len(c)][1] - c[(i + 1) % len(c)][0] * c[i][1] for i in range(len(c)))) / 2
        self.assertAlmostEqual(area, 600.0, places=6)


class TestCurves(unittest.TestCase):
    def test_midpoint_circle_radius(self):
        pts = set(midpoint_circle_points(50, 50, 20))
        self.assertGreater(len(pts), 80)
        for x, y in pts:
            r = math.hypot(x - 50, y - 50)
            self.assertLessEqual(abs(r - 20), 0.8)
        self.assertIn((70, 50), pts)
        self.assertIn((50, 30), pts)

    def test_filled_circle_area(self):
        fb = Framebuffer(80, 80)
        fb.fill_circle(40, 40, 20, (255, 255, 255))
        area = int((fb.px[:, :, 0] > 0).sum())
        self.assertAlmostEqual(area, math.pi * 20 * 20, delta=70)
        # symmetric about the centre column / row
        self.assertTrue((fb.px[:, 41:] == fb.px[:, 39:0:-1]).all())
        self.assertTrue((fb.px[41:, :] == fb.px[39:0:-1, :]).all())

    def test_midpoint_ellipse(self):
        pts = set(midpoint_ellipse_points(60, 40, 30, 12))
        self.assertGreater(len(pts), 40)
        for x, y in pts:
            val = ((x - 60) / 30.0) ** 2 + ((y - 40) / 12.0) ** 2
            self.assertLess(abs(val - 1.0), 0.22)


class TestFill(unittest.TestCase):
    def test_rectangle_polygon_area(self):
        fb = Framebuffer(40, 40)
        n = fb.polygon([(5, 6), (25, 6), (25, 26), (5, 26)], (255, 0, 0))
        self.assertEqual(n, 400)
        self.assertEqual(int((fb.px[:, :, 0] > 0).sum()), 400)

    def test_concave_polygon_area(self):
        fb = Framebuffer(60, 60)
        # U-shape: outer 20x20 minus 10x10 notch
        poly = [(10, 10), (30, 10), (30, 30), (20, 30), (20, 20), (10, 20)]
        n = fb.polygon(poly, (10, 200, 10))
        self.assertEqual(n, 300)
        self.assertEqual(fb.px[15, 15, 1], 200)   # top bar
        self.assertEqual(fb.px[25, 25, 1], 200)   # right arm
        self.assertEqual(fb.px[25, 15, 1], 0)     # notch

    def test_gradient_and_alpha(self):
        fb = Framebuffer(30, 30, bg=(0, 0, 0))
        fb.polygon([(0, 0), (10, 0), (10, 30), (0, 30)], (0, 0, 0), color2=(200, 100, 50))
        self.assertLess(int(fb.px[1, 5, 0]), int(fb.px[28, 5, 0]))
        fb2 = Framebuffer(20, 20, bg=(0, 0, 0))
        fb2.fill_rect(0, 0, 10, 10, (255, 255, 255), alpha=0.5)
        self.assertAlmostEqual(int(fb2.px[5, 5, 0]), 128, delta=2)
        fb2.fill_rect(0, 0, 10, 10, (255, 255, 255), alpha=0.5)
        self.assertAlmostEqual(int(fb2.px[5, 5, 0]), 192, delta=2)


class TestTransformsAndMeshes(unittest.TestCase):
    def test_2d_composition(self):
        m = m3_mul(m3_translate(10, 20), m3_mul(m3_rotate(90), m3_scale(2, 2)))
        x, y = apply3(m, (1, 0))
        self.assertAlmostEqual(x, 10, places=6)
        self.assertAlmostEqual(y, 22, places=6)

    def test_3d_rotation(self):
        m = m4_mul(m4_rot_z(90), m4_rot_z(-90))
        p = apply4(m, (1, 2, 3))
        for a, b in zip(p, (1, 2, 3)):
            self.assertAlmostEqual(a, b, places=6)
        p2 = apply4(euler_core_matrix(0, 0, 0), (4, 5, 6))
        self.assertEqual(p2, (4.0, 5.0, 6.0))

    def test_icosahedron_topology(self):
        verts, faces = meshes.build_icosahedron(1.0)
        self.assertEqual(len(verts), 12)
        self.assertEqual(len(faces), 20)
        self.assertEqual(len(meshes.icosa_edges(faces)), 30)
        for v in verts:
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in v)), 1.0, places=6)
        # outward orientation: face normal agrees with face centroid
        for i, j, k, _ in faces:
            a, b, c = verts[i], verts[j], verts[k]
            n = meshes.v_cross(meshes.v_sub(b, a), meshes.v_sub(c, a))
            centroid = ((a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3)
            self.assertGreater(meshes.v_dot(n, centroid), 0)

    def test_box_culling(self):
        faces = meshes.box_faces(0, 0, 0, 1, 1, 1, (200, 200, 200))
        proj = meshes.IsoProjector(100, 100, 40)
        # camera at (+x,+y,+z) sees top, +x and +y faces: 3 faces
        visible = [f for f in faces if meshes.v_dot(f[2], proj.view_dir) > 0]
        self.assertEqual(len(visible), 3)


class TestFont(unittest.TestCase):
    def test_rom(self):
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,:;-+/\\[]()!?=<>":
            self.assertIn(ch, font.GLYPHS)
            rows = font.GLYPHS[ch]
            self.assertEqual(len(rows), 7)
            for row in rows:
                self.assertEqual(len(row), 5, (ch, row))

    def test_render_text_bounds(self):
        fb = Framebuffer(120, 30)
        end = font.draw_text(fb, 5, 5, "HELLO", (255, 255, 255), scale=2)
        self.assertEqual(end, 5 + font.text_width("HELLO", 2))
        self.assertGreater(int((fb.px[:, :, 0] > 0).sum()), 50)


class TestPolygonClamp(unittest.TestCase):
    def test_huge_polygon_is_clamped_to_framebuffer(self):
        """A polygon with far off-screen vertices must fill the screen quickly,
        not stall the scan-line loop for millions of empty rows."""
        import time
        fb = Framebuffer(64, 48, (0, 0, 0))
        t0 = time.perf_counter()
        fb.polygon([(-10**6, -10**6), (10**6, -10**6), (10**6, 10**6), (-10**6, 10**6)], (255, 255, 255))
        self.assertLess(time.perf_counter() - t0, 0.5)
        self.assertTrue((fb.px[:, :, 0] == 255).all())
        self.assertTrue((fb.px[:, :, 1] == 255).all())

    def test_partially_offscreen_gradient_stays_consistent(self):
        fb = Framebuffer(40, 40, (0, 0, 0))
        fb.polygon([(0, -20), (40, -20), (40, 60), (0, 60)], (200, 0, 0), color2=(0, 0, 200))
        # top rows are redder than bottom rows (gradient preserved after clamping)
        self.assertGreater(int(fb.px[2, 20, 0]), int(fb.px[37, 20, 0]))
        self.assertGreater(int(fb.px[37, 20, 2]), int(fb.px[2, 20, 2]))


if __name__ == "__main__":
    unittest.main()
