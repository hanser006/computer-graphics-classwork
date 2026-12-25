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
├── README.md                 # Project overview + Changelog (this file)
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

### 2026-12-25 11:05 — Author: hanser006

40. **Story rewrite: Astral Express observation car** — replaced the lighthouse/grandfather narrative with a lighter "repair the stalled carriage, hand the star map to the next traveller" arc: new 4-page prologue (star-trail window + pour-over cup, navigator's notebook + star chart + brass key, quiet observation cabin, three calibrations) and 3-page epilogue (gate wakes, scratched inscription, silver star sea), all 7 `_art_*` illustrations redrawn with the software primitives (`prism/story.py`).
41. **Three calibrations re-themed** — Jump Engine / Star-trail Beacon / Star-sea Filter, each overlay now carries an opening quote and a completion quote; hover labels, hint callouts, toasts and the survival manual updated (`prism/overlays.py`, `prism/room.py`, `prism/game.py`).
42. **Summary page & stardust** — new title *Jump Ready*, two-line closing copy, dynamic remark by total calibration steps (≤28 vs >28), and the falling confetti reworked into twinkling four-point stardust fragments (`prism/overlays.py`, `prism/game.py`).
43. **Scene & mode naming** — room window now shows a deep-blue star sea with curved star trails and a ringed planet; motes drift up-right as stardust; `TAB` modes renamed 星海 (star sea) / 航图 (star chart) (`prism/room.py`, `prism/overlays.py`, `src/main.py`).
44. **Glyphs, tests & docs** — re-baked `prism/glyphs.dat` for all new copy, updated the affected test assertions, regenerated every screenshot, and rewrote the gameplay guide (`src/prism/glyphs.dat`, `src/tests/`, `src/docs/`).

### 2026-12-25 11:20 — Author: hanser006

45. **Title & final copy pass** — project renamed **未烬光锥 / UNFADED LIGHTCONE** (title screen, window title, docs); epilogue page 1 retitled 《鸣笛》 and rewritten around the door sliding open, amber light and the low whistle; prologue page 3 now uses the clean white cup with an old tea ring instead of a lingering coffee aroma; prologue page 2 bookmark line and epilogue page 2 scratch marks echo the "下一站" motif; intro last-page button becomes 「开始校准」; summary page retitled 《下一站：群星》 with softer step-based remarks (`prism/story.py`, `prism/overlays.py`, `src/main.py`).
46. **Rebaked glyph atlas & refreshed screenshots** — 570 chars × 19 sizes; 73 tests pass, acceptance 10/10, all screenshots regenerated.

### 2026-12-25 11:35 — Author: hanser006

47. **Star-rail visual identity pass** — `room.py`: red-gold aisle runner with amber edge lines and platform safety lines from the jump gate to the floor sigil (anchored in floor space, plus wireframe in star-chart mode); once all three calibrations are done and the gate opens, the shaft stardust runs 2.5× faster and stretches into 9–18 px fading streaks. `story.py`: notched golden ticket (star emblem, perforation, barcode stub) in the prologue-2 chart art; distant mini train silhouette (wedge nose, 3 cars, warm windows, headlight cone, fading star trail) in the epilogue-3 starfield. `overlays.py`: `EXPR // OBS.DECK` plate on title screen and HUD, `TICKET VERIFIED` stamp on the summary page, red/green railway signal beside the beacon receiver, and amber/cyan light streaks skimming the summary-page margins.
48. **Verification** — all new elements use logical-canvas coordinates / floor anchors so they scale with resolution; 73 tests pass, acceptance 10/10, screenshots regenerated.

### 2026-12-25 11:40 — Author: hanser006

49. **Clean-up pass: nameless travellers & plate rename** — the inscription art now shows two faint scratched rows `TO THE STARS` / `A.V.   M.R.   EXP-04` flanked by four-point star marks instead of modern Chinese names; the industrial plate on title screen, HUD and docs is now `EXPR // OBS.DECK`; a project-wide search confirms no legacy seventh-floor naming remains (`prism/story.py`, `prism/overlays.py`, docs). Glyph atlas rebaked to 566 chars × 19 sizes; 73 tests pass, acceptance 10/10, screenshots refreshed.

### 2026-12-25 12:12 — Author: hanser006

50. **Stabilize per-screen timing test** — best-of-3 render timing with load-tolerant bounds avoids single-frame OS jitter on slower machines (`src/tests/test_gameplay.py`).

### 2026-12-25 18:10 — Author: hanser006

51. **BGM & top-right audio controls** — `下一站.mp3` loops from the start click with a music on/off switch and draggable volume slider persisted to `%APPDATA%\UnfadedLightcone\bgm.json`, silent fallback without pygame (`src/prism/audio.py`, `src/prism/overlays.py`, `src/prism/glview.py`, `src/bgm/下一站.mp3`).
52. **35.67 s ending film with static fallback** — OpenCV decodes `启行.mp4` letterboxed into the framebuffer with extracted audio; UI-free playback, BGM ducked to 10%, `ESC`/`Space`/`Enter`/click or EOF enters the summary, missing video/codec falls back to the 3-page epilogue (`src/prism/video.py`, `src/prism/game.py`, `src/bgm/`).
53. **Two-page victory & title exit** — `won` splits into a quiet emotional landing page and a crisp voyage-log page; title screen gains an exit button; audio controls hidden on all ending screens; window title shortened to `未烬光锥 · UNFADED LIGHTCONE` (`src/prism/overlays.py`, `src/prism/game.py`, `src/main.py`).
54. **HUD layout polish** — audio bar separated from top chips/help/back buttons, symmetric bottom corner telemetry cards, `EXPR // OBS.DECK` relocated to bottom-left, glyph atlas extended to 573 chars (`src/prism/overlays.py`, `src/prism/glyphs.dat`).
55. **Fix premature video EOF on 60 Hz displays** — cache the last decoded frame when 30 fps frame index repeats instead of treating it as end-of-stream (`src/prism/video.py`).
56. **Tests, screenshots & docs** — 78 unit tests (incl. BGM ducking, video fallback, repeated-frame regression) and 11-step acceptance pass; screenshots regenerated, READMEs/gameplay guide/requirements/launcher updated (`src/tests/`, `src/tools/`, `src/docs/`, `src/requirements.txt`, `src/play.bat`).
