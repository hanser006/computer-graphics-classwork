"""Optional ending video played through the existing software framebuffer.

OpenCV decodes frames; a pre-extracted audio track is played via pygame.mixer.
If the video or its codec is unavailable, the game falls back to the three
illustrated epilogue pages.  No UI is drawn while the video plays.
"""
from __future__ import annotations

import os

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO_NAMES = ("启行.mp4", "ending.mp4")
AUDIO_NAMES = ("启行_audio.mp3", "ending_audio.mp3", "ending_audio.wav")


def _find(names: tuple[str, ...]) -> str | None:
    roots = (
        os.path.join(HERE, "..", "..", "bgm"),   # cgs/bgm
        os.path.join(HERE, "..", "bgm"),         # src/bgm
        os.path.join(os.getcwd(), "bgm"),
    )
    for root in roots:
        for name in names:
            path = os.path.abspath(os.path.join(root, name))
            if os.path.isfile(path):
                return path
    return None


class EndingVideo:
    ENABLED = True  # tests / acceptance turn this off to exercise the static fallback

    def __init__(self, video_path: str | None = None, audio_path: str | None = None) -> None:
        self.video_path = video_path or _find(VIDEO_NAMES)
        self.audio_path = audio_path or _find(AUDIO_NAMES)
        self.cap = None
        self.cv2 = None
        self.sound = None
        self.duration = 0.0
        self.fps = 30.0
        self.available = False
        self._frame_idx = -1
        self._last_bgr = None
        self._first_frame = True

    def open(self) -> bool:
        if not self.ENABLED or not self.video_path:
            return False
        try:
            import cv2
            cap = cv2.VideoCapture(self.video_path)
            if not cap.isOpened():
                return False
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            self.fps = fps if fps > 0 else 30.0
            self.duration = (count / self.fps) if count > 0 else 35.67
            self.cap = cap
            self.cv2 = cv2
            self.available = True
            self._frame_idx = -1
            self._last_bgr = None
            self._first_frame = True
            self._load_audio()
            return True
        except Exception:
            self.close()
            return False

    def _load_audio(self) -> None:
        if not self.audio_path:
            return
        try:
            os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
            self.sound = pygame.mixer.Sound(self.audio_path)
        except Exception:
            self.sound = None

    def play_audio(self) -> None:
        if self.sound is not None:
            try:
                self.sound.play()
            except Exception:
                pass

    def stop_audio(self) -> None:
        if self.sound is not None:
            try:
                self.sound.stop()
            except Exception:
                pass

    def _frame_at(self, target: int):
        # Display refresh (60 Hz) is faster than the film (30 fps): reuse the
        # current frame instead of treating "no new frame" as EOF.
        if target == self._frame_idx and self._last_bgr is not None:
            return self._last_bgr
        if target < self._frame_idx:
            self.cap.set(self.cv2.CAP_PROP_POS_FRAMES, 0)
            self._frame_idx = -1
        # Pure forward sequential decode.  Seeking into H.264 P/B frames with
        # CAP_PROP_POS_FRAMES uses the wrong reference picture and produces
        # ghosted / double-exposure frames at scene transitions.
        while self._frame_idx < target:
            ok, bgr = self.cap.read()
            if not ok:
                return None
            self._frame_idx += 1
            self._last_bgr = bgr
        return self._last_bgr

    def render_frame(self, fb, elapsed: float) -> bool:
        """Draw one letterboxed frame into the framebuffer; False at EOF."""
        if not self.available or self.cap is None:
            return False
        try:
            bgr = self._frame_at(max(0, int(float(elapsed) * self.fps)))
            if bgr is None:
                return False
            rgb = self.cv2.cvtColor(bgr, self.cv2.COLOR_BGR2RGB)
            sh, sw = rgb.shape[:2]
            fit = min(fb.w / float(sw), fb.h / float(sh))
            vw, vh = max(1, int(round(sw * fit))), max(1, int(round(sh * fit)))
            x0, y0 = (fb.w - vw) // 2, (fb.h - vh) // 2
            if (vw, vh) != (sw, sh):
                # INTER_CUBIC balances sharpness and ringing: Lanczos4's negative
                # lobes create halo / double-edge artefacts on high-contrast H.264
                # transitions (bright train windows against dark space).
                interp = self.cv2.INTER_CUBIC if vw > sw else self.cv2.INTER_AREA
                rgb = self.cv2.resize(rgb, (vw, vh), interpolation=interp)
            if getattr(self, "_first_frame", False):
                fb.px[:] = (8, 8, 22)     # clear the previous room frame once
                self._first_frame = False
            else:
                # Only clear the letterbox bars; the video region is fully
                # overwritten with an opaque assignment (no alpha blending).
                if y0:
                    fb.px[:y0] = (8, 8, 22)
                if y0 + vh < fb.h:
                    fb.px[y0 + vh:] = (8, 8, 22)
                if x0:
                    fb.px[y0:y0 + vh, :x0] = (8, 8, 22)
                if x0 + vw < fb.w:
                    fb.px[y0:y0 + vh, x0 + vw:] = (8, 8, 22)
            fb.px[y0:y0 + vh, x0:x0 + vw] = rgb
            return True
        except Exception:
            return False

    def close(self) -> None:
        self.stop_audio()
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
        self.cap = None
        self.cv2 = None
        self.sound = None
        self.available = False
        self._frame_idx = -1
        self._last_bgr = None
        self._first_frame = True
