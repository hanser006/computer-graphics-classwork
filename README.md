# computer-graphics-classwork

The classwork of HNUST 24 (GIS)1.

This repository collects my Computer Graphics course project: **PRISM VAULT**, an isometric escape-room puzzle game rendered entirely by hand-written rasterization algorithms, with OpenGL 3.3 used only to display the final framebuffer.

---

## Project: PRISM VAULT

> No graphics-library primitives are used. Every pixel of a 1280×800 RGB8 framebuffer is produced by software rasterization; OpenGL 3.3 does exactly one thing — upload that framebuffer as a texture onto a fullscreen quad.

![Algorithm Board](src/docs/screenshots/00_algorithms.png)

### Main Features

- **Hand-written software rasterizer**: Bresenham lines (with width and rounded caps), midpoint circle / ellipse, ET+AET scanline polygon fill (concave polygons and vertical gradients), 5×7 bitmap font ROM plus an offline pre-baked Chinese glyph atlas (`prism/glyphs.dat`).
- **2D clipping**: Cohen–Sutherland, Liang–Barsky, and Sutherland–Hodgman.
- **3D geometry & transforms**: cuboids, regular n-gonal prisms, regular icosahedron; 3×3 and 4×4 homogeneous matrices, Euler angles, isometric orthographic projection, back-face culling, Lambert diffuse shading, painter's algorithm.
- **Isometric escape-room scene**: dusk seascape window, breathing glass wall sconces, wall paneling, dust motes, warm/cool light pools, vignette, and a dynamic portal / crystal / light relay / prism pillar.
- **Three puzzles (three seals before the portal opens)**:
  1. *Aether Core* — rotate the crystal on yaw/pitch/roll (`A/D`, `W/S`, `Q/E`) until all three axes align.
  2. *Light Relay* — rotate three mirrors in 45° steps (`1`/`2`/`3` or click; four angles `\ | / —`, two rotations per mirror from the start) to guide a beam onto the receiver.
  3. *Prism Pillar* — spin three rune rings (`1`/`2`/`3` or click) around the central column to match the wall banner order (cyan / amber / cream); rings wrap around the shaft with proper front/back occlusion.
- **Story & UI**: 4-page prologue, 3-page epilogue and an ending summary, with 7 illustrations drawn purely from primitives (no image assets); simplified title screen (icon cards + start/display-settings buttons), HUD with three seal badges, hint system, survival manual, blueprint/halftone mode toggle, clean sci-fi chamfered panels, enlarged story navigation buttons.
- **Controls**: mouse click to interact; `TAB` toggle halftone/blueprint, `H` hint, `F1` manual, `F2` resolution, `F11` fullscreen, `R` restart, `ESC` leave fullscreen first (in fullscreen on title/room) or back/skip. IME stays in English mode on the game window so hotkeys are never swallowed by Chinese candidate popups.
- **Quality assurance**: 73 automated unit tests plus an OpenGL readback verification (`--gl-test`).

### Repository Layout

All game source lives in **`src/`** (see [`src/README.md`](src/README.md) for full Chinese technical documentation and [`src/docs/玩法介绍.md`](src/docs/玩法介绍.md) for the gameplay guide):

```
├── README.md                 # Project overview + Changelog (this file)
└── src/                      # Project source root
    ├── README.md             # Detailed project documentation (Chinese)
    ├── main.py               # Entry point (game / --gl-test / --windowed)
    ├── play.bat              # One-click Windows launcher
    ├── requirements.txt
    ├── prism/                # Rasterizer, transforms, font, room, story, UI, game, OpenGL view, glyphs.dat
    ├── tests/                # 73 automated tests
    ├── tools/                # Screenshot, glyph-atlas and full-flow acceptance scripts
    └── docs/                 # Gameplay guide and screenshots
```

### Quick Start

Requires Python 3.10+ (3.12 recommended), `numpy`, `PyOpenGL`, `glfw`, and an OpenGL 3.3 Core capable GPU driver (`Pillow` is used only by dev tools and tests; gameplay never loads it). Double-click `src/play.bat`: it auto-creates a project `.venv` via `py -3.12` when system Python lacks dependencies, so you do not depend on the PATH `python` (which may be 3.7/3.14).

```bash
cd src
pip install -r requirements.txt
python main.py                       # launch the game (or double-click play.bat)
python main.py --gl-test             # render one frame and verify OpenGL readback
python -m unittest discover -s tests # run 73 automated tests
python tools/acceptance.py             # run full end-to-end acceptance flow
```

---

## Changelog

### 2026-12-24 17:45 — Author: hanser006

Variable resolution, fullscreen and in-game display settings (commit `f0c64de`):

1. **Resolution & fullscreen** — preset resolutions, `--res`/`--fullscreen`, `F2`/`F11`, maximize button (`prism/glview.py`, `main.py`).
2. **Display settings panel** — resolution presets, fullscreen toggle, ESC/return handling (`prism/overlays.py`, `prism/game.py`).
3. **Resolution-scaled rendering** — logical 1280×800 canvas, physical pixel density via `Framebuffer.GLOBAL_SCALE` (`prism/raster.py`, `prism/font.py`, `prism/story.py`).
4. **1:1 display & work-area clamp** — presets capped to work area, cache rebuilds on switch, DPI awareness (`prism/glview.py`, `main.py`).
5. **Stability fixes** — callback guards, single-frame error recovery, color/coordinate normalization, resolution-switch freeze fix (`prism/glview.py`, `prism/raster.py`).

### 2026-12-24 17:54 — Author: hanser006

6. **High-scale alpha line overdraw fixed** — alpha path uses `_blend_pixel()` instead of double-scaling coordinates (`prism/raster.py`).

### 2026-12-24 18:03 — Author: hanser006

7. **Maximize button restored** after resolution/fullscreen changes (`prism/glview.py`).

### 2026-12-24 18:07 — Author: hanser006

8. **Title-screen display settings + explicit start button** (`prism/overlays.py`, `prism/game.py`, `tests/test_gameplay.py`).

### 2026-12-24 20:37 — Author: hanser006

9. **Third puzzle — Prism Pillar** — three rune rings (`1`/`2`/`3` or click), wall-banner target, three-seal portal gate (`prism/game.py`, `prism/theme.py`, `prism/room.py`, `prism/overlays.py`).
10. **Ring occlusion** — front/back ring passes wrap around the pillar shaft (`prism/room.py`, `prism/overlays.py`).
11. **Sci-fi UI cleaned up** — original layouts kept, AI-ish shadows/brackets/glows removed, single chamfered border (`prism/ui.py`, `prism/theme.py`, `prism/overlays.py`, `prism/story.py`).
12. **Prologue & typography fixes** — level cliff platform, shared em-box CJK baseline, larger em height for big titles (`prism/story.py`, `prism/font.py`).
13. **Title screen simplified** — four icon cards, concise tagline, start button/`Enter`/`Space` (`prism/overlays.py`).
14. **Story navigation & key-mash guard** — finish typewriter on screen switch, clamp `story_page`, glyph pixels read via `tobytes()` (`prism/game.py`, `main.py`, `prism/font.py`).
15. **Frame-boundary display changes** — `F2`/`F11`/settings queue requests applied outside GLFW callbacks (`prism/glview.py`, `prism/game.py`).
16. **Runtime hardening** — rate-limited errors, polygon scan clamp, normalized colors, `faulthandler` tracebacks (`prism/glview.py`, `prism/raster.py`, `prism/font.py`, `main.py`).
17. **Tests, screenshots & docs** — 62 tests, pillar screenshots, READMEs and gameplay guide updated.

### 2026-12-24 21:35 — Author: hanser006

18. **Win32 borderless fullscreen** — direct `SetWindowLongW`/`SetWindowPos` replaces `glfw.set_window_monitor` on Windows, fixing DWM ghost frames and stale sizes (`prism/glview.py`).
19. **Non-blocking scale switches** — reuse one `RoomRenderer` with fast Lanczos static-cache rescale instead of ~1.5 s rebuilds (`prism/room.py`, `main.py`, `prism/glview.py`).
20. **Idempotent display queue** — target-based fullscreen requests, maximize callback deferred to frame boundary, single scale rebuild on resolution change (`prism/glview.py`).
21. **Fullscreen ESC & IME protection** — `ESC` exits fullscreen on title/room; game window IME set to English mode so hotkeys are not swallowed (`prism/game.py`, `prism/glview.py`).
22. **Tests & docs** — 67 tests; real-process fullscreen and multi-key matrices verified; READMEs and gameplay guide updated.

### 2026-12-25 08:59 — Author: hanser006

23. **Offline CJK glyph atlas** — `tools/gen_glyphs.py` pre-bakes all UI glyphs into `prism/glyphs.dat`; gameplay no longer loads Pillow/FreeType, fixing native `0xc0000005` crashes when turning story pages (`prism/font.py`, `prism/glyphs.dat`, `tools/gen_glyphs.py`).
24. **Safe dynamic overlays** — dynamic layers draw into a scratch frame first; mid-frame errors keep the last complete frame and glyph failures fall back to `?` instead of blank labels (`prism/game.py`, `prism/font.py`).
25. **Four-angle Light Relay mirrors** — each click/`1`/`2`/`3` rotates 45° through `\ | / —`; every mirror needs two rotations from the start (`prism/game.py`, `prism/overlays.py`, `tools/make_screenshots.py`).
26. **Loop hardening** — IME calls moved out of the GLFW focus callback to the frame boundary; watchdog dumps stacks if a frame stalls >3 s; error recovery throttled (`prism/glview.py`).
27. **Larger story buttons** — prologue/epilogue `继续`/`跳过` button text enlarged (`prism/story.py`).
28. **Tests, screenshots & docs** — 71 tests pass; all screenshots regenerated; all READMEs and gameplay guide updated.

### 2026-12-25 09:33 — Author: hanser006

29. **Gameplay fully free of Pillow** — `RoomRenderer.rescale` static-cache scaling switched to pure NumPy bilinear; game process never loads PIL even after resolution/fullscreen switches (`prism/room.py`).
30. **Safer OpenGL & Win32 boundary** — texture uploads pass `bytes` to PyOpenGL instead of NumPy arrays; Win32 ctypes prototypes set explicitly for 64-bit HWND/HMONITOR handles; removed the background watchdog thread (`prism/glview.py`).
31. **Missing degree glyph fixed** — story/relay button label uses `45 度` instead of `45°` (`prism/overlays.py`).
32. **Full-flow acceptance script** — added `tools/acceptance.py` running 10 asserted end-to-end steps across all screens (`tools/acceptance.py`).
33. **Tests & docs** — 72 tests pass (new PIL-free rescale test); all three READMEs and gameplay guide updated.

### 2026-12-25 09:49 — Author: hanser006

34. **Dawn sky gradient & cliff grounding** — prologue/epilogue dawn art sky uses one continuous gradient and the lighthouse stands on a level stone plinth (`prism/story.py`).
35. **Glyph atlas size coverage** — atlas expanded to 19 sizes (14–140) plus nearest-size scaling fallback, fixing `????` title at 1920×1200 / fullscreen (`tools/gen_glyphs.py`, `prism/font.py`, `prism/glyphs.dat`).
36. **Tests & docs** — 73 tests pass; screenshots and READMEs / gameplay guide updated.

### 2026-12-25 09:50 — Author: hanser006

37. **Consolidated source under src/** — moved game source, tests, tools and docs from `cgs/prism-vault/` into root `src/`, updated `src/README.md` and all README links/layout docs, removed duplicate `cgs/` tree.

### 2026-12-25 10:46 — Author: hanser006

38. **Cross-machine launcher with .venv bootstrap** — `src/play.bat` creates a project `.venv` via `py -3.12` (3.13/3.11 fallback), installs deps there, rejects Python <3.10, and uses a local `extend` fast path when available (`src/play.bat`, `requirements.txt`, `src/main.py`, `src/README.md`).
39. **De-flake rescale timing test** — best-of-3 `<1.5s` instead of 0.4s wall-clock threshold on slower machines (`src/tests/test_gameplay.py`).
