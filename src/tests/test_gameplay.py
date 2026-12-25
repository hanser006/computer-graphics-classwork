"""End-to-end gameplay tests: the whole escape flow driven through the public
input handlers (mouse clicks / key presses), plus puzzle-solvability checks."""
from __future__ import annotations

import importlib.util
import itertools
import os
import sys
import time
import unittest
import unittest.mock

import glfw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from prism import overlays as O
from prism.game import (
    CORE_LOCK_TIME, CORE_STEP, CORE_TARGET, Game, MIRROR_CHARS, PILLAR_CLOSE_TIME,
    RELAY_CLOSE_TIME, reflect_dir,
)
from prism.raster import Framebuffer
from prism.room import CORE_XY, CORE_Z, PILLAR_XY, PILLAR_Z, PORTAL_Y, PORTAL_Z, RELAY_XY, RELAY_Z, RoomRenderer
from prism.video import EndingVideo

EndingVideo.ENABLED = False  # unit tests exercise the static epilogue fallback


class GameplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.room = RoomRenderer()

    def setUp(self):
        self.game = Game(self.room)
        self.fb = Framebuffer(O.W, O.H)

    # ---------------------------------------------------------------- helpers
    def click(self, x, y, button=0):
        self.game.on_mouse_down(x, y, button)

    def press(self, key):
        self.game.on_key(key, glfw.PRESS, 0)

    def release(self, key):
        self.game.on_key(key, glfw.RELEASE, 0)

    def advance(self, seconds, dt=1.0 / 60.0):
        steps = int(round(seconds / dt))
        for _ in range(steps):
            self.game.update(dt)

    def world_point(self, name):
        P = self.room.P
        if name == "core":
            return P.project(*CORE_XY, CORE_Z)
        if name == "relay":
            return P.project(*RELAY_XY, RELAY_Z)
        if name == "pillar":
            return P.project(*PILLAR_XY, PILLAR_Z)
        if name == "portal":
            return P.project(0.0, PORTAL_Y, PORTAL_Z)
        raise KeyError(name)

    def solve_core(self):
        self.click(*self.world_point("core"))
        self.assertEqual(self.game.state, "core")
        for _ in range(4):
            self.press(glfw.KEY_D)      # yaw 0 -> 60
        for _ in range(2):
            self.press(glfw.KEY_S)      # pitch 0 -> 330
        for _ in range(3):
            self.press(glfw.KEY_E)      # roll 0 -> 45
        self.assertTrue(self.game.seals["core"])

    def solve_relay(self):
        self.click(*self.world_point("relay"))
        self.assertEqual(self.game.state, "relay")
        for i, key in enumerate((glfw.KEY_1, glfw.KEY_2, glfw.KEY_3)):
            steps = (MIRROR_CHARS.index(O.SOLUTION[i])
                     - MIRROR_CHARS.index(self.game.relay["mirrors"][i])) % len(MIRROR_CHARS)
            for _ in range(steps):
                self.press(key)
        self.assertTrue(self.game.seals["relay"])

    def solve_pillar(self):
        self.click(*self.world_point("pillar"))
        self.assertEqual(self.game.state, "pillar")
        n = len(O.T.PILLAR_COLORS)
        for i, key in enumerate((glfw.KEY_1, glfw.KEY_2, glfw.KEY_3)):
            cur = self.game.pillar["rings"][i]
            for _ in range((O.PILLAR_TARGET[i] - cur) % n):
                self.press(key)
        self.assertTrue(self.game.seals["pillar"])

    # ---------------------------------------------------------------- tests
    def test_full_escape_run_by_mouse_and_keys(self):
        g = self.game
        self.assertEqual(g.state, "start")

        # Start screen: clicking the start button opens the prologue, not the room
        self.click(*O.start_btn_center())
        self.assertEqual(g.state, "intro")
        self.assertFalse(g.started)
        # Prologue: 4 pages; the first press reveals the page, the second turns it
        for i in range(4):
            self.assertEqual(g.story_page, i)
            self.press(glfw.KEY_SPACE)
            self.assertTrue(g.story_reveal)
            self.assertEqual(g.story_page, i)
            self.press(glfw.KEY_SPACE)
        self.assertEqual(g.state, "playing")
        self.assertTrue(g.started)

        # Clicking the sealed portal before any seal only shows a toast
        self.click(*self.world_point("portal"))
        self.assertEqual(g.state, "playing")
        self.assertIn("0/3", g.toast)
        # --- Seal II first: light relay
        self.solve_relay()
        self.assertEqual(g.relay["trace"]["status"], "solved")
        self.assertEqual(g.relay["trace"]["bounces"], 3)
        self.assertEqual(g.relay["trace"]["clips"], 0)
        self.advance(RELAY_CLOSE_TIME * 0.5)
        self.assertEqual(g.state, "relay")
        self.advance(RELAY_CLOSE_TIME * 0.6)
        self.assertEqual(g.state, "playing")
        self.assertIn("星轨信标已全亮", g.toast)
        self.assertEqual(g.portal_open, 0.0)          # only one seal so far

        # --- Seal I: aether core, solved while the relay is already online
        self.solve_core()
        self.advance(CORE_LOCK_TIME * 0.5)
        self.assertEqual(g.state, "core")
        self.advance(CORE_LOCK_TIME * 0.6)
        self.assertEqual(g.state, "playing")
        self.assertIn("校准一完成", g.toast)
        self.assertEqual(g.stats["core_steps"], 9)
        self.assertEqual(g.portal_open, 0.0)          # still two of three seals

        # --- Seal III: prism pillar, the last seal wakes the portal
        self.solve_pillar()
        self.advance(PILLAR_CLOSE_TIME * 0.5)
        self.assertEqual(g.state, "pillar")
        self.advance(PILLAR_CLOSE_TIME * 0.6)
        self.assertEqual(g.state, "playing")
        self.assertIn("三项校准完成", g.toast)
        self.assertEqual(g.stats["ring_spins"], 7)

        # --- Portal stabilises (ramps during the pillar lock) and then opens
        self.assertGreater(g.portal_open, 0.4)
        self.assertLess(g.portal_open, 1.0)
        self.click(*self.world_point("portal"))
        self.assertEqual(g.state, "playing")          # still stabilising
        self.assertIn("正在充能", g.toast)
        self.advance(1.2)
        self.assertEqual(g.portal_open, 1.0)
        self.click(*self.world_point("portal"))
        # An open portal leads into the epilogue, which then hands over to the summary
        self.assertEqual(g.state, "ending")
        self.assertEqual(g.story_page, 0)
        for i in range(3):
            self.assertEqual(g.story_page, i)
            self.click(1120, 745)                     # "继续" / "走进清晨" button
            self.assertTrue(g.story_reveal)
            self.click(1120, 745)
        self.assertEqual(g.state, "won")
        self.assertGreater(len(g.confetti), 50)

        # --- Victory screen: emotion page -> report page -> buttons
        self.assertEqual(g.win_page, 0)
        self.click(*O.WIN_RECORD[:2])
        self.assertEqual(g.win_page, 1)
        self.click(*O.WIN_AGAIN[:2])
        self.assertEqual(g.state, "playing")
        self.assertFalse(g.seals["core"] or g.seals["relay"] or g.seals["pillar"])
        self.assertEqual(g.relay["mirrors"], ["\\", "\\", "/"])
        self.assertEqual(g.pillar["rings"], [1, 3, 0])
        self.assertEqual((g.core["yaw"], g.core["pitch"], g.core["roll"]), (0.0, 0.0, 0.0))
        self.assertGreater(g.ui_epoch, 0)

    def test_win_screen_title_button_returns_to_start(self):
        g = self.game
        g.reset_round("won")
        g.confetti = []
        self.click(*O.WIN_RECORD[:2])
        self.click(O.WIN_TITLE[0] + 5, O.WIN_TITLE[1] + 5)
        self.assertEqual(g.state, "start")

    def test_core_lock_ignores_further_input_and_escape(self):
        g = self.game
        g.reset_round("playing")
        self.solve_core()
        yaw = g.core["yaw"]
        self.press(glfw.KEY_D)
        self.assertEqual(g.core["yaw"], yaw)          # locked
        self.press(glfw.KEY_ESCAPE)
        self.assertEqual(g.state, "core")             # cannot back out while locking
        self.click(*O.CORE_BACK[:2])
        self.assertEqual(g.state, "core")
        self.advance(CORE_LOCK_TIME + 0.1)
        self.assertEqual(g.state, "playing")

    def test_core_needs_all_three_axes(self):
        g = self.game
        g.reset_round("playing")
        self.click(*self.world_point("core"))
        for _ in range(4):
            self.press(glfw.KEY_D)
        for _ in range(2):
            self.press(glfw.KEY_S)
        self.assertFalse(g.seals["core"])              # roll still wrong
        self.press(glfw.KEY_E)
        self.press(glfw.KEY_E)
        self.assertFalse(g.seals["core"])
        self.press(glfw.KEY_E)
        self.assertTrue(g.seals["core"])

    def test_core_wraps_around_360(self):
        g = self.game
        g.reset_round("playing")
        self.click(*self.world_point("core"))
        for _ in range(4):
            self.press(glfw.KEY_A)                    # yaw 0 -> -60 -> 300
        self.assertAlmostEqual(g.core["yaw"], 300.0)
        for _ in range(2):
            self.press(glfw.KEY_S)                    # pitch 0 -> 330
        for _ in range(3):
            self.press(glfw.KEY_E)
        # 300 vs target 60 is 120 deg away -> not aligned
        self.assertFalse(g.seals["core"])
        for _ in range(4):
            self.press(glfw.KEY_D)                    # 300 -> 360 (=0)
        self.assertAlmostEqual(g.core["yaw"], 0.0)
        self.assertFalse(g.seals["core"])
        for _ in range(4):
            self.press(glfw.KEY_D)                    # 0 -> 60
        self.assertAlmostEqual(g.core["yaw"], 60.0)
        self.assertTrue(g.seals["core"])

    def test_relay_mirror_rotates_45_degrees(self):
        """Every mirror has four angles and needs two rotations from the start."""
        g = self.game
        g.reset_round("playing")
        self.click(*self.world_point("relay"))
        self.assertEqual(g.state, "relay")
        self.assertEqual(g.relay["mirrors"], ["\\", "\\", "/"])
        mx, my = O.mirror_center(0)
        self.click(mx, my)                       # \ -> | (45 degrees)
        self.assertEqual(g.relay["mirrors"], ["|", "\\", "/"])
        self.assertFalse(g.seals["relay"])
        self.press(glfw.KEY_1)                   # | -> / (90 degrees total)
        self.assertEqual(g.relay["mirrors"], ["/", "\\", "/"])
        self.assertFalse(g.seals["relay"])
        self.assertEqual(g.relay["trace"]["status"], "exit")
        for _ in range(2):
            self.press(glfw.KEY_2)               # \ -> | -> /
        self.assertEqual(g.relay["mirrors"], ["/", "/", "/"])
        self.assertFalse(g.seals["relay"])
        for _ in range(2):
            self.press(glfw.KEY_3)               # / -> — -> \
        self.assertEqual(g.relay["mirrors"], ["/", "/", "\\"])
        self.assertTrue(g.seals["relay"])
        # once solved, rotations are ignored
        self.click(mx, my)
        self.press(glfw.KEY_1)
        self.assertEqual(g.relay["mirrors"], ["/", "/", "\\"])
        self.assertEqual(g.stats["mirror_flips"], 6)
        # a single rotation on any start mirror cannot solve the puzzle
        for i in range(3):
            g.reset_round("playing")
            g._open_relay()
            g.toggle_mirror(i)
            self.assertFalse(g.seals["relay"])

    def test_relay_back_button_and_escape(self):
        g = self.game
        g.reset_round("playing")
        self.click(*self.world_point("relay"))
        self.assertEqual(g.state, "relay")
        self.press(glfw.KEY_ESCAPE)
        self.assertEqual(g.state, "playing")
        self.click(*self.world_point("relay"))
        self.click(O.RELAY_BACK[0] + 4, O.RELAY_BACK[1] + 4)
        self.assertEqual(g.state, "playing")
        # the seal is not granted just by visiting
        self.assertFalse(g.seals["relay"])

    def test_help_overlay_round_trip(self):
        g = self.game
        g.reset_round("playing")
        self.press(glfw.KEY_F1)
        self.assertEqual(g.state, "help")
        self.assertEqual(g.help_return, "playing")
        self.press(glfw.KEY_F1)
        self.assertEqual(g.state, "playing")
        self.press(glfw.KEY_ESCAPE)
        self.assertEqual(g.state, "help")             # ESC in play opens manual
        self.click(O.HELP_CLOSE[0] + 4, O.HELP_CLOSE[1] + 4)
        self.assertEqual(g.state, "playing")
        g.reset_round("start")
        self.press(glfw.KEY_F1)
        self.assertEqual(g.state, "help")
        self.press(glfw.KEY_ESCAPE)
        self.assertEqual(g.state, "start")

    def test_escape_on_start_requests_quit(self):
        g = self.game
        self.press(glfw.KEY_ESCAPE)
        self.assertTrue(g.should_quit)

    def test_hud_toggles_and_restart(self):
        g = self.game
        g.reset_round("playing")
        self.assertEqual(g.mode, "halftone")
        self.press(glfw.KEY_TAB)
        self.assertEqual(g.mode, "blueprint")
        self.press(glfw.KEY_H)
        self.assertTrue(g.hint)
        self.press(glfw.KEY_H)
        self.assertFalse(g.hint)
        # clicking the HUD pills
        self.click(*O.PILL_RECTS["blueprint"][:2])
        self.assertEqual(g.mode, "blueprint")
        self.click(*O.PILL_RECTS["halftone"][:2])
        self.assertEqual(g.mode, "halftone")
        self.click(*O.PILL_RECTS["hint"][:2])
        self.assertTrue(g.hint)
        self.press(glfw.KEY_R)
        self.assertTrue(g.hint)                       # HUD toggles survive a restart
        self.assertFalse(g.seals["core"] or g.seals["relay"] or g.seals["pillar"])
        self.assertEqual(g.core["yaw"], 0.0)
        self.assertEqual(g.pillar["rings"], [1, 3, 0])

    def test_key_release_is_ignored(self):
        g = self.game
        g.reset_round("playing")
        self.click(*self.world_point("core"))
        self.release(glfw.KEY_D)
        self.assertEqual(g.core["yaw"], 0.0)
        self.assertEqual(g.stats["core_steps"], 0)

    def test_enter_and_space_start_game(self):
        for key in (glfw.KEY_ENTER, glfw.KEY_SPACE):
            g = Game(self.room)
            self.press_game(g, key)
            self.assertEqual(g.state, "intro")
            self.assertEqual(g.story_page, 0)

    def press_game(self, g, key):
        g.on_key(key, glfw.PRESS, 0)

    def test_intro_escape_skips_to_play(self):
        g = self.game
        self.click(*O.start_btn_center())
        self.assertEqual(g.state, "intro")
        self.press(glfw.KEY_ESCAPE)
        self.assertEqual(g.state, "playing")
        self.assertTrue(g.started)
        self.assertEqual(g.elapsed, 0.0)

    def test_story_click_reveals_then_turns_page_and_skip_button_works(self):
        g = self.game
        self.click(*O.start_btn_center())
        self.assertEqual(g.state, "intro")
        self.advance(0.12)                            # typewriter is mid-page
        self.click(640, 400)                          # first click: reveal everything
        self.assertTrue(g.story_reveal)
        self.assertEqual(g.story_page, 0)
        self.click(640, 400)                          # second click: next page
        self.assertEqual(g.story_page, 1)
        self.assertFalse(g.story_reveal)
        self.assertEqual(g.story_t, 0.0)
        # the skip button (not the next button) jumps straight into the room
        self.click(962, 745)
        self.assertEqual(g.state, "playing")

    def test_story_next_works_right_after_screen_switch(self):
        g = self.game
        self.click(*O.start_btn_center())
        self.assertEqual(g.state, "intro")
        self.advance(0.12)                            # typewriter is mid-page
        g.on_screen_switch()                          # resolution / fullscreen change
        self.assertTrue(g.story_reveal)
        self.click(1120, 745)                         # single click on "继续"
        self.assertEqual(g.story_page, 1)

    def test_mashing_space_on_start_reaches_room_without_errors(self):
        """Hammering space on the title screen must never throw or wedge the UI.

        Regression: rapid space presses walk start -> every prologue page ->
        the room; each intermediate frame has to render cleanly.
        """
        g = self.game
        self.assertEqual(g.state, "start")
        for _ in range(15):
            self.press(glfw.KEY_SPACE)
            g.update(0.016)
            g.render(self.fb)
        self.assertEqual(g.state, "playing")
        # pressing space in the room is a no-op, not an error
        self.press(glfw.KEY_SPACE)
        g.update(0.016)
        g.render(self.fb)
        self.assertEqual(g.state, "playing")

    def test_ending_can_be_skipped_to_won(self):
        g = self.game
        g.reset_round("playing")
        g.seals["core"] = True
        g.seals["relay"] = True
        g.seals["pillar"] = True
        g.portal_open = 1.0
        self.click(*self.world_point("portal"))
        self.assertEqual(g.state, "ending")
        self.advance(0.2)
        self.press(glfw.KEY_SPACE)                    # reveal
        self.press(glfw.KEY_SPACE)                    # page 2
        self.assertEqual(g.story_page, 1)
        self.press(glfw.KEY_ESCAPE)                   # skip the rest
        self.assertEqual(g.state, "won")
        self.assertGreater(len(g.confetti), 50)

    def test_story_pages_are_complete_and_bilingual_safe(self):
        from prism import story as S
        from prism import font as F
        self.assertGreaterEqual(len(S.INTRO_PAGES), 3)
        self.assertGreaterEqual(len(S.ENDING_PAGES), 2)
        for page in S.INTRO_PAGES + S.ENDING_PAGES:
            self.assertTrue(page.title and page.kicker and page.caption)
            self.assertGreaterEqual(len(page.lines), 2)
            self.assertIn(page.art, S._ART)
            self.assertGreater(S.page_chars(page), 40)
            for ch in page.title + page.kicker + "".join(page.lines) + page.caption:
                if ch.strip() and not ch.isascii():
                    for scale in (2, 3, 5, 7):        # every text tier the story uses
                        self.assertIsNotNone(
                            F._cjk_glyph(ch, F.cjk_pixel_size(scale)),
                            f"missing glyph for {ch!r} at scale {scale}")
        labels = {S.next_label("intro", 0), S.next_label("intro", len(S.INTRO_PAGES) - 1),
                  S.next_label("ending", 0), S.next_label("ending", len(S.ENDING_PAGES) - 1)}
        self.assertIn("开始校准", labels)
        self.assertIn("驶向群星", labels)

    def test_won_screen_two_pages(self):
        g = self.game
        g.reset_round("won")
        self.assertEqual(g.win_page, 0)
        self.press(glfw.KEY_SPACE)
        self.assertEqual(g.win_page, 1)
        g.reset_round("won")
        self.click(640, 400)                       # any click on the emotion page advances
        self.assertEqual(g.win_page, 1)
        self.press(glfw.KEY_R)                     # on report page R restarts
        self.assertEqual(g.state, "playing")

    def test_start_screen_exit_button(self):
        g = self.game
        x, y, w, h = O.START_EXIT
        self.click(x + w / 2, y + h / 2)
        self.assertTrue(g.should_quit)

    def test_start_screen_ignores_mouse_buttons(self):
        g = self.game
        g.on_mouse_down(640, 400, button=1)
        self.assertEqual(g.state, "start")

    def test_start_screen_only_start_button_enters_game(self):
        g = self.game
        # Clicking blank areas on the title screen must not enter the game.
        for x, y in ((100, 100), (640, 400), (640, 250)):
            self.click(x, y)
            self.assertEqual(g.state, "start")
        # Only the dedicated start button enters the prologue.
        self.click(*O.start_btn_center())
        self.assertEqual(g.state, "intro")

    def test_start_screen_settings_button(self):
        g = self.game
        x, y, w, h = O.START_SETTINGS_BTN
        self.click(x + w / 2, y + h / 2)
        self.assertEqual(g.state, "settings")
        self.press(glfw.KEY_ESCAPE)
        self.assertEqual(g.state, "start")

    def test_settings_resolution_requests_are_queued_for_frame_boundary(self):
        """Display mode switches go through request_* (frame boundary) rather
        than mutating the Win32 window inside the mouse callback; mock displays
        without request_* still fall back to direct calls."""
        class FakeDisplay:
            def __init__(self, with_request=True):
                self.calls = []
                if with_request:
                    self.request_resolution = self._req_res
                    self.request_toggle_fullscreen = self._req_fs

            def _req_res(self, w, h):
                self.calls.append(("req_res", w, h))

            def _req_fs(self):
                self.calls.append(("req_fs",))

            def set_resolution(self, w, h):
                self.calls.append(("direct_res", w, h))

            def toggle_fullscreen(self):
                self.calls.append(("direct_fs",))

        for with_request, expected in ((True, [("req_res", *O.res_presets()[1]), ("req_fs",)]),
                                       (False, [("direct_res", *O.res_presets()[1]), ("direct_fs",)])):
            g = Game(self.room, display=FakeDisplay(with_request))
            g.reset_round("playing")
            g._open_settings()
            rx, ry, rw, rh = O.RES_BUTTONS[1]
            g.on_mouse_down(rx + rw / 2, ry + rh / 2, 0)
            fx, fy, fw, fh = O.SETTINGS_FS_BTN
            g.on_mouse_down(fx + fw / 2, fy + fh / 2, 0)
            self.assertEqual(g.display.calls, expected)

    def test_glview_queues_display_changes_until_applied(self):
        from prism.glview import GLView, preset_resolutions
        presets = preset_resolutions()
        v = GLView.__new__(GLView)
        v._win_size = presets[1]
        v._preset_idx = 1
        v._fullscreen = False
        v._pending_res = None
        v._pending_fs_target = None
        v._maximize_queued = False
        applied = []

        def set_res(w, h):
            applied.append(("res", w, h))
            v._win_size = (w, h)

        def toggle_fs():
            applied.append(("fs",))
            v._fullscreen = not v._fullscreen

        v.set_resolution = set_res
        v.toggle_fullscreen = toggle_fs
        v.request_cycle_resolution()
        v.request_cycle_resolution()              # two F2 presses in one frame
        self.assertEqual(applied, [])              # still only queued
        v._apply_pending()
        self.assertEqual(applied, [("res", *presets[(1 + 2) % len(presets)])])
        v.request_toggle_fullscreen()
        v._apply_pending()
        self.assertEqual(applied[-1], ("fs",))
        self.assertTrue(v._fullscreen)

    def test_fullscreen_requests_are_target_based_and_idempotent(self):
        """Rapid double toggles before the frame boundary cancel out cleanly, and
        an explicit exit-fullscreen request never toggles back ON if already windowed."""
        from prism.glview import GLView
        v = GLView.__new__(GLView)
        v.win = "fake-window"
        v._win_size = (1280, 800)
        v._fullscreen = False
        v._pending_res = None
        v._pending_fs_target = None
        v._maximize_queued = False
        calls = []
        v.toggle_fullscreen = lambda: (calls.append("toggle"),
                                       setattr(v, "_fullscreen", not v._fullscreen))
        v.request_toggle_fullscreen()
        v.request_toggle_fullscreen()             # ON then OFF before frame end
        v._apply_pending()
        self.assertEqual(calls, [])
        self.assertFalse(v._fullscreen)
        # Request exit while already windowed is a no-op (no accidental re-entry).
        v.request_set_fullscreen(False)
        v._apply_pending()
        self.assertEqual(calls, [])
        # Maximize callback only queues work; restore_window runs at frame boundary.
        v._maximize_queued = True
        v.request_set_fullscreen(True)
        with unittest.mock.patch("prism.glview.glfw.restore_window") as rw:
            v._apply_pending()
        rw.assert_called_once()
        self.assertTrue(v._fullscreen)
        self.assertFalse(v._switching)

    def test_set_resolution_while_fullscreen_applies_scale_once(self):
        from prism.glview import GLView, preset_resolutions
        presets = preset_resolutions()
        target = presets[-1]
        v = GLView.__new__(GLView)
        v.win = None
        v.fb_w, v.fb_h = 1280, 800
        v._fullscreen = True
        v._win_size = (2560, 1600)
        v._last_preset_size = presets[1]
        v._saved_window = ((0, 32), presets[1])
        v._switching = False
        scales = []
        v._apply_scale = lambda s: scales.append(s)
        v._place_in_work_area = lambda: None
        v._enable_maximize_button = lambda: None
        mode = unittest.mock.Mock(size=unittest.mock.Mock(width=2560, height=1600), refresh_rate=60)
        with unittest.mock.patch("prism.glview.os_name_is_nt", return_value=False), \
             unittest.mock.patch("prism.glview.glfw.set_window_size"), \
             unittest.mock.patch("prism.glview.glfw.set_window_monitor"), \
             unittest.mock.patch("prism.glview.glfw.get_primary_monitor", return_value="mon"), \
             unittest.mock.patch("prism.glview.glfw.get_monitor_pos", return_value=(0, 0)), \
             unittest.mock.patch("prism.glview.glfw.get_video_mode", return_value=mode), \
             unittest.mock.patch("prism.glview.glfw.get_window_size", return_value=target):
            v.set_resolution(*target)
        self.assertFalse(v._fullscreen)
        self.assertEqual(v._win_size, target)
        self.assertEqual(scales, [target[0] / v.fb_w])

    def test_escape_in_fullscreen_leaves_fullscreen_instead_of_quitting(self):
        class FullDisp:
            def __init__(self):
                self.fs = True
                self.set_to = []
            def is_fullscreen(self):
                return self.fs
            def request_set_fullscreen(self, fs):
                self.set_to.append(fs)
                self.fs = fs

        d = FullDisp()
        g = Game(self.room, display=d)
        g.reset_round("start")
        g.on_key(glfw.KEY_ESCAPE, glfw.PRESS)
        self.assertFalse(g.should_quit)
        self.assertEqual(d.set_to, [False])
        # Second ESC in windowed start screen quits as before.
        g.on_key(glfw.KEY_ESCAPE, glfw.PRESS)
        self.assertTrue(g.should_quit)
        d2 = FullDisp()
        g.reset_round("playing")
        g.display = d2
        g.on_key(glfw.KEY_ESCAPE, glfw.PRESS)
        self.assertEqual(d2.set_to, [False])
        self.assertEqual(g.state, "playing")

    def test_room_rescale_is_fast_and_matches_framebuffer_shape(self):
        from prism.raster import Framebuffer as FB
        old_global = FB.GLOBAL_SCALE
        try:
            FB.set_global_scale(1.0)
            # Best of 3 avoids flaky failures from OS CPU scheduling spikes.
            times = []
            for _ in range(3):
                room = RoomRenderer()
                t0 = time.perf_counter()
                room.rescale(2.0)
                times.append(time.perf_counter() - t0)
            dt = min(times)
            self.assertLess(dt, 1.5)              # pure NumPy bilinear (~150ms typical), never the old 1.5s+ Python stall
            self.assertEqual((room.cache.w, room.cache.h), (int(round(O.W * 2.0)), int(round(O.H * 2.0))))
            self.assertEqual(room.cache.scale, 2.0)
            self.assertEqual(room.bp_cache.scale, 2.0)
            FB.set_global_scale(2.0)      # GLView._apply_scale sets global scale before rebuild
            fb = Framebuffer(O.W, O.H)
            g = Game(room)
            g.reset_round("playing")
            g.render(fb)                          # immediate frame matches fb shape
            self.assertEqual(fb.px.shape, (room.cache.h, room.cache.w, 3))
        finally:
            FB.set_global_scale(old_global)

    def test_room_rescale_needs_no_pillow(self):
        """Resolution/fullscreen switches must resize caches without importing PIL."""
        from prism.raster import Framebuffer as FB
        old_global = FB.GLOBAL_SCALE
        old_pil = sys.modules.get("PIL")
        sys.modules["PIL"] = None
        try:
            FB.set_global_scale(1.0)
            room = RoomRenderer()
            room.rescale(1.2)
            self.assertEqual((room.cache.w, room.cache.h), (int(round(O.W * 1.2)), int(round(O.H * 1.2))))
            room.rescale(2.0)
            self.assertEqual((room.cache.w, room.cache.h), (O.W * 2, O.H * 2))
        finally:
            FB.set_global_scale(old_global)
            if old_pil is None:
                sys.modules.pop("PIL", None)
            else:
                sys.modules["PIL"] = old_pil

    def test_all_keyboard_bindings_work_and_survive_modal_transitions(self):
        """Exercise every documented key binding in every modal state so display
        or fullscreen changes can never leave a key branch unreachable."""
        g = Game(self.room)
        P = glfw.PRESS
        # Start: ENTER, KP_ENTER, SPACE all enter intro
        for k in (glfw.KEY_ENTER, glfw.KEY_KP_ENTER, glfw.KEY_SPACE):
            g.reset_round("start")
            g.on_key(k, P)
            self.assertEqual(g.state, "intro")
        # Story pages: SPACE reveals then advances; RIGHT / D / ENTER advance
        for k in (glfw.KEY_SPACE, glfw.KEY_ENTER, glfw.KEY_KP_ENTER, glfw.KEY_RIGHT, glfw.KEY_D):
            g.reset_round("start")
            g._enter_intro()
            g.on_key(k, P)   # reveal page 0
            self.assertEqual(g.story_page, 0)
            g.on_key(k, P)   # advance to page 1
            self.assertEqual(g.story_page, 1)
            # release/repeat events must be ignored
            g.on_key(k, glfw.RELEASE)
            self.assertEqual(g.story_page, 1)
        # Core modal: WASD / arrows / Q / E rotate the right axes
        g.reset_round("playing")
        g._open_core()
        for key, axis, sign in ((glfw.KEY_A, "yaw", -1), (glfw.KEY_LEFT, "yaw", -1),
                               (glfw.KEY_D, "yaw", 1), (glfw.KEY_RIGHT, "yaw", 1),
                               (glfw.KEY_W, "pitch", 1), (glfw.KEY_UP, "pitch", 1),
                               (glfw.KEY_S, "pitch", -1), (glfw.KEY_DOWN, "pitch", -1),
                               (glfw.KEY_Q, "roll", -1), (glfw.KEY_E, "roll", 1)):
            before = g.core[axis]
            g.on_key(key, P)
            self.assertAlmostEqual((g.core[axis] - before) % 360.0,
                                   (sign * CORE_STEP) % 360.0, places=4)
        # Relay modal: 1/2/3 and numpad 1/2/3 rotate mirrors 0/1/2 by 45 degrees
        g.reset_round("playing")
        g._open_relay()
        for k, idx in ((glfw.KEY_1, 0), (glfw.KEY_2, 1), (glfw.KEY_3, 2),
                       (glfw.KEY_KP_1, 0), (glfw.KEY_KP_2, 1), (glfw.KEY_KP_3, 2)):
            before = tuple(g.relay["mirrors"])
            g.on_key(k, P)
            after = tuple(g.relay["mirrors"])
            want = MIRROR_CHARS[(MIRROR_CHARS.index(before[idx]) + 1) % len(MIRROR_CHARS)]
            self.assertEqual(after[idx], want, f"relay key {k} did not rotate mirror {idx}")
            self.assertEqual(before[:idx] + before[idx + 1:], after[:idx] + after[idx + 1:])
            for _ in range(len(MIRROR_CHARS) - 1):   # full turn returns to start
                g.on_key(k, P)
            self.assertEqual(tuple(g.relay["mirrors"]), before)
        # Pillar modal: 1/2/3 and numpad 1/2/3 spin matching ring only
        g.reset_round("playing")
        g._open_pillar()
        for k, idx in ((glfw.KEY_1, 0), (glfw.KEY_2, 1), (glfw.KEY_3, 2),
                       (glfw.KEY_KP_1, 0), (glfw.KEY_KP_2, 1), (glfw.KEY_KP_3, 2)):
            r0 = list(g.pillar["rings"])
            g.on_key(k, P)
            r1 = list(g.pillar["rings"])
            self.assertNotEqual(r1[idx], r0[idx], f"pillar key {k} did not spin ring {idx}")
            for j in range(3):
                if j != idx:
                    self.assertEqual(r1[j], r0[j])
        # Global keys: H hint, TAB mode, F1 help return stack
        g.reset_round("playing")
        m0 = g.mode
        g.on_key(glfw.KEY_TAB, P)
        self.assertNotEqual(g.mode, m0)
        h0 = g.hint
        g.on_key(glfw.KEY_H, P)
        self.assertEqual(g.hint, not h0)
        # ESC closes settings and help to their origin state
        g._open_settings()
        g.on_key(glfw.KEY_ESCAPE, P)
        self.assertEqual(g.state, "playing")
        g._open_help()
        g.on_key(glfw.KEY_ESCAPE, P)
        self.assertEqual(g.state, "playing")
        # R from modal resets round into playing
        g._open_pillar()
        g.on_key(glfw.KEY_R, P)
        self.assertEqual(g.state, "playing")

    def test_pillar_needs_all_three_rings(self):
        g = self.game
        g.reset_round("playing")
        self.click(*self.world_point("pillar"))
        self.assertEqual(g.state, "pillar")
        # initial rings (1,3,0) -> target (0,1,2): spin rings 0 and 1 only
        for _ in range(3):
            self.press(glfw.KEY_1)                    # ring0: 1 -> 0
        for _ in range(2):
            self.press(glfw.KEY_2)                    # ring1: 3 -> 1
        self.assertFalse(g.seals["pillar"])           # ring2 still 0
        self.press(glfw.KEY_3)
        self.assertFalse(g.seals["pillar"])
        self.press(glfw.KEY_3)                        # ring2: 0 -> 2
        self.assertTrue(g.seals["pillar"])
        # once solved, further input is ignored
        self.press(glfw.KEY_1)
        self.assertEqual(g.pillar["rings"], [0, 1, 2])
        self.assertEqual(g.stats["ring_spins"], 7)

    def test_pillar_mouse_click_and_back(self):
        g = self.game
        g.reset_round("playing")
        self.click(*self.world_point("pillar"))
        self.assertEqual(g.state, "pillar")
        x, y, w, h = O.PILLAR_RINGS[1]
        self.click(x + w // 2, y + h // 2)
        self.assertEqual(g.pillar["rings"], [1, 0, 0])
        self.press(glfw.KEY_ESCAPE)
        self.assertEqual(g.state, "playing")
        self.assertFalse(g.seals["pillar"])
        self.click(*self.world_point("pillar"))
        self.click(O.PILLAR_BACK[0] + 4, O.PILLAR_BACK[1] + 4)
        self.assertEqual(g.state, "playing")

    # ---------------------------------------------------------------- puzzle maths
    def test_relay_solvability_enumeration(self):
        """Brute force all 64 four-angle mirror layouts: unique solution, clipped rays."""
        g = self.game
        results = {}
        for combo in itertools.product(MIRROR_CHARS, repeat=3):
            g.relay["mirrors"] = list(combo)
            tr = g.compute_trace()
            results["".join(combo)] = (tr["status"], tr["bounces"])
            # every segment must stay inside the grid rectangle (clipped)
            x0, y0, x1, y1 = O.grid_rect()
            for sx0, sy0, sx1, sy1 in tr["segments"]:
                self.assertGreaterEqual(min(sx0, sx1), x0 - 0.01)
                self.assertLessEqual(max(sx0, sx1), x1 + 0.01)
                self.assertGreaterEqual(min(sy0, sy1), y0 - 0.01)
                self.assertLessEqual(max(sy0, sy1), y1 + 0.01)
        self.assertEqual(len(results), 64)
        solved = [k for k, v in results.items() if v[0] == "solved"]
        self.assertEqual(solved, ["".join(O.SOLUTION)])
        # every failed layout leaks its clipped ray out of the grid
        for combo, (status, _bounces) in results.items():
            g.relay["mirrors"] = list(combo)
            tr = g.compute_trace()
            self.assertEqual(tr["clips"], 0 if status == "solved" else 1, combo)

    def test_initial_relay_trace_shape(self):
        g = self.game
        g.reset_round("playing")
        tr = g.relay["trace"]
        self.assertEqual(tr["status"], "exit")
        self.assertEqual(tr["clips"], 1)
        self.assertEqual(tr["bounces"], 1)
        # (0,5)->(1,5)->(2,5), bounce down, (2,6), then the clipped exit ray
        self.assertEqual(len(tr["segments"]), 4)
        # exit segment ends exactly on the grid boundary
        sx0, sy0, sx1, sy1 = tr["segments"][-1]
        self.assertTrue(abs(sx1 - 672.0) < 1e-6 or abs(sy1 - 624.0) < 1e-6 or abs(sy1 - 176.0) < 1e-6)

    def test_reflect_dir_is_an_involution(self):
        for orient in ("/", "\\"):
            for d in "RLUD":
                self.assertEqual(reflect_dir(orient, reflect_dir(orient, d)), d)
        self.assertEqual(reflect_dir("/", "R"), "U")
        self.assertEqual(reflect_dir("/", "D"), "L")
        self.assertEqual(reflect_dir("\\", "R"), "D")
        self.assertEqual(reflect_dir("\\", "L"), "U")

    def test_core_target_is_reachable_in_15_degree_steps(self):
        for axis_val in CORE_TARGET:
            steps = axis_val / CORE_STEP
            self.assertAlmostEqual(steps, round(steps))
            self.assertEqual(axis_val % CORE_STEP, 0.0)

    # ---------------------------------------------------------------- rendering
    def test_every_screen_renders_and_is_fast(self):
        g = self.game
        frames = []
        def shot(label):
            # Best of 3 avoids flaky failures from single-frame OS scheduling spikes
            # while still catching genuine multi-second rendering stalls.
            times = []
            for _ in range(3):
                t0 = time.perf_counter()
                g.render(self.fb)
                times.append(time.perf_counter() - t0)
            frames.append((label, min(times)))

        shot("start")
        # Prologue: each page's static layer is composed once and then cached, so the
        # first render of a page is warmed up untimed and the steady-state frames timed.
        self.click(*O.start_btn_center())
        self.assertEqual(g.state, "intro")
        for i in range(4):
            g.render(self.fb)                         # untimed: one-time page composition
            self.advance(0.05)
            shot(f"intro_{i + 1}")
            self.press(glfw.KEY_SPACE)                # reveal full page
            shot(f"intro_{i + 1}_reveal")
            self.press(glfw.KEY_SPACE)                # next page / enter the room
        self.assertEqual(g.state, "playing")
        shot("playing")
        self.press(glfw.KEY_TAB)
        shot("blueprint")
        self.press(glfw.KEY_H)
        shot("hint")
        self.press(glfw.KEY_TAB)
        self.press(glfw.KEY_H)
        self.click(*self.world_point("core"))
        shot("core_cold")
        shot("core_warm")
        self.advance(0.1)
        shot("core_anim")
        self.press(glfw.KEY_ESCAPE)
        self.click(*self.world_point("relay"))
        shot("relay_cold")
        shot("relay_warm")
        self.press(glfw.KEY_1)
        shot("relay_flip")
        self.press(glfw.KEY_1)
        self.press(glfw.KEY_2)
        self.press(glfw.KEY_2)
        self.press(glfw.KEY_3)
        self.press(glfw.KEY_3)
        self.advance(0.05)
        shot("relay_solved")
        self.advance(RELAY_CLOSE_TIME + 0.1)
        shot("playing_relay_done")
        self.click(*self.world_point("pillar"))
        shot("pillar_cold")
        shot("pillar_warm")
        self.press(glfw.KEY_1)
        shot("pillar_spin")
        self.press(glfw.KEY_ESCAPE)
        g.seals["core"] = True
        g.seals["pillar"] = True
        self.advance(2.0)
        shot("portal_open")
        self.click(*self.world_point("portal"))
        self.assertEqual(g.state, "ending")
        for i in range(3):
            g.render(self.fb)                         # untimed: one-time page composition
            self.advance(0.05)
            shot(f"ending_{i + 1}")
            self.press(glfw.KEY_SPACE)
            shot(f"ending_{i + 1}_reveal")
            self.press(glfw.KEY_SPACE)
        self.assertEqual(g.state, "won")
        shot("won_emotion")
        self.press(glfw.KEY_SPACE)
        self.assertEqual(g.win_page, 1)
        shot("won_cold")
        self.advance(0.2)
        shot("won_anim")
        self.press(glfw.KEY_F1)
        shot("help_cold")
        self.advance(0.1)
        shot("help_anim")
        worst = max(frames, key=lambda kv: kv[1])
        for label, dt in frames:
            self.assertLess(dt, 0.8, f"{label} took {dt*1000:.1f} ms")
        # the software rasterizer should average well under 33 ms per frame
        avg = sum(dt for _, dt in frames) / len(frames)
        self.assertLess(avg, 0.08, f"average frame {avg*1000:.1f} ms")

    def test_frame_is_not_blank(self):
        g = self.game
        g.reset_round("playing")
        g.render(self.fb)
        arr = self.fb.px
        self.assertGreater(int(arr.sum()), 1000 * 1000)
        # many distinct colours => real shading, not a flat fill
        uniq = len(set(map(tuple, arr[::8, ::8].reshape(-1, 3).tolist())))
        self.assertGreater(uniq, 60)


    def test_dynamic_overlay_error_keeps_last_complete_frame(self):
        """A mid-frame exception in draw_core_dynamic must not leave a half-drawn
        modal (missing amber wireframe, dial needle or back button) on screen."""
        from prism import overlays as O
        g = self.game
        g.reset_round("playing")
        g._open_core()
        g.render(self.fb)
        good = self.fb.px.copy()
        original = O.draw_core_dynamic
        try:
            def broken(fb, game):
                # Simulate a crash right after drawing the solid crystal, as in
                # the user's screenshot: target ghost + dials + back button lost.
                original(fb, game)
                raise RuntimeError("simulated mid-frame failure")

            O.draw_core_dynamic = broken
            with self.assertRaises(RuntimeError):
                g.render(self.fb)
            self.assertTrue((self.fb.px == good).all(), "frame must stay complete on error")
        finally:
            O.draw_core_dynamic = original
        g.render(self.fb)
        self.assertTrue((self.fb.px == good).all(), "next frame must recover cleanly")


class EndingVideoTest(unittest.TestCase):
    def setUp(self):
        self.game = Game(RoomRenderer())
        self.fb = Framebuffer(O.W, O.H)

    def tearDown(self):
        self.game.shutdown()
        EndingVideo.ENABLED = False

    def test_fallback_when_disabled_or_missing(self):
        EndingVideo.ENABLED = False
        self.game.portal_open = 1.0
        self.game._click_portal()
        self.assertEqual(self.game.state, "ending")
        EndingVideo.ENABLED = True
        self.game.video.video_path = "does-not-exist.mp4"
        self.game.portal_open = 1.0
        self.game._click_portal()
        self.assertEqual(self.game.state, "ending")

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "opencv not installed")
    def test_video_ducks_bgm_hides_ui_and_skips(self):
        EndingVideo.ENABLED = True
        self.game.bgm.volume = 0.6
        self.game.portal_open = 1.0
        self.game._click_portal()
        self.assertEqual(self.game.state, "ending_video")
        self.assertAlmostEqual(self.game.bgm.volume, 0.06, places=3)  # 10% duck
        with unittest.mock.patch.object(O, "draw_audio_bar") as bar:
            self.assertTrue(self.game.video.render_frame(self.fb, 1.0))
            bar.assert_not_called()
        self.game.on_key(glfw.KEY_ESCAPE, glfw.PRESS)
        self.assertEqual(self.game.state, "won")
        self.assertAlmostEqual(self.game.bgm.volume, 0.6, places=3)

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "opencv not installed")
    def test_repeated_frame_index_is_not_eof(self):
        """60 Hz display refreshes reuse a 30 fps frame instead of ending the film."""
        EndingVideo.ENABLED = True
        self.game.portal_open = 1.0
        self.game._click_portal()
        for _ in range(60):
            self.game.update(0.016)
            self.assertTrue(self.game.video.render_frame(self.fb, self.game.video_t))
        self.assertEqual(self.game.state, "ending_video")

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "opencv not installed")
    def test_video_auto_advances_at_eof(self):
        EndingVideo.ENABLED = True
        self.game.portal_open = 1.0
        self.game._click_portal()
        self.assertEqual(self.game.state, "ending_video")
        self.game.video_t = self.game.video.duration + 0.1
        self.game.update(0.01)
        self.assertEqual(self.game.state, "won")


if __name__ == "__main__":
    unittest.main(verbosity=2)
