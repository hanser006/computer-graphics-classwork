"""Tests for the character generator: 5x7 ROM parity + CJK bitmap cache."""
from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from prism import font
from prism.font import draw_text, has_glyph, text_width
from prism.raster import Framebuffer


def _lit_pixels(fb, color):
    m = (fb.px[:, :, 0] == color[0]) & (fb.px[:, :, 1] == color[1]) & (fb.px[:, :, 2] == color[2])
    ys, xs = m.nonzero()
    return xs, ys


class FontTest(unittest.TestCase):
    def test_ascii_width_matches_original_formula(self):
        for text in ("", "A", "PRISM VAULT", "1280X800", "TAB [R] //"):
            for scale in (1, 2, 3, 8):
                expected = len(text) * 6 * scale - scale if text else 0
                self.assertEqual(text_width(text, scale), expected, (text, scale))

    def test_ascii_draw_returns_end_x(self):
        fb = Framebuffer(400, 60)
        end = draw_text(fb, 20, 10, "HELLO", (255, 255, 255), scale=2)
        self.assertEqual(end, 20 + text_width("HELLO", 2))
        xs, ys = _lit_pixels(fb, (255, 255, 255))
        self.assertEqual(xs.min(), 20)
        self.assertEqual(xs.max(), 20 + text_width("HELLO", 2) - 1)
        self.assertGreaterEqual(ys.min(), 10)
        self.assertLessEqual(ys.max(), 10 + 14 - 1)

    def test_unknown_ascii_falls_back_to_question_mark(self):
        fb1, fb2 = Framebuffer(80, 40), Framebuffer(80, 40)
        draw_text(fb1, 10, 10, "\x7f", (255, 255, 255), scale=2)
        draw_text(fb2, 10, 10, "?", (255, 255, 255), scale=2)
        self.assertTrue((fb1.px == fb2.px).all())

    def test_cjk_glyphs_available_and_square_cells(self):
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        self.assertTrue(has_glyph("棱"))
        self.assertTrue(has_glyph("，"))
        self.assertFalse(has_glyph("→→"))          # multi-char strings are not glyphs
        # four ideographs at scale 2: each advances 14 px ink + 1 px gap
        w4 = text_width("未烬光锥", 2)
        w1 = text_width("棱", 2)
        self.assertEqual(w1, 14)
        self.assertEqual(w4, 4 * 15 - 1)

    def test_cjk_draw_paints_inside_expected_band(self):
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        fb = Framebuffer(300, 60, (0, 0, 0))
        end = draw_text(fb, 30, 12, "未烬光锥", (255, 255, 255), scale=2)
        self.assertEqual(end, 30 + text_width("未烬光锥", 2))
        xs, ys = _lit_pixels(fb, (255, 255, 255))
        self.assertGreater(len(xs), 150)                   # real strokes, not a blank box
        self.assertGreaterEqual(xs.min(), 30)
        self.assertLessEqual(xs.max(), end - 1)
        self.assertGreaterEqual(ys.min(), 12)
        self.assertLessEqual(ys.max(), 12 + 15)
        # every one of the four cells contains ink
        for i in range(4):
            cell = (xs >= 30 + i * 15) & (xs < 30 + i * 15 + 14)
            self.assertGreater(int(cell.sum()), 20, f"cell {i} empty")

    def test_mixed_text_width_is_sum_of_cells(self):
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        # "A/D W/S Q/E 旋转" = 12 ASCII cells (12 px advance each) + 2 CJK cells
        w = text_width("A/D W/S Q/E 旋转", 2)
        expected = 12 * 12 + text_width("旋转", 2)
        self.assertEqual(w, expected)

    def test_center_and_right_alignment(self):
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        text = "跃迁引擎"
        tw = text_width(text, 2)
        for align in ("center", "right"):
            fb = Framebuffer(300, 50, (0, 0, 0))
            draw_text(fb, 150, 10, text, (255, 255, 255), scale=2, align=align)
            xs, _ys = _lit_pixels(fb, (255, 255, 255))
            lo = 150 - tw / 2 if align == "center" else 150 - tw
            self.assertGreaterEqual(xs.min(), int(lo) - 1)
            self.assertLessEqual(xs.max(), int(lo + tw) + 1)

    def test_cjk_shadow_is_offset_copy(self):
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        fb = Framebuffer(200, 60, (0, 0, 0))
        draw_text(fb, 20, 10, "光锥", (255, 255, 255), scale=2, shadow=(90, 90, 90), shadow_off=(3, 3))
        sx, sy = _lit_pixels(fb, (90, 90, 90))
        wx, wy = _lit_pixels(fb, (255, 255, 255))
        self.assertGreater(len(sx), 30)
        self.assertGreater(len(wx), 30)
        self.assertEqual(sx.max() - wx.max(), 3)
        self.assertEqual(sy.max() - wy.max(), 3)

    def test_alpha_blend_does_not_crash_for_cjk(self):
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        fb = Framebuffer(200, 50, (10, 10, 10))
        draw_text(fb, 10, 10, "引擎 A1", (200, 200, 200), scale=2, alpha=0.5)
        self.assertTrue((fb.px > 10).any())

    def test_scale_three_and_big_title_sizes(self):
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        self.assertEqual(font.cjk_pixel_size(1), 14)
        self.assertEqual(font.cjk_pixel_size(2), 14)
        self.assertEqual(font.cjk_pixel_size(3), 21)
        self.assertEqual(font.cjk_pixel_size(8), 56)
        fb = Framebuffer(700, 120, (0, 0, 0))
        draw_text(fb, 20, 10, "未烬光锥", (255, 255, 255), scale=7)
        xs, ys = _lit_pixels(fb, (255, 255, 255))
        self.assertGreaterEqual(ys.max() - ys.min() + 1, 40)   # big glyphs are really big
        self.assertGreater(xs.max() - xs.min() + 1, 150)

    def test_wide_punctuation_detection(self):
        for ch in "棱，。：；！？（）《》·—…→":
            self.assertTrue(font.is_wide(ch), ch)
        for ch in "A1 /[]":
            self.assertFalse(font.is_wide(ch), ch)

    def test_cjk_glyph_runs_are_well_formed(self):
        """Every cached glyph must be (W, H, runs) with int runs inside the box."""
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        for ch in "棱镜环跃迁引擎星海，。、；：！？“”":
            for scale in (2, 3, 5):
                size = font.cjk_pixel_size(scale)
                g = font._cjk_glyph(ch, size)
                self.assertIsNotNone(g, f"{ch!r} @ {size}")
                w, h, runs = g
                self.assertEqual((w, h), (size + max(2, size // 10), int(round(size * 1.32)) + 2))
                self.assertIsInstance(runs, tuple)
                for ry, c0, ln in runs:
                    self.assertIsInstance(ry, int)
                    self.assertIsInstance(c0, int)
                    self.assertIsInstance(ln, int)
                    self.assertTrue(0 <= ry < h and 0 <= c0 < w and ln > 0 and c0 + ln <= w)


    def test_all_story_labels_have_visible_cjk_glyphs(self):
        """No CJK label — especially the story '继续' / '走进清晨' buttons — may
        silently rasterize as blank glyphs."""
        from prism import story as S
        if font._load_cjk_font(14) is None:
            self.skipTest("no CJK font installed on this machine")
        labels = ["继续", "跳过", "开始校准", "驶向群星", "空格 / 点击 继续   ESC 跳过"]
        for page in (*S.INTRO_PAGES, *S.ENDING_PAGES):
            labels.extend([page.kicker, page.title, page.caption, *page.lines])
        for label in labels:
            for scale in (2, 3, 5):
                for ch in label:
                    if not font.is_wide(ch) or ch.isspace():
                        continue
                    g = font._cjk_glyph(ch, font.cjk_pixel_size(scale))
                    self.assertIsNotNone(g, f"blank ideograph {ch!r} in {label!r} @ scale {scale}")
                    self.assertTrue(g[2], f"empty runs for {ch!r} in {label!r} @ scale {scale}")

    def test_draw_text_never_leaves_blank_label_on_glyph_failure(self):
        """Simulate a corrupted/empty glyph cache or a rasterizer exception:
        labels must still paint visible pixels and never abort the frame."""
        from prism.raster import Framebuffer
        orig = font._cjk_glyph
        try:
            for mode in ("empty", "raise"):
                def broken(ch, size, _mode=mode):
                    if _mode == "raise":
                        raise RuntimeError("simulated glyph failure")
                    if ch in ("继", "续"):
                        return (size + 2, size + 2, ())
                    return orig(ch, size)
                font._cjk_glyph = broken
                fb = Framebuffer(320, 80, (0, 0, 0), scale=1.0)
                font.draw_text(fb, 20, 20, "继续", (255, 255, 255), scale=2)
                lit = int((fb.px[:, :, 0] > 100).sum())
                self.assertGreater(lit, 20, f"blank label for broken glyph cache mode={mode}")
        finally:
            font._cjk_glyph = orig


    def test_gameplay_font_needs_no_pillow(self):
        """Gameplay glyph rendering must never import Pillow / FreeType."""
        from prism.raster import Framebuffer
        old_pil = sys.modules.get("PIL")
        sys.modules["PIL"] = None
        try:
            font._cjk_glyph.cache_clear()
            fb = Framebuffer(320, 80, (0, 0, 0), scale=1.0)
            font.draw_text(fb, 20, 20, "继续", (255, 255, 255), scale=2)
            self.assertGreater(int((fb.px[:, :, 0] > 100).sum()), 40)
        finally:
            if old_pil is None:
                sys.modules.pop("PIL", None)
            else:
                sys.modules["PIL"] = old_pil
            font._cjk_glyph.cache_clear()


    def test_cjk_title_never_falls_back_to_question_marks_at_any_scale(self):
        """Regression: 1920x1200 / fullscreen title turned into '????' because the
        glyph atlas lacked csize 84/98/112.  Every label scale must use CJK cells."""
        # Scales used by draw_text / draw_button / draw_keycap literals and defaults
        label_scales = (1, 2, 3, 4, 5, 7, 8)
        fb_scales = (0.75, 1.0, 1.2, 1.5, 2.0)
        labels = ("未烬光锥", "观测车厢", "校准一跃迁引擎", "继续", "驶向群星")
        for ls in label_scales:
            for fs in fb_scales:
                phys = max(1, int(round(ls * fs)))
                for text in labels:
                    cells, _tw, _csize = font._layout(text, phys, 1)
                    self.assertEqual(len(cells), len(text))
                    self.assertTrue(all(kind == "cjk" for kind, *_ in cells),
                                    f"{text!r} used '?' fallback at phys scale {phys}")
        # Extra safety net: unknown size still scales a known glyph instead of '?'
        g = font._cjk_glyph("棱", 300)
        self.assertIsNotNone(g)
        self.assertTrue(g[2])

if __name__ == "__main__":
    unittest.main(verbosity=2)
