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

Variable resolution, fullscreen, in-game display settings, and stability fixes:

1. **Selectable resolution & fullscreen** — Preset resolutions (16:10) with `--res WxH` and `--fullscreen` startup options, `F2` to cycle presets, `F11` to toggle fullscreen, and a Win32 re-enabled title-bar maximize button (`prism/glview.py`, `main.py`).
2. **In-game display settings panel** — Added a `settings` state with a HUD "显示设置" button, resolution preset buttons, fullscreen toggle, and ESC/return handling (`prism/overlays.py`, `prism/game.py`, `main.py`).
3. **True resolution-scaled rendering** — `Framebuffer` supports `GLOBAL_SCALE`; the logical canvas stays `1280x800` while physical pixels scale by `s`, and every primitive (Bresenham, midpoint circle/ellipse, scanline polygon, glow, bitmap text) re-rasterizes on the physical grid for genuine sharpness instead of texture upscaling (`prism/raster.py`, `prism/font.py`, `prism/story.py`).
4. **1:1 display & work-area clamping** — Presets are capped to the monitor work area, the window/framebuffer match 1:1, all cached layers rebuild on resolution/fullscreen change, and DPI awareness is enabled before `glfw.init()` (`prism/glview.py`, `main.py`).
5. **Interaction & stability fixes** — Exception-safe GLFW callback guards, removal of redundant `poll_events()`, single-frame exception recovery with `blueprint`->`halftone` fallback, framebuffer coordinate/color normalization, CRLF `play.bat`, and a fix for the freeze after resolution switch (`_apply_scale()` now assigns the rebuilt framebuffer back to `self.fb`) (`prism/glview.py`, `prism/raster.py`, `play.bat`).
6. **Transparent line overdraw at high scale** — `_bresenham()` alpha branch called public `blend_pixel()`, double-scaling physical coordinates and drawing stray lines/borders over the story text; switched to `_blend_pixel()` (`prism/raster.py`).
7. **Maximize button after resolution/fullscreen changes** — `set_window_monitor()` rebuilds the Win32 style and clears `WS_MAXIMIZEBOX`; re-enabled the title-bar maximize button in `set_resolution()` and on fullscreen exit so fullscreen stays clickable (`prism/glview.py`).
8. **Title-screen display settings & explicit start button** — Added a "显示设置" button on the title screen to change resolution/fullscreen before playing, and made entering the game require clicking the dedicated start button instead of anywhere on the screen (`prism/overlays.py`, `prism/game.py`, `tests/test_gameplay.py`).
