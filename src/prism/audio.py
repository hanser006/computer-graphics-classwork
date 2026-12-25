"""Optional looping background music (pygame/SDL2 mixer).

Audio failures never affect gameplay: if pygame or an audio device is missing,
BGM becomes a no-op with ``available = False``.  User preferences (on/off and
volume) are persisted as a small JSON file under the user profile.
"""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BGM_NAMES = ("下一站.mp3", "下一站.flac")


def find_bgm() -> str | None:
    roots = (
        os.path.join(HERE, "..", "..", "bgm"),   # cgs/bgm (local course layout)
        os.path.join(HERE, "..", "bgm"),         # src/bgm (portable layout)
        os.path.join(os.getcwd(), "bgm"),
    )
    for root in roots:
        for name in BGM_NAMES:
            path = os.path.abspath(os.path.join(root, name))
            if os.path.isfile(path):
                return path
    return None


def _config_path() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "UnfadedLightcone", "bgm.json")


def _load_config() -> tuple[bool, float]:
    try:
        with open(_config_path(), encoding="utf-8") as f:
            data = json.load(f)
        return bool(data.get("enabled", True)), max(0.0, min(1.0, float(data.get("volume", 0.55))))
    except Exception:
        return True, 0.55


def _save_config(enabled: bool, volume: float) -> None:
    try:
        path = _config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"enabled": enabled, "volume": round(volume, 3)}, f)
    except Exception:
        pass


class BGM:
    def __init__(self, path: str | None = None) -> None:
        self.path = path or find_bgm()
        self.enabled, self.volume = _load_config()
        self.available = False
        self.started = False
        self._mixer = None
        self._ducked_from: float | None = None

    def _ensure_mixer(self) -> bool:
        if self.available:
            return True
        if not self.path:
            return False
        try:
            os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
            pygame.mixer.music.load(self.path)
            pygame.mixer.music.set_volume(self.volume)
            self._mixer = pygame.mixer
            self.available = True
            return True
        except Exception:
            self.available = False
            return False

    def start(self) -> None:
        """Begin looping BGM; called when the player clicks 开始."""
        if not self._ensure_mixer():
            return
        try:
            self._mixer.music.play(-1)
            self.started = True
            if not self.enabled:
                self._mixer.music.pause()
        except Exception:
            self.available = False

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        _save_config(self.enabled, self.volume)
        if self.available and self._mixer is not None:
            try:
                if self.enabled:
                    if self.started and not self._mixer.music.get_busy():
                        self._mixer.music.unpause()
                    elif not self.started:
                        self.start()
                else:
                    self._mixer.music.pause()
            except Exception:
                pass
        return self.enabled

    def set_volume(self, value: float, persist: bool = True) -> None:
        self.volume = max(0.0, min(1.0, float(value)))
        if persist:
            _save_config(self.enabled, self.volume)
        if self.available and self._mixer is not None:
            try:
                self._mixer.music.set_volume(self.volume)
            except Exception:
                pass

    def duck(self, factor: float = 0.10) -> None:
        """Temporarily lower BGM without changing the saved user preference."""
        if self._ducked_from is None:
            self._ducked_from = self.volume
        self.set_volume(self._ducked_from * max(0.0, min(1.0, float(factor))), persist=False)

    def unduck(self) -> None:
        if self._ducked_from is not None:
            self.set_volume(self._ducked_from, persist=False)
            self._ducked_from = None

    def stop(self) -> None:
        if self.available and self._mixer is not None:
            try:
                self._mixer.music.stop()
            except Exception:
                pass
        self.started = False
