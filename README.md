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
