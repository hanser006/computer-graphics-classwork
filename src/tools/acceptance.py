"""Headless end-to-end acceptance run: title -> prologue -> all three seals ->
portal -> epilogue -> summary -> replay.  Every screen is rendered and every
state transition asserted through the public input API.

Run:  python tools/acceptance.py
"""
from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import glfw  # noqa: E402

from prism import overlays as O  # noqa: E402
from prism import theme as T  # noqa: E402
from prism.game import Game, PILLAR_START  # noqa: E402
from prism.raster import Framebuffer  # noqa: E402
from prism.room import (  # noqa: E402
    CORE_XY, CORE_Z, PILLAR_XY, PILLAR_Z, PORTAL_Y, PORTAL_Z, RELAY_XY, RELAY_Z, RoomRenderer,
)
from prism.transform import IsoProjector  # noqa: E402
from prism.video import EndingVideo  # noqa: E402

EndingVideo.ENABLED = False  # acceptance always checks the static epilogue fallback


def main() -> int:
    P = IsoProjector(680.0, 300.0, 42.0)
    room = RoomRenderer()
    game = Game(room)
    fb = Framebuffer(O.W, O.H)
    steps: list[str] = []

    def advance(seconds: float) -> None:
        # Deterministic fixed-step advance (wall-clock loops would advance less
        # game time than requested whenever a frame render takes longer).
        for _ in range(max(1, int(round(seconds / 0.016)))):
            game.update(0.016)
            game.render(fb)

    def press(key: int) -> None:
        game.on_key(key, glfw.PRESS)
        game.update(0.016)
        game.render(fb)

    def click_world(x: float, y: float, z: float) -> None:
        lx, ly = P.project(x, y, z)
        game.on_mouse_down(lx, ly)
        game.update(0.016)
        game.render(fb)

    def ok(name: str) -> None:
        steps.append(name)
        print(f"  PASS  {name}")

    # 1. Title screen
    game.reset_round("start")
    advance(0.1)
    assert game.state == "start"
    ok("title screen renders")

    # 2. Prologue: 4 pages, reveal + advance with Space
    press(glfw.KEY_ENTER)
    assert game.state == "intro"
    for page in range(4):
        advance(0.05)
        assert game.story_page == page
        press(glfw.KEY_SPACE)          # reveal
        assert game.story_reveal is True
        press(glfw.KEY_SPACE)          # next page / enter room
    assert game.state == "playing", game.state
    ok("prologue 4 pages -> room")

    # 3. HUD modes & help
    press(glfw.KEY_TAB); assert game.mode == "blueprint"
    advance(0.05)
    press(glfw.KEY_TAB); assert game.mode == "halftone"
    press(glfw.KEY_H); assert game.hint is True
    press(glfw.KEY_H); assert game.hint is False
    press(glfw.KEY_F1); assert game.state == "help"
    advance(0.05)
    press(glfw.KEY_F1); assert game.state == "playing"
    ok("blueprint / hint / manual toggle")

    # 4. Seal 1: Aether Core
    click_world(*CORE_XY, CORE_Z)
    assert game.state == "core"
    for _ in range(4):
        press(glfw.KEY_D)
    for _ in range(2):
        press(glfw.KEY_S)
    for _ in range(3):
        press(glfw.KEY_E)
    assert game.seals["core"] is True
    advance(1.4)
    assert game.state == "playing"
    ok("seal 1: Aether Core")

    # 5. Seal 2: Light Relay (4 angles, 2 rotations per mirror)
    click_world(*RELAY_XY, RELAY_Z)
    assert game.state == "relay"
    for k in (glfw.KEY_1, glfw.KEY_2, glfw.KEY_3):
        press(k)
        assert game.seals["relay"] is False
        press(k)
    assert game.seals["relay"] is True
    advance(1.8)
    assert game.state == "playing"
    ok("seal 2: Light Relay (6 rotations)")

    # 6. Seal 3: Prism Pillar
    click_world(*PILLAR_XY, PILLAR_Z)
    assert game.state == "pillar"
    n = len(T.PILLAR_COLORS)
    for i, k in enumerate((glfw.KEY_1, glfw.KEY_2, glfw.KEY_3)):
        for _ in range((O.PILLAR_TARGET[i] - PILLAR_START[i]) % n):
            press(k)
    assert game.seals["pillar"] is True
    advance(1.2)
    assert game.state == "playing"
    ok("seal 3: Prism Pillar")

    # 7. Portal opens and leads to epilogue
    advance(1.8)
    assert game.portal_open >= 0.99
    click_world(0.0, PORTAL_Y, PORTAL_Z)
    assert game.state == "ending"
    ok("portal opens -> epilogue")

    # 8. Epilogue: 3 pages -> victory summary
    for page in range(3):
        advance(0.05)
        assert game.story_page == page
        press(glfw.KEY_SPACE)
        press(glfw.KEY_SPACE)
    assert game.state == "won" and game.win_page == 0, game.state
    advance(0.2)
    ok("epilogue 3 pages -> emotional page")

    # 9. Two-page summary -> replay
    press(glfw.KEY_SPACE)
    assert game.win_page == 1
    ok("emotional page -> voyage log")
    press(glfw.KEY_R)
    assert game.state == "playing"
    assert game.seals == {"core": False, "relay": False, "pillar": False}
    advance(0.1)
    ok("replay resets all seals")

    # 10. Settings overlay from title
    game.reset_round("start")
    click_world_settings = (O.START_SETTINGS_BTN[0] + O.START_SETTINGS_BTN[2] / 2,
                            O.START_SETTINGS_BTN[1] + O.START_SETTINGS_BTN[3] / 2)
    game.on_mouse_down(*click_world_settings)
    game.update(0.016)
    game.render(fb)
    assert game.state == "settings"
    press(glfw.KEY_ESCAPE)
    assert game.state == "start"
    ok("display settings overlay")

    print(f"ACCEPTANCE PASS: {len(steps)}/{len(steps)} steps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
