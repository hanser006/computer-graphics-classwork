"""PRISM VAULT entry point.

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
    view = GLView(O.W, O.H, "PRISM VAULT // GL TEST", visible=False)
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
    parser = argparse.ArgumentParser(description="PRISM VAULT - isometric escape room on a software rasterizer")
    parser.add_argument("--gl-test", nargs="?", const=os.path.join(HERE, "docs", "screenshots", "gl_live.png"),
                        metavar="PNG", help="render one frame through OpenGL, read it back and exit")
    parser.add_argument("--windowed", action="store_true", help="play in a 1280x800 OpenGL window (default)")
    args = parser.parse_args(argv)

    try:
        import glfw  # noqa: F401
        import OpenGL  # noqa: F401
    except Exception as exc:  # pragma: no cover - depends on user environment
        print("Missing OpenGL dependencies:", exc)
        print("Install them with:  python -m pip install -r requirements.txt")
        return 1

    if args.gl_test:
        try:
            return _run_gl_test(args.gl_test)
        except Exception as exc:
            print("OpenGL test failed:", exc)
            return 2

    from prism import overlays as O
    from prism.game import Game
    from prism.glview import GLView
    from prism.raster import Framebuffer
    from prism.room import RoomRenderer

    room = RoomRenderer()
    fb = Framebuffer(O.W, O.H)
    game = Game(room)
    try:
        view = GLView(O.W, O.H, "PRISM VAULT // 棱镜密室 // 手写光栅化 × OpenGL 3.3", visible=True)
    except Exception as exc:
        print("Could not open an OpenGL 3.3 window:", exc)
        print("Make sure your GPU driver supports OpenGL 3.3 Core and run: python main.py --gl-test")
        return 2
    print("PRISM VAULT 棱镜密室 | OpenGL", view.gl_info["version"], "|", view.gl_info["renderer"])
    print("操作：鼠标点击物体/按钮 | TAB 半调/蓝图 | H 提示 | F1 手册 | R 重开 | ESC 返回")
    try:
        view.run(game, fb)
    except Exception as exc:
        print("Runtime error:", exc)
        try:
            view.close()
        except Exception:
            pass
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
