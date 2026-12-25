"""UNFADED LIGHTCONE entry point.

Usage:
    python main.py                 play the game (OpenGL 3.3 window)
    python main.py --gl-test       render one frame through OpenGL and read it back
    python main.py --windowed      explicit alias for the normal game
"""
from __future__ import annotations

import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _enable_dpi_awareness() -> None:
    """Make window/work-area coordinates consistent under Windows DPI scaling."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor v2
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


import ctypes  # noqa: E402
_enable_dpi_awareness()


def _run_gl_test(out_path: str) -> int:
    from prism import overlays as O
    from prism.game import Game
    from prism.glview import GLView
    from prism.raster import Framebuffer
    from prism.room import RoomRenderer

    room = RoomRenderer()
    fb = Framebuffer(O.W, O.H)
    game = Game(room)
    game.reset_round("playing")
    game.hint = True
    game.update(0.6)
    view = GLView(O.W, O.H, "UNFADED LIGHTCONE // GL TEST", visible=False)
    print("OpenGL:", view.gl_info["version"], "|", view.gl_info["renderer"], "| GLSL", view.gl_info["glsl"])
    game.render(fb)
    view.present(fb, swap=False)
    img = view.grab(front=False)
    from OpenGL.GL import glGetError
    err = glGetError()
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    from PIL import Image
    Image.fromarray(img, "RGB").save(out_path)
    # sanity: the readback must contain the warm room, not just a cleared buffer
    warm = int(((img[:, :, 0] > 120) & (img[:, :, 1] > 60)).sum())
    print(f"glGetError={err}  readback={img.shape[1]}x{img.shape[0]}  warm_pixels={warm}  saved={out_path}")
    view.close()
    return 0 if err == 0 and warm > 50000 else 2


def main(argv=None) -> int:
    # Dump a native stack trace to stderr if the interpreter dies inside a C
    # extension (GLFW/OpenGL), so a hard crash leaves a readable diagnostic.
    try:
        import faulthandler
        faulthandler.enable()
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="UNFADED LIGHTCONE - isometric observation car on a software rasterizer")
    parser.add_argument("--gl-test", nargs="?", const=os.path.join(HERE, "docs", "screenshots", "gl_live.png"),
                        metavar="PNG", help="render one frame through OpenGL, read it back and exit")
    parser.add_argument("--windowed", action="store_true", help="play in a fixed-size OpenGL window (default)")
    parser.add_argument("--res", metavar="WxH", default="1280x800",
                        help="preset window resolution: 960x600, 1280x800, 1600x1000, 1920x1200, 2560x1600")
    parser.add_argument("--fullscreen", action="store_true", help="start in fullscreen mode")
    args = parser.parse_args(argv)

    try:
        import glfw  # noqa: F401
        import OpenGL  # noqa: F401
    except Exception as exc:  # pragma: no cover - depends on user environment
        print("Missing OpenGL dependencies:", exc)
        print("Run src/play.bat to auto-create a project .venv (Python 3.10+, 3.12 recommended).")
        print("Manual install:  python -m pip install -r requirements.txt")
        return 1

    if args.gl_test:
        try:
            return _run_gl_test(args.gl_test)
        except Exception as exc:
            print("OpenGL test failed:", exc)
            return 2

    from prism import overlays as O
    from prism.game import Game
    from prism.glview import GLView, preset_resolutions
    from prism.raster import Framebuffer
    from prism.room import RoomRenderer
    presets = preset_resolutions()
    try:
        win_w, win_h = (int(v) for v in args.res.lower().split("x"))
    except ValueError:
        print("Invalid --res format; use WxH, e.g. 1280x800")
        return 2
    if (win_w, win_h) not in presets:
        print("Unsupported resolution; choose from:", ", ".join(f"{w}x{h}" for w, h in presets))
        return 2

    state = {"room": None, "game": None, "fb": None}

    def rebuild(scale: float) -> Framebuffer:
        """Allocate a framebuffer at the new render scale without stalling the window.

        Static room caches stay on the same RoomRenderer: rescale() upscales them
        immediately (milliseconds) and re-rasterizes natively in the background,
        instead of blocking every fullscreen/resolution switch for seconds.
        """
        if state["room"] is not None:
            state["room"].rescale(scale)
        else:
            state["room"] = RoomRenderer()
        state["fb"] = Framebuffer(O.W, O.H)
        game = state["game"]
        if game is not None:
            game.room = state["room"]
            game.on_screen_switch()
        return state["fb"]

    state["room"] = RoomRenderer()
    state["fb"] = Framebuffer(O.W, O.H)
    view = None
    try:
        view = GLView(O.W, O.H, "UNFADED LIGHTCONE // 未烬光锥 // 手写光栅化 × OpenGL 3.3",
                      visible=True, win_size=(win_w, win_h), rebuild=rebuild)
        if args.fullscreen:
            view.toggle_fullscreen()
    except Exception as exc:
        print("Could not open an OpenGL 3.3 window:", exc)
        print("Make sure your GPU driver supports OpenGL 3.3 Core and run: python main.py --gl-test")
        return 2
    game = Game(state["room"], display=view)
    state["game"] = game
    print("未烬光锥 UNFADED LIGHTCONE | OpenGL", view.gl_info["version"], "|", view.gl_info["renderer"])
    print("分辨率：", f"{win_w}x{win_h}", "| F2 切换预设分辨率 | F11 全屏切换")
    print("操作：鼠标点击物体/按钮 | TAB 星海/航图 | H 提示 | F1 手册 | R 重开 | ESC 返回")
    try:
        view.run(game, state["fb"])
    except Exception as exc:
        print("Runtime error:", exc)
        import traceback
        traceback.print_exc()
        try:
            view.close()
        except Exception:
            pass
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
