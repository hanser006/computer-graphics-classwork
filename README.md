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
- **Isometric escape-room scene**: dusk seascape window, breathing glass wall sconces, wall paneling, dust motes, warm/cool light pools, vignette, and a dynamic portal / crystal / light relay / prism pillar.
- **Three puzzles (three seals before the portal opens)**:
  1. *Aether Core* — rotate the crystal on yaw/pitch/roll (`A/D`, `W/S`, `Q/E`) until all three axes align.
  2. *Light Relay* — flip three mirrors (`1`, `2`, `3`) to guide a beam onto the receiver.
  3. *Prism Pillar* — spin three rune rings (`1`/`2`/`3` or click) around the central column to match the wall banner order (cyan / amber / cream); rings wrap around the shaft with proper front/back occlusion.
- **Story & UI**: 4-page prologue, 3-page epilogue and an ending summary, with 7 illustrations drawn purely from primitives (no image assets); simplified title screen (icon cards + start/display-settings buttons), HUD with three seal badges, hint system, survival manual, blueprint/halftone mode toggle, clean sci-fi chamfered panels.
- **Controls**: mouse click to interact; `TAB` toggle halftone/blueprint, `H` hint, `F1` manual, `F2` resolution, `F11` fullscreen, `R` restart, `ESC` leave fullscreen first (in fullscreen on title/room) or back/skip. IME stays in English mode on the game window so hotkeys are never swallowed by Chinese candidate popups.
- **Quality assurance**: 67 automated unit tests plus an OpenGL readback verification (`--gl-test`).

### Repository Layout

```
cgs/
├── README.md                 # Detailed project documentation (Chinese)
└── prism-vault/
    ├── main.py               # Entry point (game / --gl-test / --windowed)
    ├── play.bat              # One-click Windows launcher
    ├── requirements.txt
    ├── prism/                # Rasterizer, transforms, font, meshes, room, story, UI, game, OpenGL view
    ├── tests/                # 67 automated tests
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
python -m unittest discover -s tests # run 67 automated tests
```

---

## Changelog

### 2026-12-24 17:45 — Author: hanser006

Variable resolution, fullscreen, in-game display settings (commit `f0c64de`):

1. **Selectable resolution & fullscreen** — Preset resolutions (16:10) with `--res WxH` and `--fullscreen` startup options, `F2` to cycle presets, `F11` to toggle fullscreen, and a Win32 re-enabled title-bar maximize button (`prism/glview.py`, `main.py`).
2. **In-game display settings panel** — Added a `settings` state with a HUD "显示设置" button, resolution preset buttons, fullscreen toggle, and ESC/return handling (`prism/overlays.py`, `prism/game.py`, `main.py`).
3. **True resolution-scaled rendering** — `Framebuffer` supports `GLOBAL_SCALE`; the logical canvas stays `1280x800` while physical pixels scale by `s`, and every primitive (Bresenham, midpoint circle/ellipse, scanline polygon, glow, bitmap text) re-rasterizes on the physical grid for genuine sharpness instead of texture upscaling (`prism/raster.py`, `prism/font.py`, `prism/story.py`).
4. **1:1 display & work-area clamping** — Presets are capped to the monitor work area, the window/framebuffer match 1:1, all cached layers rebuild on resolution/fullscreen change, and DPI awareness is enabled before `glfw.init()` (`prism/glview.py`, `main.py`).
5. **Interaction & stability fixes** — Exception-safe GLFW callback guards, removal of redundant `poll_events()`, single-frame exception recovery with `blueprint`->`halftone` fallback, framebuffer coordinate/color normalization, CRLF `play.bat`, and a fix for the freeze after resolution switch (`_apply_scale()` now assigns the rebuilt framebuffer back to `self.fb`) (`prism/glview.py`, `prism/raster.py`, `play.bat`).

### 2026-12-24 17:54 — Author: hanser006

Consolidate changelog and fix high-scale alpha line overdraw (commit `57f0143`):

6. **Transparent line overdraw at high scale** — `_bresenham()` alpha branch called public `blend_pixel()`, double-scaling physical coordinates and drawing stray lines/borders over the story text; switched to `_blend_pixel()` (`prism/raster.py`).

### 2026-12-24 18:03 — Author: hanser006

Fix maximize button after resolution / fullscreen changes (commit `b063dd0`):

7. **Maximize button after resolution/fullscreen changes** — `set_window_monitor()` rebuilds the Win32 style and clears `WS_MAXIMIZEBOX`; re-enabled the title-bar maximize button in `set_resolution()` and on fullscreen exit so fullscreen stays clickable (`prism/glview.py`).

### 2026-12-24 18:07 — Author: hanser006

Title-screen display settings and explicit start button (commit `78e164b`):

8. **Title-screen display settings & explicit start button** — Added a "显示设置" button on the title screen to change resolution/fullscreen before playing, and made entering the game require clicking the dedicated start button instead of anywhere on the screen (`prism/overlays.py`, `prism/game.py`, `tests/test_gameplay.py`).

### 2026-12-24 20:37 — Author: hanser006

Third puzzle (prism pillar), sci-fi UI cleanup, prologue fixes, and stability hardening:

9. **Third puzzle — Prism Pillar (three seals to escape)** — Added a new puzzle on the central column: three rune rings (`青 → 琥珀 → 米白 → 珊瑚` cycle) spun by keys `1`/`2`/`3` or clicking; target order `青/琥珀/米白` matches the wall rune banner. Added `pillar` state, `_open_pillar`/`_close_pillar`/`spin_ring`, `PILLAR_COLORS`/`PILLAR_TARGET` theme entries, conduits, hover labels, hints ("3 校准棱镜", portal becomes "4 逃离密室"), three-seal HUD badges, manual rewrite, 5 summary cards (new `棱镜旋转` stat), and portal opening only when all three seals are done (`prism/game.py`, `prism/theme.py`, `prism/room.py`, `prism/overlays.py`).
10. **Ring occlusion / spatial layering** — In the room only the front half of each ring arc is drawn (back half hidden behind the shaft); in the pillar popup rings are drawn in three passes: back arcs → pillar body → front arcs, so rings genuinely wrap around the column (`prism/room.py`, `prism/overlays.py`).
11. **Sci-fi UI kept, AI-ish decorations removed** — Reverted to the original sci-fi layouts and icons, removed drop shadows, top highlight bars, inner frames, corner brackets, diamonds and glows on chrome; unified single chamfered border with `PANEL`/`CARD`/`PANEL_EDGE` theme colors (`prism/ui.py`, `prism/theme.py`, `prism/overlays.py`, `prism/story.py`).
12. **Prologue & typography fixes** — Keeper's cottage and lighthouse now stand on a level cliff platform; CJK glyphs are rasterized inside a shared em box with native baseline placement (punctuation aligns on the baseline, full-width advance) and larger em height so big titles are not clipped at the bottom (`prism/story.py`, `prism/font.py`).
13. **Title screen simplified + intro line** — Four icon-only cards with a pillar icon added, concise tagline "集齐三道封印，唤醒传送门", entry via the start button or `Enter`/`Space` (`prism/overlays.py`).
14. **Story navigation after resolution/fullscreen switch & key-mashing guard** — `Game.on_screen_switch()` finishes the current page's typewriter on rebuild so the next click turns the page immediately; `_story_advance` clamps `story_page`; `_cjk_glyph` reads glyph pixels via `tobytes()` instead of `PixelAccess` (`prism/game.py`, `main.py`, `prism/font.py`).
15. **Deferred display mode changes (frame-boundary application)** — `F2`/`F11` and settings-panel buttons now queue resolution/fullscreen requests (`request_resolution`/`request_cycle_resolution`/`request_toggle_fullscreen`) that `GLView.run` applies once per frame outside GLFW callbacks, avoiding re-entrant Win32 window mode changes (`prism/glview.py`, `prism/game.py`).
16. **Runtime hardening & diagnostics** — Frame-loop errors are rate-limited, clear UI caches and still present so a single bad frame cannot freeze the window; `poll_events` guarded; polygon scan range clamped to the framebuffer to prevent huge-coordinate stalls; text colors normalized; `faulthandler` enabled and full tracebacks printed (`prism/glview.py`, `prism/raster.py`, `prism/font.py`, `main.py`).
17. **Tests, screenshots & docs updated** — 62 automated tests pass (new coverage for pillar puzzle, space mashing from title screen, screen-switch paging, glyph runs, polygon clamping, queued display changes). Regenerated `docs/screenshots/` via the updated `tools/make_screenshots.py` (now includes `07b_pillar.png`, `07c_pillar_solved.png` and uses the start button + three seals flow) plus `--gl-test`; updated all three READMEs and `docs/玩法介绍.md`.

### 2026-12-24 21:35 — Author: hanser006

Fullscreen enter/exit freeze & ghost-window fix, and cross-state hotkey hardening:

18. **Native Win32 borderless fullscreen (no DWM ghost frame)** — Replaced `glfw.set_window_monitor` on Windows with direct `SetWindowLongW` (`WS_POPUP`) + `SetWindowPos` (`SWP_FRAMECHANGED`). Previously `_enable_maximize_button` modified `GWL_STYLE` behind GLFW's style cache, causing DWM to composite a stale windowed frame on a black background after repeated fullscreen switches while `GetWindowRect` already reported fullscreen. Exiting fullscreen restores exact client size via `glfw.set_window_size`, handles maximized windows safely, and `_enable_maximize_button` now skips redundant `SetWindowPos` calls (`prism/glview.py`).
19. **Non-blocking render-scale switches** — `main.py` `rebuild` now reuses one `RoomRenderer` and calls `RoomRenderer.rescale(scale)` (Lanczos resize of the static room caches in ~50 ms) instead of rebuilding `RoomRenderer` from scratch (~1.5 s per rebuild at 2x scale). Dynamic props, beams, HUD and text still render natively at full pixel density; static caches keep shapes matched to the live framebuffer so `present` never stalls (`prism/room.py`, `main.py`, `prism/glview.py`).
20. **Idempotent display queue & maximize callback deferral** — Added `request_set_fullscreen` and target-based `request_toggle_fullscreen` so rapid/repeated toggles converge to one target state; `on_maximize` only queues the transition (applied outside `poll_events`); `_apply_pending` applies resolution + fullscreen without double toggles, and `set_resolution` while fullscreen exits fullscreen and applies scale once (`prism/glview.py`).
21. **ESC behavior in fullscreen & Chinese IME hotkey protection** — In fullscreen, `ESC` on the title screen or in the room leaves fullscreen instead of quitting the game or opening help behind the user's back. Game window IME open status is set to English mode (`ImmSetOpenStatus(himc, False)`) on creation, fullscreen switch and focus gain (only this window's input context is affected), preventing Chinese IME candidate popups from swallowing `H`/`R`/`W`/`D`/`A`/`Q`/`E` and `1`–`3` (`prism/game.py`, `prism/glview.py`).
22. **Tests & docs updated** — Expanded suite from 62 to **67 tests** (idempotent fullscreen queueing, maximize queueing, single scale rebuild on resolution change, ESC in fullscreen, fast `RoomRenderer.rescale` shape match, exhaustive keyboard bindings across modal states). Verified in real `main.py` external processes: 19/19 fullscreen/size/DWM-frame assertions and 33/33 multi-key matrix across windowed/fullscreen/modals pass. Updated all three READMEs and `docs/玩法介绍.md`.