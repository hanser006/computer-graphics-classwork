# computer-graphics-classwork

The classwork of HNUST 24 (GIS)1.

This repository collects my Computer Graphics course project: **PRISM VAULT**, an isometric escape-room puzzle game rendered entirely by hand-written rasterization algorithms, with OpenGL 3.3 used only to display the final framebuffer.

---

## Project: PRISM VAULT

> No graphics-library primitives are used. Every pixel of a 1280×800 RGB8 framebuffer is produced by software rasterization; OpenGL 3.3 does exactly one thing — upload that framebuffer as a texture onto a fullscreen quad.

![Algorithm Board](cgs/prism-vault/docs/screenshots/00_algorithms.png)

### Main Features

- **Hand-written software rasterizer**: Bresenham lines (with width and rounded caps), midpoint circle / ellipse, ET+AET scanline polygon fill (concave polygons and vertical gradients), 5×7 bitmap font ROM plus cached Chinese glyphs.
- **2D clipping**: Cohen–Sutherland, Liang–Barsky, and Sutherland–Hodgman.
- **3D geometry & transforms**: cuboids, regular n-gonal prisms, regular icosahedron; 3×3 and 4×4 homogeneous matrices, Euler angles, isometric orthographic projection, back-face culling, Lambert diffuse shading, painter's algorithm.
- **Isometric escape-room scene**: dusk seascape window, breathing glass wall sconces, wall paneling, dust motes, warm/cool light pools, vignette, and a dynamic portal / crystal / light relay.
- **Two puzzles**:
  1. *Aether Core* — rotate the crystal on yaw/pitch/roll (`A/D`, `W/S`, `Q/E`) until all three axes align.
  2. *Light Relay* — flip three mirrors (`1`, `2`, `3`) to guide a beam onto the receiver.
- **Story & UI**: 4-page prologue, 3-page epilogue and an ending summary, with 7 illustrations drawn purely from primitives (no image assets); title screen, HUD, hint system, survival manual, blueprint/halftone mode toggle.
- **Controls**: mouse click to interact; `TAB` toggle halftone/blueprint, `H` hint, `F1` manual, `R` restart, `ESC` back/skip.
- **Quality assurance**: 51 automated unit tests plus an OpenGL readback verification (`--gl-test`).

### Repository Layout

```
cgs/
├── README.md                 # Detailed project documentation (Chinese)
└── prism-vault/
    ├── main.py               # Entry point (game / --gl-test / --windowed)
    ├── play.bat              # One-click Windows launcher
    ├── requirements.txt
    ├── prism/                # Rasterizer, transforms, font, meshes, room, story, UI, game, OpenGL view
    ├── tests/                # 51 automated tests
    ├── tools/                # Screenshot generator
    └── docs/                 # Gameplay guide and screenshots
```

### Quick Start

Requires Python 3.10+, `numpy`, `Pillow`, `PyOpenGL`, `glfw`, and an OpenGL 3.3 Core capable GPU driver.

```bash
cd cgs/prism-vault
pip install -r requirements.txt
python main.py                       # launch the game (or double-click play.bat)
python main.py --gl-test             # render one frame and verify OpenGL readback
python -m unittest discover -s tests # run 51 automated tests
```

---

## Changelog

### 2026-12-24 — Author: hanser006

Stability fixes for the interactive loop and launcher:

1. **Crash on `TAB` mode switch (GLFW callback boundary)** — Uncaught Python exceptions raised inside GLFW input callbacks could cross the C boundary and silently terminate the process (exit code 3, no traceback). Wrapped all input callbacks (`on_key`, `on_cursor`, `on_mouse`) with exception-safe guards in `prism/glview.py`.
2. **Callback re-entrancy** — `GLView.present()` called `glfw.poll_events()` a second time per frame on top of `GLView.run()`, risking re-entrant callbacks. Removed the redundant poll in `prism/glview.py`.
3. **Unhandled single-frame render exceptions** — `GLView.run()` now catches per-frame exceptions, prints a traceback, keeps the window alive, and falls back from `blueprint` to `halftone` mode instead of exiting (`prism/glview.py`).
4. **Framebuffer index / color overflow** — `Framebuffer._bresenham()` and `Framebuffer.blend_pixel()` in `prism/raster.py` now coerce coordinates to `int` and normalize colors to three uint8-safe channels, preventing `IndexError` / `OverflowError` during blueprint portal rendering.
5. **Launcher immediate exit on double-click** — `play.bat` line endings normalized to CRLF and failure handling improved so errors are shown instead of closing instantly.

### 2026-12-24 (part 2) — Author: hanser006

Variable resolution, fullscreen, and in-game display settings:

1. **Selectable resolution & fullscreen** — Added `RES_PRESETS` (16:10) with `--res WxH` and `--fullscreen` startup options, `F2` to cycle presets, and `F11` to toggle fullscreen (`prism/glview.py`, `main.py`).
2. **Aspect-preserving letterbox & exact mouse mapping** — Framebuffer is letterboxed into any window size; `to_fb()` maps cursor coordinates back to logical `1280x800` with zero error (`prism/glview.py`).
3. **Title-bar maximize button** — Re-enabled `WS_MAXIMIZEBOX` via Win32 while keeping drag-resize disabled; clicking maximize switches to true fullscreen (`prism/glview.py`).
4. **In-game display settings panel** — Added a `settings` state with a HUD "显示设置" button, resolution preset buttons, fullscreen toggle, and ESC/return handling (`prism/overlays.py`, `prism/game.py`, `main.py`).

### 2026-12-24 (part 3) — Author: hanser006

True high-resolution rasterization (replacing texture upscaling) and freeze fix:

1. **Real resolution-scaled rendering** — `Framebuffer` now supports `GLOBAL_SCALE`; logical canvas stays `1280x800` while physical pixels scale by `s`, and every primitive (Bresenham, midpoint circle/ellipse, scanline polygon, glow, bitmap text) re-rasterizes on the physical grid for genuine sharpness (`prism/raster.py`, `prism/font.py`, `prism/story.py`).
2. **1:1 display & work-area clamping** — Presets are capped to the monitor work area and the window/framebuffer match 1:1; DPI awareness enabled before `glfw.init()` so coordinates stay consistent (`prism/glview.py`, `main.py`).
3. **Rebuild on resolution change** — `rebuild()` recreates the framebuffer and all cached layers at the new scale on preset/fullscreen change (`main.py`, `prism/glview.py`).
4. **Freeze after resolution switch** — `_apply_scale()` now assigns the rebuilt framebuffer back to `self.fb`; previously stale `view.fb` caused a per-frame broadcast `ValueError` that froze the screen (`prism/glview.py`).
