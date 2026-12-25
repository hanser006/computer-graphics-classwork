# computer-graphics-classwork

The classwork of HNUST 24 (GIS)1.

This repository collects my Computer Graphics course project: **UNFADED LIGHTCONE**（未烬光锥）, an isometric observation-car puzzle game rendered entirely by hand-written rasterization algorithms, with OpenGL 3.3 used only to display the final framebuffer.

---

## Project: UNFADED LIGHTCONE

> No graphics-library primitives are used. Every pixel of a 1280×800 RGB8 framebuffer is produced by software rasterization; OpenGL 3.3 does exactly one thing — upload that framebuffer as a texture onto a fullscreen quad.

![Algorithm Board](src/docs/screenshots/00_algorithms.png)

### Main Features

- **Hand-written software rasterizer**: Bresenham lines (with width and rounded caps), midpoint circle / ellipse, ET+AET scanline polygon fill (concave polygons and vertical gradients), 5×7 bitmap font ROM plus an offline pre-baked Chinese glyph atlas (`prism/glyphs.dat`).
- **2D clipping**: Cohen–Sutherland, Liang–Barsky, and Sutherland–Hodgman.
- **3D geometry & transforms**: cuboids, regular n-gonal prisms, regular icosahedron; 3×3 and 4×4 homogeneous matrices, Euler angles, isometric orthographic projection, back-face culling, Lambert diffuse shading, painter's algorithm.
- **Isometric observation-car scene**: star-sea window with curved star trails and a ringed planet, breathing glass wall sconces, wood panelling, stardust drifting up-right, cool/warm light pools, vignette, and a dynamic portal / crystal / light relay / prism pillar.
- **Three puzzles (three start-up calibrations before the jump gate opens)**:
  1. *Jump Engine (Aether Core)* — rotate the crystal on yaw/pitch/roll (`A/D`, `W/S`, `Q/E`) until all three axes align.
  2. *Star-trail Beacon (Light Relay)* — rotate three mirrors in 45° steps (`1`/`2`/`3` or click; four angles `\ | / —`, two rotations per mirror from the start) to guide a beam onto the receiver.
  3. *Star-sea Filter (Prism Pillar)* — spin three rune rings (`1`/`2`/`3` or click) around the central column to match the wall pennant order (cyan / amber / cream); rings wrap around the shaft with proper front/back occlusion.
- **Story & UI**: 4-page prologue and 3-page epilogue set on the Astral Express observation car (a red-haired navigator's repair log, a hand-pour coffee cup, an old star chart and the final three calibrations), plus the summary page *Next Stop: The Stars*, with 7 illustrations drawn purely from primitives (no image assets); simplified title screen (icon cards + start/display-settings buttons), HUD with three calibration badges, hint system, survival manual, star-sea / star-chart mode toggle, clean sci-fi chamfered panels, enlarged story navigation buttons, and a dynamic remark on the summary page based on total calibration steps.
- **Controls**: mouse click to interact; `TAB` toggle star-sea/star-chart, `H` hint, `F1` manual, `F2` resolution, `F11` fullscreen, `R` restart, `ESC` leave fullscreen first (in fullscreen on title/room) or back/skip. IME stays in English mode on the game window so hotkeys are never swallowed by Chinese candidate popups.
- **Audio & ending video**: BGM `src/bgm/下一站.mp3` starts on "开始" with a top-right on/off switch and draggable volume slider (persisted); the portal opens a 35.67 s ending film `src/bgm/启行.mp4` (UI-free, BGM ducked to 10%, skippable) with automatic fallback to the 3-page epilogue, then a two-page victory: emotional landing *Next Stop: The Stars* and engineering voyage log.
- **Quality assurance**: 78 automated unit tests, an 11-step headless acceptance run, plus an OpenGL readback verification (`--gl-test`).

### Repository Layout

All game source lives in **`src/`** (see [`src/README.md`](src/README.md) for full Chinese technical documentation and [`src/docs/玩法介绍.md`](src/docs/玩法介绍.md) for the gameplay guide):

```
├── README.md                 # Project overview (this file); full log in CHANGELOG.md
├── CHANGELOG.md              # Complete dated development log
└── src/                      # Project source root
    ├── README.md             # Detailed project documentation (Chinese)
    ├── main.py               # Entry point (game / --gl-test / --windowed)
    ├── play.bat              # One-click Windows launcher
    ├── requirements.txt
    ├── prism/                # Rasterizer, transforms, font, room, story, UI, audio, video, game, OpenGL view, glyphs.dat
    ├── bgm/                  # BGM (下一站.mp3), ending video (启行.mp4) and extracted audio track
    ├── tests/                # 78 automated tests
    ├── tools/                # Screenshot, glyph-atlas and full-flow acceptance scripts
    └── docs/                 # Gameplay guide and screenshots
```

### Quick Start

Requires Python 3.10+ (3.12 recommended), `numpy`, `PyOpenGL`, `glfw`, `pygame` (BGM/video audio) and `opencv-python-headless` (ending video), plus an OpenGL 3.3 Core capable GPU driver (`Pillow` is used only by dev tools and tests; gameplay never loads it). Double-click `src/play.bat`: it auto-creates a project `.venv` via `py -3.12` when system Python lacks dependencies, so you do not depend on the PATH `python` (which may be 3.7/3.14).

```bash
cd src
pip install -r requirements.txt
python main.py                       # launch the game (or double-click play.bat)
python main.py --gl-test             # render one frame and verify OpenGL readback
python -m unittest discover -s tests # run 78 automated tests
python tools/acceptance.py             # run full end-to-end acceptance flow
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the complete dated development log.
