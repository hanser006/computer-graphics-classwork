"""Game state machine, puzzle rules and input handling for UNFADED LIGHTCONE."""
from __future__ import annotations

import math
import random

import glfw

from . import overlays as O
from . import story as S
from . import theme as T
from .audio import BGM
from .video import EndingVideo
from .overlays import (
    AUDIO_SLIDER, AUDIO_TOGGLE, CORE_BACK, HELP_BTN, HELP_CLOSE, PILL_RECTS, RELAY_BACK, RELAY_GRID,
    MIRROR_CELLS, MIRROR_ORIENTS, SOLUTION, SOURCE_CELL, RECEIVER_CELL, BLOCK_CELLS, START_BTN, START_EXIT,
    WIN_AGAIN, WIN_TITLE, WIN_EXIT, WIN_RECORD, WIN_EMOTION_BACK,
    SETTINGS_BTN, SETTINGS_CLOSE, SETTINGS_FS_BTN, RES_BUTTONS, START_SETTINGS_BTN,
    PILLAR_BACK, PILLAR_RINGS, PILLAR_TARGET,
    cell_center, grid_rect, mirror_center, point_in_circle, point_in_rect,
)
from .raster import Framebuffer, clip_line_cohen_sutherland

CORE_TARGET = (60.0, 330.0, 45.0)  # yaw, pitch, roll (degrees, mod 360)
CORE_STEP = 15.0
CORE_TOL = 7.5
CORE_LOCK_TIME = 1.15
RELAY_CLOSE_TIME = 1.6
PILLAR_CLOSE_TIME = 1.0
PILLAR_START = (1, 3, 0)            # initial rune indices, top / middle / bottom
MIRROR_CHARS = MIRROR_ORIENTS   # four 45-degree steps: \ -> | -> / -> —
DIRS = {"R": (1, 0), "D": (0, 1), "L": (-1, 0), "U": (0, -1)}


def _axis_err(cur: float, tgt: float) -> float:
    return ((cur - tgt + 180.0) % 360.0) - 180.0


def reflect_dir(orient: str, d: str) -> str:
    if orient == "/":
        return {"R": "U", "U": "R", "L": "D", "D": "L"}[d]
    if orient == "\\":
        return {"R": "D", "D": "R", "L": "U", "U": "L"}[d]
    if orient == "|":
        # Vertical mirror: retroreflect an east/west ray; a north/south ray runs parallel.
        return {"R": "L", "L": "R", "U": "U", "D": "D"}[d]
    if orient == "—":
        # Horizontal mirror: retroreflect a north/south ray; east/west runs parallel.
        return {"U": "D", "D": "U", "R": "R", "L": "L"}[d]
    return d


class Game:
    def __init__(self, room=None, display=None):
        self.room = room
        self.display = display  # GLView-like display controller (resolution / fullscreen)
        self.time = 0.0
        self.mode = "halftone"
        self.hint = False
        self.mouse = (640.0, 400.0)
        self.should_quit = False
        self.confetti_rng = random.Random(7)
        self.bgm = BGM()
        self.video = EndingVideo()
        self.video_t = 0.0
        self.dragging_volume = False
        self._scratch: Framebuffer | None = None
        self.reset_round("start")

    # ------------------------------------------------------------------ state
    def reset_round(self, state: str = "playing") -> None:
        self.state = state
        self.help_return = "start"
        self.settings_return = "playing"
        self.started = (state != "start")
        self.elapsed = 0.0
        self.seals = {"core": False, "relay": False, "pillar": False}
        self.core = {
            "yaw": 0.0, "pitch": 0.0, "roll": 0.0, "target": CORE_TARGET,
            "lock_timer": 0.0, "just_solved": False,
        }
        self.relay = {
            "mirrors": ["\\", "\\", "/"], "solution": list(SOLUTION),
            "flips": 0, "flash": [0.0, 0.0, 0.0], "trace": None,
            "close_timer": 0.0, "just_solved": False,
        }
        self.pillar = {
            "rings": list(PILLAR_START), "target": tuple(PILLAR_TARGET),
            "spins": 0, "flash": [0.0, 0.0, 0.0],
            "close_timer": 0.0, "just_solved": False,
        }
        self.portal_open = 0.0
        self.win_page = 0
        self.story_page = 0
        self.story_t = 0.0
        self.story_reveal = False
        self.stats = {"core_steps": 0, "mirror_flips": 0, "ring_spins": 0}
        self.toast = None
        self.toast_t = 0.0
        self.confetti = []
        self.ui_epoch = getattr(self, "ui_epoch", 0) + 1
        self.ui_cache = None
        self.ui_key = None
        self.hover = None
        self.hover_button = None
        self.hover_mirror = None
        self.hover_ring = None
        self.compute_trace()
        self._update_hover()

    def _enter_play(self) -> None:
        self.state = "playing"
        self.started = True
        self.elapsed = 0.0
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    # ------------------------------------------------------------------ story
    def _story_pages(self):
        return S.INTRO_PAGES if self.state == "intro" else S.ENDING_PAGES

    def _enter_intro(self) -> None:
        self.bgm.start()
        self.state = "intro"
        self.started = False
        self.story_page = 0
        self.story_t = 0.0
        self.story_reveal = False
        self.toast = None
        self.toast_t = 0.0
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    def _enter_ending_video(self) -> None:
        """Play the ending film; fall back to the three illustrated pages."""
        if not self.video.open():
            self._enter_ending()
            return
        self.state = "ending_video"
        self.video_t = 0.0
        self.hover = None
        self.hover_button = None
        self.hover_mirror = None
        self.dragging_volume = False
        self.bgm.duck(0.10)
        self.video.play_audio()

    def _finish_video(self) -> None:
        self.video.stop_audio()
        self.video.close()
        self.bgm.unduck()
        self._win()

    def shutdown(self) -> None:
        self.video.stop_audio()
        self.video.close()
        self.bgm.unduck()
        self.bgm.stop()

    def _enter_ending(self) -> None:
        self.dragging_volume = False
        self.state = "ending"
        self.story_page = 0
        self.story_t = 0.0
        self.story_reveal = False
        self.hover = None
        self.hover_button = None
        self.hover_mirror = None
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    def _story_advance(self) -> None:
        if self.state not in ("intro", "ending"):
            return
        pages = self._story_pages()
        if not pages:
            return
        self.story_page = max(0, min(self.story_page, len(pages) - 1))
        page = pages[self.story_page]
        total = S.page_chars(page)
        if not self.story_reveal and self.story_t * S.CPS < total:
            self.story_reveal = True          # first click: reveal the whole page
            return
        if self.story_page < len(pages) - 1:
            self.story_page += 1
            self.story_t = 0.0
            self.story_reveal = False
            self.ui_epoch += 1
            self.ui_cache = None
            self._update_hover()
        elif self.state == "intro":
            self._enter_play()
        else:
            self._win()

    def on_screen_switch(self) -> None:
        """Called when resolution/fullscreen changes and framebuffers rebuild.

        Finishes the current story page's typewriter so the next "继续" click
        turns the page immediately instead of being consumed by reveal-first.
        """
        self.ui_cache = None
        self.ui_key = None
        self.ui_epoch += 1
        if self.state in ("intro", "ending"):
            self.story_reveal = True

    def _story_skip(self) -> None:
        if self.state == "intro":
            self._enter_play()
        elif self.state == "ending":
            self._win()

    def _win(self) -> None:
        self.dragging_volume = False
        self.state = "won"
        self.win_page = 0
        self.hover = None
        self.hover_button = None
        self.hover_mirror = None
        rng = self.confetti_rng
        colors = [T.CYAN, T.CYAN_BRIGHT, T.AMBER, T.AMBER_BRIGHT, T.CREAM_LIGHT, T.CORAL_LIGHT]
        # lanes keep stardust in the margins around the victory panel
        lanes = [(8, 170, 0, 796), (1110, 1272, 0, 796), (200, 1080, 4, 94), (200, 1080, 704, 796)]
        self.confetti = []
        for _ in range(96):
            x0, x1, y0, y1 = rng.choice(lanes)
            self.confetti.append({
                "x": rng.uniform(x0, x1), "y": rng.uniform(y0, y1),
                "vx": rng.uniform(-22, 22), "vy": rng.uniform(38, 105),
                "rot": rng.uniform(0, 360), "vr": rng.uniform(-170, 170),
                "size": rng.uniform(4, 8.5), "color": rng.choice(colors),
                "shape": rng.randrange(3), "lane": (x0, x1, y0, y1),
                "tw": rng.uniform(0.0, 6.283),
            })
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    def notify(self, text: str, duration: float = 3.0) -> None:
        self.toast = text
        self.toast_t = float(duration)

    # ------------------------------------------------------------------ relay logic
    def compute_trace(self) -> dict:
        """Trace the beam cell by cell; mirror flips change the path."""
        gx, gy = SOURCE_CELL
        d = "R"
        segments: list[tuple[float, float, float, float]] = []
        bounces = 0
        clips = 0
        status = "routing"
        visited: set[tuple[tuple[int, int], str]] = set()
        _x0, _y0, _cell, cols, rows = RELAY_GRID
        rect = grid_rect()
        for _ in range(160):
            if (gx, gy) == RECEIVER_CELL:
                status = "solved"
                break
            if (gx, gy) in BLOCK_CELLS:
                status = "blocked"
                break
            if (gx, gy) in MIRROR_CELLS:
                idx = MIRROR_CELLS.index((gx, gy))
                nd = reflect_dir(self.relay["mirrors"][idx], d)
                if nd != d:
                    bounces += 1
                d = nd
            key = ((gx, gy), d)
            if key in visited:
                status = "loop"
                break
            visited.add(key)
            ngx, ngy = gx + DIRS[d][0], gy + DIRS[d][1]
            cx0, cy0 = cell_center(gx, gy)
            if not (0 <= ngx < cols and 0 <= ngy < rows):
                # Raw ray would leave the grid: clip it against the grid rectangle.
                raw_x, raw_y = cell_center(ngx, ngy)
                far_x = cx0 + (raw_x - cx0) * 10.0
                far_y = cy0 + (raw_y - cy0) * 10.0
                clipped = clip_line_cohen_sutherland(cx0, cy0, far_x, far_y, *rect)
                if clipped is not None:
                    segments.append(clipped)
                    clips += 1
                status = "exit"
                break
            cx1, cy1 = cell_center(ngx, ngy)
            segments.append((cx0, cy0, cx1, cy1))
            gx, gy = ngx, ngy
        trace = {"segments": segments, "bounces": bounces, "clips": clips, "status": status}
        self.relay["trace"] = trace
        return trace

    def toggle_mirror(self, index: int) -> None:
        """Rotate one mirror 45 degrees clockwise (four angles per full turn)."""
        if self.seals["relay"] or not (0 <= index < 3):
            return
        cur = self.relay["mirrors"][index]
        step = MIRROR_CHARS.index(cur) if cur in MIRROR_CHARS else 0
        self.relay["mirrors"][index] = MIRROR_CHARS[(step + 1) % len(MIRROR_CHARS)]
        self.relay["flash"][index] = 1.0
        self.relay["flips"] += 1
        self.stats["mirror_flips"] += 1
        trace = self.compute_trace()
        if trace["status"] == "solved":
            self.seals["relay"] = True
            self.relay["close_timer"] = RELAY_CLOSE_TIME
            self.relay["just_solved"] = True
            self.hover_mirror = None

    # ------------------------------------------------------------------ core logic
    def core_step(self, axis: str, delta: float) -> None:
        if self.state != "core" or self.seals["core"] or self.core["lock_timer"] > 0:
            return
        self.core[axis] = (self.core[axis] + delta) % 360.0
        self.stats["core_steps"] += 1
        ty, tp, tr = self.core["target"]
        if (abs(_axis_err(self.core["yaw"], ty)) < CORE_TOL and
                abs(_axis_err(self.core["pitch"], tp)) < CORE_TOL and
                abs(_axis_err(self.core["roll"], tr)) < CORE_TOL):
            self.seals["core"] = True
            self.core["lock_timer"] = CORE_LOCK_TIME
            self.core["just_solved"] = True

    # ------------------------------------------------------------------ pillar logic
    def spin_ring(self, index: int) -> None:
        """Cycle one prism ring through the four rune colours."""
        if self.seals["pillar"] or not (0 <= index < 3):
            return
        from . import theme as T
        n = len(T.PILLAR_COLORS)
        self.pillar["rings"][index] = (self.pillar["rings"][index] + 1) % n
        self.pillar["flash"][index] = 1.0
        self.pillar["spins"] += 1
        self.stats["ring_spins"] += 1
        if tuple(self.pillar["rings"]) == tuple(self.pillar["target"]):
            self.seals["pillar"] = True
            self.pillar["close_timer"] = PILLAR_CLOSE_TIME
            self.pillar["just_solved"] = True
            self.hover_ring = None

    # ------------------------------------------------------------------ transitions
    def _open_core(self) -> None:
        self.state = "core"
        self.ui_epoch += 1
        self.ui_cache = None
        self.toast = None
        self.toast_t = 0.0
        self.core["lock_timer"] = 0.0
        self.core["just_solved"] = False
        self._update_hover()

    def _seals_done(self) -> int:
        return int(self.seals["core"]) + int(self.seals["relay"]) + int(self.seals["pillar"])

    def _notify_seal(self, text: str) -> None:
        if self._seals_done() >= 3:
            self.notify("三项校准完成 // 跃迁车门已开启", 3.6)
        else:
            self.notify(text, 3.2)

    def _close_core(self) -> None:
        just = self.core["just_solved"]
        self.core["just_solved"] = False
        self.core["lock_timer"] = 0.0
        self.state = "playing"
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()
        if just:
            self._notify_seal("校准一完成 // 跃迁引擎已就绪")

    def _open_relay(self) -> None:
        self.state = "relay"
        self.ui_epoch += 1
        self.ui_cache = None
        self.toast = None
        self.toast_t = 0.0
        self.relay["close_timer"] = 0.0
        self.relay["just_solved"] = False
        if not self.seals["relay"]:
            self.compute_trace()
        self._update_hover()

    def _close_relay(self) -> None:
        just = self.relay["just_solved"]
        self.relay["just_solved"] = False
        self.relay["close_timer"] = 0.0
        self.state = "playing"
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()
        if just:
            self._notify_seal("校准二完成 // 星轨信标已全亮")

    def _open_pillar(self) -> None:
        self.state = "pillar"
        self.ui_epoch += 1
        self.ui_cache = None
        self.toast = None
        self.toast_t = 0.0
        self.pillar["close_timer"] = 0.0
        self.pillar["just_solved"] = False
        self._update_hover()

    def _close_pillar(self) -> None:
        just = self.pillar["just_solved"]
        self.pillar["just_solved"] = False
        self.pillar["close_timer"] = 0.0
        self.state = "playing"
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()
        if just:
            self._notify_seal("校准三完成 // 星海滤镜已归位")

    def _open_help(self) -> None:
        if self.state == "help":
            return
        self.help_return = self.state
        self.state = "help"
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    def _close_help(self) -> None:
        if self.state != "help":
            return
        self.state = self.help_return
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    def _open_settings(self) -> None:
        if self.state == "settings":
            return
        self.settings_return = self.state
        self.state = "settings"
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    def _close_settings(self) -> None:
        if self.state != "settings":
            return
        self.state = self.settings_return
        self.ui_epoch += 1
        self.ui_cache = None
        self._update_hover()

    def _click_portal(self) -> None:
        if self.portal_open >= 0.95:
            self._enter_ending_video()
            return
        if self.seals["core"] and self.seals["relay"] and self.seals["pillar"]:
            self.notify("跃迁车门正在充能……", 2.0)
        else:
            done = self._seals_done()
            self.notify(f"跃迁车门未解锁 // 已完成 {done}/3 项校准", 2.4)

    # ------------------------------------------------------------------ update
    def update(self, dt: float) -> None:
        dt = max(0.0, min(0.1, float(dt)))
        self.time += dt
        if self.toast_t > 0:
            self.toast_t = max(0.0, self.toast_t - dt)
            if self.toast_t == 0:
                self.toast = None
        if self.state in ("playing", "core", "relay", "pillar"):
            self.elapsed += dt
        if self.state in ("intro", "ending"):
            self.story_t += dt
        if self.state == "ending_video":
            self.video_t += dt
            if self.video_t >= self.video.duration:
                self._finish_video()
                return
        for i in range(3):
            if self.relay["flash"][i] > 0:
                self.relay["flash"][i] = max(0.0, self.relay["flash"][i] - dt / 0.35)
            if self.pillar["flash"][i] > 0:
                self.pillar["flash"][i] = max(0.0, self.pillar["flash"][i] - dt / 0.35)
        if self.seals["core"] and self.seals["relay"] and self.seals["pillar"] and self.state not in ("start", "won"):
            self.portal_open = min(1.0, self.portal_open + dt / 1.6)
        if self.state == "core" and self.core["lock_timer"] > 0:
            self.core["lock_timer"] = max(0.0, self.core["lock_timer"] - dt)
            if self.core["lock_timer"] == 0.0:
                self._close_core()
        if self.state == "relay" and self.relay["close_timer"] > 0:
            self.relay["close_timer"] = max(0.0, self.relay["close_timer"] - dt)
            if self.relay["close_timer"] == 0.0:
                self._close_relay()
        if self.state == "pillar" and self.pillar["close_timer"] > 0:
            self.pillar["close_timer"] = max(0.0, self.pillar["close_timer"] - dt)
            if self.pillar["close_timer"] == 0.0:
                self._close_pillar()
        if self.state == "won":
            rng = self.confetti_rng
            for p in self.confetti:
                x0, x1, y0, y1 = p["lane"]
                p["x"] += p["vx"] * dt
                p["y"] += p["vy"] * dt
                p["vy"] = min(150.0, p["vy"] + 24.0 * dt)
                p["rot"] += p["vr"] * dt
                if p["x"] < x0:
                    p["x"] = x1
                elif p["x"] > x1:
                    p["x"] = x0
                if p["y"] > y1:
                    p["y"] = y0 - rng.uniform(4, 18)
                    p["x"] = rng.uniform(x0, x1)

    # ------------------------------------------------------------------ hover
    def _update_hover(self) -> None:
        x, y = self.mouse
        self.hover = None
        self.hover_button = None
        self.hover_mirror = None
        self.hover_ring = None
        if self.state == "ending_video":
            return
        if self.state not in ("ending", "won"):
            if point_in_rect(x, y, AUDIO_TOGGLE):
                self.hover_button = "bgm_toggle"
                return
            if point_in_rect(x, y, AUDIO_SLIDER):
                self.hover_button = "bgm_slider"
                return
        if self.state in ("intro", "ending"):
            if point_in_rect(x, y, S.STORY_NEXT):
                self.hover_button = "story_next"
            elif point_in_rect(x, y, S.STORY_SKIP):
                self.hover_button = "story_skip"
            elif (self.state == "ending" and self.story_page == len(S.ENDING_PAGES) - 1
                  and point_in_rect(x, y, S.STORY_EXIT)):
                self.hover_button = "story_exit"
            return
        if self.state == "start":
            if point_in_rect(x, y, START_BTN):
                self.hover_button = "start_enter"
            elif point_in_rect(x, y, START_SETTINGS_BTN):
                self.hover_button = "start_settings"
            elif point_in_rect(x, y, START_EXIT):
                self.hover_button = "start_exit"
            return
        if self.state == "playing":
            for key in PILL_RECTS:
                if point_in_rect(x, y, PILL_RECTS[key]):
                    self.hover_button = f"pill_{key}"
                    return
            if point_in_rect(x, y, SETTINGS_BTN):
                self.hover_button = "settings"
                return
            if point_in_circle(x, y, *HELP_BTN):
                self.hover_button = "help"
                return
            P = self.room.P if self.room is not None else None
            if P is None:
                return
            cx, cy = P.project(10.2, 3.6, 3.65)
            rx, ry = P.project(1.9, 7.5, 2.25)
            px, py = P.project(0.0, 4.6, 3.25)
            kx, ky = P.project(4.2, 3.0, 2.4)
            if point_in_circle(x, y, cx, cy + 8, 82):
                self.hover = "core"
            elif point_in_circle(x, y, rx, ry, 64):
                self.hover = "relay"
            elif point_in_circle(x, y, kx, ky, 84):
                self.hover = "pillar"
            elif point_in_circle(x, y, px, py, 104):
                self.hover = "portal"
            return
        if self.state == "core":
            if point_in_rect(x, y, CORE_BACK):
                self.hover_button = "core_back"
            return
        if self.state == "relay":
            if point_in_rect(x, y, RELAY_BACK):
                self.hover_button = "relay_back"
                return
            if not self.seals["relay"]:
                for i in range(3):
                    mx, my = mirror_center(i)
                    if point_in_circle(x, y, mx, my, 34):
                        self.hover_mirror = i
                        break
            return
        if self.state == "pillar":
            if point_in_rect(x, y, PILLAR_BACK):
                self.hover_button = "pillar_back"
                return
            if not self.seals["pillar"]:
                for i in range(3):
                    if point_in_rect(x, y, PILLAR_RINGS[i]):
                        self.hover_ring = i
                        break
            return
        if self.state == "help":
            if point_in_rect(x, y, HELP_CLOSE):
                self.hover_button = "help_close"
            return
        if self.state == "settings":
            for i, rect in enumerate(RES_BUTTONS):
                if point_in_rect(x, y, rect):
                    self.hover_button = f"res_{i}"
                    return
            if point_in_rect(x, y, SETTINGS_FS_BTN):
                self.hover_button = "settings_fs"
            elif point_in_rect(x, y, SETTINGS_CLOSE):
                self.hover_button = "settings_close"
            return
        if self.state == "won":
            if self.win_page == 0:
                if point_in_rect(x, y, WIN_EMOTION_BACK):
                    self.hover_button = "win_emotion_back"
                else:
                    self.hover_button = "win_record"
                return
            if point_in_rect(x, y, WIN_AGAIN):
                self.hover_button = "win_again"
            elif point_in_rect(x, y, WIN_TITLE):
                self.hover_button = "win_title"
            elif point_in_rect(x, y, WIN_EXIT):
                self.hover_button = "win_exit"

    # ------------------------------------------------------------------ input
    def on_mouse_move(self, x: float, y: float) -> None:
        self.mouse = (max(0.0, min(O.W - 1.0, float(x))), max(0.0, min(O.H - 1.0, float(y))))
        self._update_hover()

    def _set_volume_from_x(self, x: float) -> None:
        _sx, _sy, sw, _sh = AUDIO_SLIDER
        track_x, track_w = _sx + 40, sw - 52
        self.bgm.set_volume((x - track_x) / max(1.0, float(track_w)))

    def on_mouse_up(self, x: float, y: float, button: int = 0) -> None:
        if button == 0:
            if self.dragging_volume:
                self._set_volume_from_x(x)
            self.dragging_volume = False
            self.on_mouse_move(x, y)

    def on_mouse_down(self, x: float, y: float, button: int = 0) -> None:
        if button != 0:
            return
        self.on_mouse_move(x, y)
        if self.state == "ending_video":
            self._finish_video()
            return
        if self.hover_button == "bgm_toggle":
            self.bgm.toggle()
            return
        if self.hover_button == "bgm_slider":
            self._set_volume_from_x(x)
            self.dragging_volume = True
            return
        if self.state == "start":
            if self.hover_button == "start_settings":
                self._open_settings()
            elif self.hover_button == "start_enter":
                self._enter_intro()
            elif self.hover_button == "start_exit":
                self.shutdown()
                self.should_quit = True
        elif self.state in ("intro", "ending"):
            if self.hover_button == "story_exit":
                self.bgm.stop()
                self.should_quit = True
            elif self.hover_button == "story_skip":
                self._story_skip()
            else:
                self._story_advance()
        elif self.state == "playing":
            if self.hover_button and self.hover_button.startswith("pill_"):
                key = self.hover_button[5:]
                if key == "hint":
                    self.hint = not self.hint
                else:
                    self.mode = key
                self._update_hover()
            elif self.hover_button == "settings":
                self._open_settings()
            elif self.hover_button == "help":
                self._open_help()
            elif self.hover == "core":
                self._open_core()
            elif self.hover == "relay":
                self._open_relay()
            elif self.hover == "pillar":
                self._open_pillar()
            elif self.hover == "portal":
                self._click_portal()
        elif self.state == "core":
            if self.hover_button == "core_back" and self.core["lock_timer"] <= 0:
                self._close_core()
        elif self.state == "relay":
            if self.hover_button == "relay_back":
                self._close_relay()
            elif self.hover_mirror is not None and not self.seals["relay"]:
                idx = self.hover_mirror
                self.toggle_mirror(idx)
                self._update_hover()
        elif self.state == "pillar":
            if self.hover_button == "pillar_back":
                self._close_pillar()
            elif self.hover_ring is not None and not self.seals["pillar"]:
                idx = self.hover_ring
                self.spin_ring(idx)
                self._update_hover()
        elif self.state == "help":
            if self.hover_button == "help_close":
                self._close_help()
        elif self.state == "settings":
            if self.hover_button and self.hover_button.startswith("res_"):
                idx = int(self.hover_button[4:])
                presets = O.res_presets()
                if 0 <= idx < len(presets) and self.display is not None:
                    req = getattr(self.display, "request_resolution", None)
                    if req is not None:
                        req(*presets[idx])
                    else:
                        self.display.set_resolution(*presets[idx])
            elif self.hover_button == "settings_fs" and self.display is not None:
                req = getattr(self.display, "request_toggle_fullscreen", None)
                if req is not None:
                    req()
                else:
                    self.display.toggle_fullscreen()
            elif self.hover_button == "settings_close":
                self._close_settings()
        elif self.state == "won":
            if self.win_page == 0:
                if self.hover_button == "win_emotion_back":
                    self.reset_round("start")
                else:
                    self.win_page = 1
                    self.ui_epoch += 1
                    self.ui_cache = None
                    self._update_hover()
            elif self.hover_button == "win_again":
                self.reset_round("playing")
            elif self.hover_button == "win_title":
                self.reset_round("start")
            elif self.hover_button == "win_exit":
                self.bgm.stop()
                self.should_quit = True

    def on_key(self, key: int, action: int, mods: int = 0) -> None:
        if action != glfw.PRESS:
            return
        if self.state == "ending_video":
            if key in (glfw.KEY_ESCAPE, glfw.KEY_SPACE, glfw.KEY_ENTER, glfw.KEY_KP_ENTER):
                self._finish_video()
            return
        if self.state == "won" and self.win_page == 0:
            if key in (glfw.KEY_SPACE, glfw.KEY_ENTER, glfw.KEY_KP_ENTER):
                self.win_page = 1
                self.ui_epoch += 1
                self.ui_cache = None
                self._update_hover()
                return
        # Global keys
        if key == glfw.KEY_F1:
            if self.state == "help":
                self._close_help()
            else:
                self._open_help()
            return
        if self.state in ("intro", "ending"):
            if key in (glfw.KEY_SPACE, glfw.KEY_ENTER, glfw.KEY_KP_ENTER, glfw.KEY_RIGHT, glfw.KEY_D):
                self._story_advance()
            elif key == glfw.KEY_ESCAPE:
                self._story_skip()
            return
        if key == glfw.KEY_TAB:
            self.mode = "blueprint" if self.mode == "halftone" else "halftone"
            return
        if key == glfw.KEY_H:
            self.hint = not self.hint
            return
        if key == glfw.KEY_R:
            self.reset_round("playing")
            return
        if key == glfw.KEY_ESCAPE:
            # In fullscreen, ESC on the title screen or in the room exits fullscreen
            # first — never quits the whole game from the title screen by surprise.
            disp = self.display
            if (self.state in ("start", "playing") and disp is not None
                    and getattr(disp, "is_fullscreen", None) is not None and disp.is_fullscreen()):
                req = getattr(disp, "request_set_fullscreen", None)
                if req is not None:
                    req(False)
                else:
                    disp.toggle_fullscreen()
                return
            if self.state == "start":
                self.should_quit = True
            elif self.state == "help":
                self._close_help()
            elif self.state == "settings":
                self._close_settings()
            elif self.state == "core":
                if self.core["lock_timer"] <= 0:
                    self._close_core()
            elif self.state == "relay":
                self._close_relay()
            elif self.state == "pillar":
                self._close_pillar()
            elif self.state == "playing":
                self._open_help()
            elif self.state == "won":
                self.reset_round("start")
            return
        if self.state == "start":
            if key in (glfw.KEY_ENTER, glfw.KEY_KP_ENTER, glfw.KEY_SPACE):
                self._enter_intro()
            return
        if self.state == "won":
            if key in (glfw.KEY_ENTER, glfw.KEY_KP_ENTER, glfw.KEY_SPACE):
                self.reset_round("playing")
            return
        if self.state == "core":
            if key in (glfw.KEY_A, glfw.KEY_LEFT):
                self.core_step("yaw", -CORE_STEP)
            elif key in (glfw.KEY_D, glfw.KEY_RIGHT):
                self.core_step("yaw", CORE_STEP)
            elif key in (glfw.KEY_W, glfw.KEY_UP):
                self.core_step("pitch", CORE_STEP)
            elif key in (glfw.KEY_S, glfw.KEY_DOWN):
                self.core_step("pitch", -CORE_STEP)
            elif key == glfw.KEY_Q:
                self.core_step("roll", -CORE_STEP)
            elif key == glfw.KEY_E:
                self.core_step("roll", CORE_STEP)
            return
        if self.state == "relay":
            mapping = {glfw.KEY_1: 0, glfw.KEY_2: 1, glfw.KEY_3: 2,
                       glfw.KEY_KP_1: 0, glfw.KEY_KP_2: 1, glfw.KEY_KP_3: 2}
            if key in mapping and not self.seals["relay"]:
                self.toggle_mirror(mapping[key])
                self._update_hover()
            return
        if self.state == "pillar":
            mapping = {glfw.KEY_1: 0, glfw.KEY_2: 1, glfw.KEY_3: 2,
                       glfw.KEY_KP_1: 0, glfw.KEY_KP_2: 1, glfw.KEY_KP_3: 2}
            if key in mapping and not self.seals["pillar"]:
                self.spin_ring(mapping[key])
                self._update_hover()
            return

    # ------------------------------------------------------------------ render
    def _ui_key(self):
        solved = False
        if self.state in ("relay", "pillar"):
            solved = bool(self.seals.get(self.state))
        page = self.story_page if self.state in ("intro", "ending") else 0
        return (self.ui_epoch, self.state, solved, page, self.win_page if self.state == "won" else 0)

    def _ensure_ui_cache(self) -> None:
        key = self._ui_key()
        if self.ui_cache is not None and self.ui_key == key:
            return
        # Reuse the existing cached framebuffer on page turns: avoids allocating
        # a fresh 6.9 MB buffer (and GC churn) on every story transition.
        cache = self.ui_cache
        if cache is None or cache.scale != Framebuffer.GLOBAL_SCALE:
            cache = Framebuffer(O.W, O.H)
        else:
            cache.clear((0, 0, 0))
        if self.state in ("intro", "ending"):
            pages = S.INTRO_PAGES if self.state == "intro" else S.ENDING_PAGES
            idx = min(self.story_page, len(pages) - 1)
            S.build_story(cache, pages[idx], idx, len(pages), self.state)
        else:
            if self.room is not None:
                self.room.render(cache, self)
            builder = {
                "start": O.build_start, "core": O.build_core, "relay": O.build_relay,
                "pillar": O.build_pillar,
                "help": O.build_help, "won": O.build_win, "settings": O.build_settings,
            }[self.state]
            builder(cache, self)
        self.ui_cache = cache
        self.ui_key = key

    def _scratch_fb(self, fb: Framebuffer) -> Framebuffer:
        """Scratch framebuffer for transactional dynamic-overlay rendering."""
        if self._scratch is None or self._scratch.w != fb.w or self._scratch.h != fb.h:
            self._scratch = Framebuffer(O.W, O.H, scale=fb.scale)
        return self._scratch

    def render(self, fb: Framebuffer) -> None:
        if self.state == "ending_video":
            # Pure video: no HUD, no audio bar, no skip button.
            if not self.video.render_frame(fb, self.video_t):
                self._finish_video()
            return
        if self.state in ("intro", "ending", "start", "core", "relay", "pillar", "help", "won", "settings"):
            self._ensure_ui_cache()
            # Render dynamic elements into a scratch frame first.  A single
            # failing glyph/primitive must never leave a half-drawn modal
            # (missing amber wireframe, dial needle or button label) on screen.
            work = self._scratch_fb(fb)
            work.copy_from(self.ui_cache)
            if self.state in ("intro", "ending"):
                pages = self._story_pages()
                idx = min(self.story_page, len(pages) - 1)
                S.draw_story_dynamic(work, self, pages[idx], idx, len(pages), self.state)
            else:
                dynamic = {
                    "start": O.draw_start_dynamic, "core": O.draw_core_dynamic, "relay": O.draw_relay_dynamic,
                    "pillar": O.draw_pillar_dynamic,
                    "help": O.draw_help_dynamic, "won": O.draw_win_dynamic, "settings": O.draw_settings_dynamic,
                }[self.state]
                dynamic(work, self)
            fb.copy_from(work)
            O.draw_audio_bar(fb, self)
            return
        if self.room is not None:
            self.room.render(fb, self)
        if self.state == "playing":
            O.draw_hud(fb, self)
        O.draw_audio_bar(fb, self)
