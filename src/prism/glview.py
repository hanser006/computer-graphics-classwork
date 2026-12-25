"""OpenGL 3.3 display layer.

The software rasterizer finishes a complete RGB image in RAM at a fixed logical
resolution (1280x800 by default).  This module owns a GLFW window, a 2D texture
and a fullscreen quad.  Each frame the framebuffer is uploaded with
glTexSubImage2D and drawn with a 15-line GLSL program - OpenGL does no line,
polygon, fill, clipping, transform or text work.

The window size is independent of the logical resolution: the framebuffer is
letterboxed (aspect-preserving, centered) into the chosen window size, and
mouse coordinates are mapped back exactly.  The window has two modes — fixed
size and fullscreen — and the resolution is chosen from a set of presets (not
free-form): select a preset at startup (--res WxH) or cycle presets at runtime
with F2; toggle fullscreen with F11.
"""
from __future__ import annotations

import ctypes
import time

import glfw
import numpy as np
from OpenGL.GL import (
    GL_ARRAY_BUFFER, GL_BACK, GL_CLAMP_TO_EDGE, GL_COLOR_BUFFER_BIT, GL_COMPILE_STATUS,
    GL_FALSE, GL_FLOAT, GL_FRAGMENT_SHADER, GL_FRONT, GL_LINEAR, GL_LINK_STATUS,
    GL_PACK_ALIGNMENT, GL_RGB, GL_RGB8, GL_STATIC_DRAW, GL_TEXTURE0, GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER, GL_TEXTURE_MIN_FILTER, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T,
    GL_TRIANGLES, GL_UNPACK_ALIGNMENT, GL_UNSIGNED_BYTE, GL_VERTEX_SHADER,
    glActiveTexture, glAttachShader, glBindBuffer, glBindTexture, glBindVertexArray,
    glBufferData, glClear, glClearColor, glCompileShader, glCreateProgram, glCreateShader,
    glDeleteBuffers, glDeleteProgram, glDeleteShader, glDeleteTextures, glDeleteVertexArrays,
    glDisable, glDrawArrays, glEnableVertexAttribArray, glFinish, glGenBuffers, glGenTextures,
    glGenVertexArrays, glGetAttribLocation, glGetError, glGetProgramInfoLog, glGetProgramiv,
    glGetShaderInfoLog, glGetShaderiv, glGetString, glGetUniformLocation, glLinkProgram,
    glPixelStorei, glReadBuffer, glReadPixels, glShaderSource, glTexImage2D, glTexParameteri,
    glTexSubImage2D, glUniform1i, glUseProgram, glVertexAttribPointer, glViewport,
)

VERT_SRC = """#version 330 core
layout (location = 0) in vec2 aPos;
layout (location = 1) in vec2 aUV;
out vec2 vUV;
void main() {
    vUV = aUV;
    gl_Position = vec4(aPos, 0.0, 1.0);
}
"""

FRAG_SRC = """#version 330 core
in vec2 vUV;
out vec4 FragColor;
uniform sampler2D uTex;
void main() {
    FragColor = vec4(texture(uTex, vUV).rgb, 1.0);
}
"""


# Preset render scales relative to the 1280x800 logical canvas.
# Window/fb physical size = round(1280*s) x round(800*s), kept within the
# primary monitor's work area so no part of the window falls off-screen.
# Higher scale = genuinely higher-resolution rasterization (sharper), not zoom.
RES_SCALES = [0.75, 1.0, 1.2, 1.5]


def _work_area() -> tuple[int, int]:
    """Primary monitor work-area size in pixels (Windows), with glfw fallback."""
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                        ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

        r = RECT()
        if _user32().SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
            w, h = int(r.right - r.left), int(r.bottom - r.top)
            if w > 0 and h > 0:
                return w, h
    except Exception:
        pass
    try:
        mon = glfw.get_primary_monitor()
        if mon:
            m = glfw.get_video_mode(mon)
            return m.size.width, m.size.height
    except Exception:
        pass
    return 1280, 800


def os_name_is_nt() -> bool:
    import os
    return os.name == "nt"


_USER32_READY = False


def _user32():
    """Win32 user32 with explicit prototypes.

    Without argtypes/restype ctypes passes Python ints as 32-bit c_int, which
    truncates 64-bit HWND/HMONITOR handles (e.g. MonitorFromWindow's return).
    """
    global _USER32_READY
    import ctypes
    from ctypes import wintypes

    u = ctypes.windll.user32
    if not _USER32_READY:
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetWindowLongW.restype = ctypes.c_long
        u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        u.SetWindowLongW.restype = ctypes.c_long
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.SetWindowPos.restype = wintypes.BOOL
        u.GetWindowPlacement.argtypes = [wintypes.HWND, ctypes.c_void_p]
        u.GetWindowPlacement.restype = wintypes.BOOL
        u.IsZoomed.argtypes = [wintypes.HWND]
        u.IsZoomed.restype = wintypes.BOOL
        u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        u.MonitorFromWindow.restype = wintypes.HANDLE
        u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        u.GetMonitorInfoW.restype = wintypes.BOOL
        u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
        u.SystemParametersInfoW.restype = wintypes.BOOL
        _USER32_READY = True
    return u


def preset_resolutions() -> list[tuple[int, int]]:
    """Usable preset resolutions, capped to the current monitor work area."""
    ww, wh = _work_area()
    out: list[tuple[int, int]] = []
    for s in RES_SCALES:
        w, h = int(round(1280 * s)), int(round(800 * s))
        if w <= ww and h <= wh:
            out.append((w, h))
    if not out:
        out = [(960, 600)]
    return out


class GLView:
    def __init__(self, width: int, height: int, title: str, visible: bool = True,
                 win_size: tuple[int, int] | None = None, rebuild=None):
        self.fb_w, self.fb_h = width, height  # logical canvas size
        self.title = title
        self._rebuild = rebuild  # callback(scale) -> new Framebuffer (recreates caches)
        presets = preset_resolutions()
        self._win_size = tuple(win_size) if win_size else presets[min(1, len(presets) - 1)]
        self._preset_idx = presets.index(self._win_size) if self._win_size in presets else 0
        self._fullscreen = False
        self._saved_window = None
        self._switching = False
        self._maximize_queued = False
        self._last_preset_size = tuple(self._win_size)
        # Display mode changes requested from input callbacks (F2/F11, settings
        # buttons, maximize button) are queued here and executed at the frame
        # boundary instead of re-entering Win32 inside poll_events().  Fullscreen
        # requests store an explicit target state (idempotent, never a blind
        # toggle counter that can get out of sync with the real window).
        self._pending_res: tuple[int, int] | None = None
        self._pending_fs_target: bool | None = None
        self._ime_dirty = False
        self._scale = self._win_size[0] / self.fb_w
        self._glfw_error = ""
        from .raster import Framebuffer
        Framebuffer.set_global_scale(self._scale)
        glfw.set_error_callback(self._on_glfw_error)
        if not glfw.init():
            raise RuntimeError(f"GLFW init failed: {self._glfw_error}")
        glfw.default_window_hints()
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, glfw.TRUE)
        glfw.window_hint(glfw.RESIZABLE, glfw.FALSE)
        glfw.window_hint(glfw.VISIBLE, glfw.TRUE if visible else glfw.FALSE)
        self.win = glfw.create_window(self._win_size[0], self._win_size[1], title, None, None)
        if not self.win:
            glfw.terminate()
            raise RuntimeError(f"Could not create an OpenGL 3.3 window: {self._glfw_error}")
        glfw.make_context_current(self.win)
        glfw.swap_interval(1)
        self._enable_maximize_button()
        self._disable_ime()

        self.gl_info = {
            "version": self._gl_str(0x1F02),
            "renderer": self._gl_str(0x1F01),
            "glsl": self._gl_str(0x8B8C),
        }
        self.program = self._build_program()
        self.u_tex = glGetUniformLocation(self.program, "uTex")

        # Fullscreen triangle pair.  UVs put framebuffer row 0 at the top of the window.
        verts = np.array([
            -1.0, -1.0, 0.0, 1.0,
             1.0, -1.0, 1.0, 1.0,
             1.0,  1.0, 1.0, 0.0,
            -1.0, -1.0, 0.0, 1.0,
             1.0,  1.0, 1.0, 0.0,
            -1.0,  1.0, 0.0, 0.0,
        ], dtype=np.float32)
        self.vao = glGenVertexArrays(1)
        self.vbo = glGenBuffers(1)
        glBindVertexArray(self.vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        glBufferData(GL_ARRAY_BUFFER, verts.nbytes, verts.tobytes(), GL_STATIC_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 16, ctypes.c_void_p(0))
        glEnableVertexAttribArray(1)
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 16, ctypes.c_void_p(8))
        glBindVertexArray(0)

        self.tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self.tex)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        phys_w, phys_h = self._win_size
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB8, phys_w, phys_h, 0, GL_RGB, GL_UNSIGNED_BYTE, None)
        # Build initial framebuffers at the starting scale.
        self._apply_scale(self._scale)
        self._place_in_work_area()

    def _on_glfw_error(self, code, description) -> None:
        self._glfw_error = f"{code}: {description}"

    @staticmethod
    def _gl_str(name: int) -> str:
        raw = glGetString(name)
        return raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)

    def _enable_maximize_button(self) -> None:
        """Keep the window non-resizable by dragging, but re-enable the title-bar
        maximize button so the user can click it to go fullscreen.  GLFW clears
        WS_MAXIMIZEBOX when RESIZABLE=FALSE, so we restore only that bit via Win32."""
        try:
            hwnd = glfw.get_win32_window(self.win)
            user32 = _user32()
            GWL_STYLE = -16
            WS_MAXIMIZEBOX = 0x00010000
            WS_MINIMIZEBOX = 0x00020000
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            if (style & WS_MAXIMIZEBOX) and (style & WS_MINIMIZEBOX):
                return
            style |= WS_MAXIMIZEBOX | WS_MINIMIZEBOX
            user32.SetWindowLongW(hwnd, GWL_STYLE, style)
            # SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0020)
        except Exception:
            pass

    def _disable_ime(self) -> None:
        """Switch the window's IME context to closed (English) mode on Windows.

        With Microsoft Pinyin open in Chinese mode, letter keys (H / R / W / D)
        and digits (1-3) get swallowed into candidate windows.  Closing the IME
        open-status keeps the HIMC associated (so TSF still routes Space, Tab and
        function keys normally) but stops Chinese composition popups.
        """
        if os_name_is_nt():
            try:
                imm = ctypes.windll.imm32
                imm.ImmGetContext.restype = ctypes.c_void_p
                imm.ImmGetContext.argtypes = [ctypes.c_void_p]
                imm.ImmSetOpenStatus.argtypes = [ctypes.c_void_p, ctypes.c_int]
                imm.ImmSetOpenStatus.restype = ctypes.c_int
                imm.ImmReleaseContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                imm.ImmReleaseContext.restype = ctypes.c_int
                hwnd = ctypes.c_void_p(glfw.get_win32_window(self.win))
                himc = imm.ImmGetContext(hwnd)
                if himc:
                    imm.ImmSetOpenStatus(himc, 0)
                    imm.ImmReleaseContext(hwnd, himc)
            except Exception:
                pass

    def _viewport(self, fb) -> tuple[int, int, int, int]:
        """Return (x, y, w, h) of the physical framebuffer inside the window,
        in framebuffer pixels with origin at bottom-left (OpenGL convention)."""
        fw, fh = glfw.get_framebuffer_size(self.win)
        scale = min(fw / fb.w, fh / fb.h)
        vw, vh = max(1, int(round(fb.w * scale))), max(1, int(round(fb.h * scale)))
        return (fw - vw) // 2, (fh - vh) // 2, vw, vh

    def _place_in_work_area(self) -> None:
        """Keep the whole window (including title bar) inside the monitor work area."""
        if self._fullscreen:
            return
        try:
            ww, wh = _work_area()
            cw, ch = glfw.get_window_size(self.win)
            # Window position is the client-area origin; title bar sits ~32px above.
            x = max(0, (ww - cw) // 2)
            y = max(32, (wh - ch) // 2)
            if y + ch > wh - 4:
                y = max(32, wh - ch - 4)
            glfw.set_window_pos(self.win, x, y)
        except Exception:
            pass

    def _apply_scale(self, scale: float) -> None:
        """Set the render scale, reallocate texture, and rebuild framebuffers."""
        self._scale = max(0.5, float(scale))
        from .raster import Framebuffer
        Framebuffer.set_global_scale(self._scale)
        pw, ph = int(round(self.fb_w * self._scale)), int(round(self.fb_h * self._scale))
        if getattr(self, "_tex_size", None) == (pw, ph) and getattr(self, "fb", None) is not None:
            return
        self._tex_size = (pw, ph)
        glfw.make_context_current(self.win)
        glBindTexture(GL_TEXTURE_2D, self.tex)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB8, pw, ph, 0, GL_RGB, GL_UNSIGNED_BYTE, None)
        if self._rebuild is not None:
            new_fb = self._rebuild(self._scale)
            if new_fb is not None:
                self.fb = new_fb

    # -- display interface used by the in-game settings panel -------------
    @staticmethod
    def presets() -> list[tuple[int, int]]:
        return preset_resolutions()

    def current_resolution(self) -> tuple[int, int]:
        return self._win_size

    def is_fullscreen(self) -> bool:
        return bool(self._fullscreen)

    def set_resolution(self, w: int, h: int) -> None:
        """Switch to a preset fixed-size resolution (real high-res rendering)."""
        if (w, h) not in preset_resolutions():
            raise ValueError(f"Unsupported resolution {w}x{h}; choose from {preset_resolutions()}")
        if self._fullscreen:
            self._set_fullscreen(False, apply_scale=False)
        self._preset_idx = preset_resolutions().index((w, h))
        self._last_preset_size = (w, h)
        glfw.set_window_size(self.win, w, h)
        self._win_size = (w, h)
        self._place_in_work_area()
        self._enable_maximize_button()
        self._apply_scale(w / self.fb_w)

    def cycle_resolution(self) -> None:
        """Cycle to the next preset resolution."""
        presets = preset_resolutions()
        w, h = presets[(self._preset_idx + 1) % len(presets)]
        self.set_resolution(w, h)

    # -- queued display changes (safe from input callbacks) -----------------
    def request_resolution(self, w: int, h: int) -> None:
        """Queue a preset resolution switch for the next frame boundary."""
        self._pending_res = (int(w), int(h))

    def request_cycle_resolution(self) -> None:
        """Queue 'next preset' (coalesces multiple presses in one frame)."""
        presets = preset_resolutions()
        base = self._pending_res if self._pending_res is not None else self._win_size
        idx = presets.index(base) if base in presets else self._preset_idx
        self._pending_res = presets[(idx + 1) % len(presets)]

    def request_toggle_fullscreen(self) -> None:
        """Queue a fullscreen toggle relative to the latest pending target."""
        pending = getattr(self, "_pending_fs_target", None)
        target = pending if pending is not None else self._fullscreen
        self._pending_fs_target = not target

    def request_set_fullscreen(self, fs: bool) -> None:
        """Queue an explicit fullscreen target (idempotent)."""
        self._pending_fs_target = bool(fs)

    def _apply_pending(self) -> None:
        """Apply queued display changes outside any GLFW callback."""
        # IME calls are also deferred to the frame boundary: invoking IMM32 from
        # inside WM_SETFOCUS (the GLFW focus callback) can block the main thread.
        if getattr(self, "_ime_dirty", False):
            self._ime_dirty = False
            try:
                self._disable_ime()
            except Exception:
                pass
        pending_res, self._pending_res = self._pending_res, None
        pending_target = getattr(self, "_pending_fs_target", None)
        self._pending_fs_target = None
        maximize_queued = getattr(self, "_maximize_queued", False)
        self._maximize_queued = False
        if pending_res is not None and pending_res not in preset_resolutions():
            raise ValueError(f"Unsupported resolution {pending_res}")
        target_fs = self._fullscreen if pending_target is None else pending_target
        # Nothing to do: avoids redundant window rebuilds and DWM surface churn.
        if pending_res is None and target_fs == self._fullscreen:
            return
        self._switching = True
        try:
            if maximize_queued and not self._fullscreen:
                # restore_window() outside the GLFW callback (never inside WM_SIZE)
                glfw.restore_window(self.win)
            if pending_res is not None and pending_target is None:
                # F2 / resolution preset button implies a windowed preset: leave
                # fullscreen (if active) and apply the new size in ONE pass.
                self.set_resolution(*pending_res)
            elif pending_target is not None and pending_target != self._fullscreen:
                self.toggle_fullscreen()
        finally:
            self._switching = False

    def toggle_fullscreen(self) -> None:
        """Toggle borderless fullscreen; render scale matches the monitor."""
        self._set_fullscreen(not self._fullscreen)

    def _monitor_bounds(self) -> tuple[int, int, int, int]:
        """(x, y, w, h) of the monitor containing our window (virtual coords)."""
        if os_name_is_nt():
            try:
                from ctypes import wintypes

                class RECT(ctypes.Structure):
                    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

                class MONITORINFO(ctypes.Structure):
                    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                                ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]

                u32 = _user32()
                hwnd = glfw.get_win32_window(self.win)
                hmon = u32.MonitorFromWindow(hwnd, 1)  # MONITOR_DEFAULTTOPRIMARY
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                if u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    r = mi.rcMonitor
                    return (int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top))
            except Exception:
                pass
        monitor = glfw.get_primary_monitor()
        if monitor:
            mode = glfw.get_video_mode(monitor)
            mx, my = glfw.get_monitor_pos(monitor)
            return (mx, my, mode.size.width, mode.size.height)
        return (0, 0, 2560, 1600)

    def _set_fullscreen(self, fs: bool, apply_scale: bool = True) -> None:
        """Enter/leave borderless fullscreen.

        On Windows we switch styles + SetWindowPos directly instead of
        glfw.set_window_monitor: GLFW caches GWL_STYLE internally, and our extra
        WS_MAXIMIZEBOX tweak made its cache diverge across repeated switches,
        which left DWM compositing a stale window frame on a black screen.
        """
        if fs == self._fullscreen:
            return
        monitor = glfw.get_primary_monitor()
        if not monitor:
            return
        mx, my, mw, mh = self._monitor_bounds()
        was_switching = self._switching
        self._switching = True
        try:
            if not self._fullscreen:
                # Prefer WINDOWPLACEMENT.rcNormalPosition (the true normal rect even
                # when triggered from a maximized window / maximize button).
                size, pos = self._last_preset_size, None
                if os_name_is_nt():
                    try:
                        from ctypes import wintypes

                        class RECT(ctypes.Structure):
                            _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                                        ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

                        class WINDOWPLACEMENT(ctypes.Structure):
                            _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT),
                                        ("showCmd", wintypes.UINT), ("ptMinPosition", wintypes.POINT),
                                        ("ptMaxPosition", wintypes.POINT), ("rcNormalPosition", RECT)]

                        u32 = _user32()
                        hwnd = glfw.get_win32_window(self.win)
                        wp = WINDOWPLACEMENT()
                        wp.length = ctypes.sizeof(WINDOWPLACEMENT)
                        if u32.GetWindowPlacement(hwnd, ctypes.byref(wp)):
                            r = wp.rcNormalPosition
                            pos = (int(r.left), int(r.top))
                        if not u32.IsZoomed(hwnd):
                            size = tuple(glfw.get_window_size(self.win))  # client size
                    except Exception:
                        pos, size = None, self._last_preset_size
                if pos is None:
                    pos, size = glfw.get_window_pos(self.win), glfw.get_window_size(self.win)
                if size[0] <= 0 or size[1] <= 0 or size[0] >= mw or size[1] >= mh:
                    size = self._last_preset_size
                pos = (max(mx, min(int(pos[0]), mx + mw - size[0])),
                       max(my + 32, min(int(pos[1]), my + mh - size[1] - 8)))
                self._saved_window = (pos, size)
                # Set state flags BEFORE Win32 so synchronous callbacks see the new mode.
                self._fullscreen = True
                self._win_size = (mw, mh)
                try:
                    if os_name_is_nt():
                        u32 = _user32()
                        hwnd = glfw.get_win32_window(self.win)
                        self._win32_saved_style = u32.GetWindowLongW(hwnd, -16)
                        style = (self._win32_saved_style & ~0x00CF0000 & ~0x01000000) | 0x80000000
                        u32.SetWindowLongW(hwnd, -16, style)
                        # SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_NOOWNERZORDER
                        u32.SetWindowPos(hwnd, 0, int(mx), int(my), int(mw), int(mh), 0x0004 | 0x0010 | 0x0020 | 0x0200)
                    else:
                        glfw.set_window_monitor(self.win, monitor, mx, my, mw, mh, 0)
                except Exception:
                    self._fullscreen = False
                    self._win_size = size
                    raise
                self._disable_ime()
                if apply_scale:
                    # Cap fullscreen render scale at 1.5x: on a 2560x1600 monitor
                    # 2.0x quadruples software-rasterized pixels and makes story
                    # page transitions stall (~325 ms rebuild + 49 MB fade blend).
                    # 1.5x still fills the screen via the centered viewport.
                    self._apply_scale(min(1.5, min(mw / self.fb_w, mh / self.fb_h)))
            else:
                saved = self._saved_window
                if saved is not None:
                    pos, size = saved
                else:
                    size = self._last_preset_size
                    pos = (mx + max(0, (mw - size[0]) // 2), my + max(32, (mh - size[1]) // 2))
                if (size[0] <= 0 or size[1] <= 0 or size[0] >= mw or size[1] >= mh
                        or size not in preset_resolutions()):
                    size = self._last_preset_size
                self._fullscreen = False
                self._win_size = (int(size[0]), int(size[1]))
                if os_name_is_nt():
                    u32 = _user32()
                    hwnd = glfw.get_win32_window(self.win)
                    style = getattr(self, "_win32_saved_style", 0)
                    if not style:
                        style = 0x16CB0000  # overlapped caption + sysmenu + min/max box
                    u32.SetWindowLongW(hwnd, -16, style)
                    u32.SetWindowPos(hwnd, 0, int(pos[0]), int(pos[1]), 0, 0,
                                     0x0001 | 0x0004 | 0x0010 | 0x0020 | 0x0200)  # SWP_NOSIZE + frame
                    # Restore exact CLIENT size (AdjustWindowRectEx accounts for borders/caption).
                    glfw.set_window_size(self.win, int(size[0]), int(size[1]))
                else:
                    glfw.set_window_monitor(self.win, None, int(pos[0]), int(pos[1]), int(size[0]), int(size[1]), 0)
                self._place_in_work_area()
                self._enable_maximize_button()
                self._win_size = tuple(glfw.get_window_size(self.win))
                self._disable_ime()
                if apply_scale:
                    self._apply_scale(self._win_size[0] / self.fb_w)
        finally:
            self._switching = was_switching

    def _build_program(self) -> int:
        vs = glCreateShader(GL_VERTEX_SHADER)
        glShaderSource(vs, VERT_SRC)
        glCompileShader(vs)
        if not glGetShaderiv(vs, GL_COMPILE_STATUS):
            raise RuntimeError("Vertex shader compile failed: " + glGetShaderInfoLog(vs).decode("utf-8", "replace"))
        fs = glCreateShader(GL_FRAGMENT_SHADER)
        glShaderSource(fs, FRAG_SRC)
        glCompileShader(fs)
        if not glGetShaderiv(fs, GL_COMPILE_STATUS):
            raise RuntimeError("Fragment shader compile failed: " + glGetShaderInfoLog(fs).decode("utf-8", "replace"))
        prog = glCreateProgram()
        glAttachShader(prog, vs)
        glAttachShader(prog, fs)
        glLinkProgram(prog)
        if not glGetProgramiv(prog, GL_LINK_STATUS):
            raise RuntimeError("Shader program link failed: " + glGetProgramInfoLog(prog).decode("utf-8", "replace"))
        glDeleteShader(vs)
        glDeleteShader(fs)
        return prog

    # ------------------------------------------------------------------ callbacks
    def bind_input(self, game, fb) -> None:
        self.fb = fb

        def to_fb(x, y):
            """Map a window cursor position into logical canvas coordinates
            (1280x800), accounting for the centered viewport and DPI scaling."""
            fb = self.fb
            ww, wh = glfw.get_window_size(self.win)
            fw, fh = glfw.get_framebuffer_size(self.win)
            if ww <= 0 or wh <= 0 or fw <= 0 or fh <= 0:
                return (0.0, 0.0)
            # Cursor is in window coordinates (top-left origin); viewport is in
            # framebuffer pixels (bottom-left origin). Work in top-left space.
            cx = x * fw / ww
            cy = y * fh / wh
            vx, vy, vw, vh = self._viewport(fb)
            top = fh - vy - vh
            return ((cx - vx) * fb.lw / vw, (cy - top) * fb.lh / vh)

        def _safe(fn):
            """GLFW invokes callbacks across the C boundary; an uncaught Python
            exception there terminates the process without a traceback."""
            def wrapped(*args):
                try:
                    return fn(*args)
                except Exception:
                    import sys, traceback
                    traceback.print_exc(file=sys.stderr)
                    sys.stderr.flush()
            return wrapped

        @_safe
        def on_key(_win, key, _scancode, action, mods):
            if action == glfw.PRESS and not mods:
                if key == glfw.KEY_F2:
                    self.request_cycle_resolution()
                    return
                if key == glfw.KEY_F11:
                    self.request_toggle_fullscreen()
                    return
            game.on_key(key, action, mods)

        @_safe
        def on_cursor(_win, x, y):
            fx, fy = to_fb(x, y)
            if getattr(game, "dragging_volume", False):
                game._set_volume_from_x(fx)
            game.on_mouse_move(fx, fy)

        @_safe
        def on_mouse(_win, button, action, _mods):
            if button == glfw.MOUSE_BUTTON_LEFT and action in (glfw.PRESS, glfw.RELEASE):
                x, y = glfw.get_cursor_pos(self.win)
                fx, fy = to_fb(x, y)
                if action == glfw.PRESS:
                    game.on_mouse_down(fx, fy, 0)
                else:
                    game.on_mouse_up(fx, fy, 0)

        @_safe
        def on_maximize(_win, maximized):
            # Never call restore_window / set_window_monitor inside the callback:
            # queue the transition and apply it at the frame boundary.
            if maximized and not self._fullscreen and not self._switching:
                self._maximize_queued = True
                self.request_set_fullscreen(True)

        glfw.set_key_callback(self.win, on_key)
        glfw.set_cursor_pos_callback(self.win, on_cursor)
        glfw.set_mouse_button_callback(self.win, on_mouse)
        glfw.set_window_maximize_callback(self.win, on_maximize)

        @_safe
        def on_focus(_win, focused):
            # Only set a flag here; the actual IMM32 call runs at the next frame
            # boundary (never inside a GLFW/WM_SETFOCUS callback).
            if focused:
                self._ime_dirty = True

        glfw.set_window_focus_callback(self.win, on_focus)

    # ------------------------------------------------------------------ frame
    def present(self, fb, swap: bool = True) -> None:
        glfw.make_context_current(self.win)
        # Pass a plain bytes buffer to PyOpenGL (never a NumPy array): avoids any
        # PyOpenGL/numpy pointer-ownership edge case in the per-frame texture upload.
        data = fb.px.tobytes()
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.tex)
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, fb.w, fb.h, GL_RGB, GL_UNSIGNED_BYTE, data)
        fw, fh = glfw.get_framebuffer_size(self.win)
        glViewport(0, 0, fw, fh)
        glClearColor(0.0, 0.0, 0.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
        vx, vy, vw, vh = self._viewport(fb)
        glViewport(vx, vy, vw, vh)
        glDisable(0x0B71)  # GL_DEPTH_TEST: the image is already resolved in software
        glUseProgram(self.program)
        glBindVertexArray(self.vao)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.tex)
        glUniform1i(self.u_tex, 0)
        glDrawArrays(GL_TRIANGLES, 0, 6)
        glBindVertexArray(0)
        if swap:
            glfw.swap_buffers(self.win)

    def grab(self, front: bool = True) -> np.ndarray:
        """Read the presented frame back from OpenGL (used by --gl-test)."""
        glFinish()
        fw, fh = glfw.get_framebuffer_size(self.win)
        glPixelStorei(GL_PACK_ALIGNMENT, 1)
        glReadBuffer(GL_FRONT if front else GL_BACK)
        raw = glReadPixels(0, 0, fw, fh, GL_RGB, GL_UNSIGNED_BYTE)
        arr = np.frombuffer(raw, dtype=np.uint8).reshape(fh, fw, 3)[::-1]
        return arr.copy()

    def run(self, game, fb) -> None:
        self.bind_input(game, fb)
        last = time.perf_counter()
        last_err_t = -1.0
        last_recover_t = -1.0

        def report_error(now: float) -> None:
            """Print a frame error at most twice a second.

            A persistent render error used to flood the console every frame,
            which made the window look frozen ("not responding") and buried the
            first traceback.  Rate-limiting keeps the original error readable.
            """
            nonlocal last_err_t
            if last_err_t >= 0.0 and now - last_err_t < 0.5:
                return
            last_err_t = now
            import sys, traceback
            traceback.print_exc(file=sys.stderr)
            sys.stderr.flush()

        def recover(now: float) -> None:
            # Rebuild cached layers at most once a second.  A persistent error
            # must not thrash build_story/build_ui every frame and make the
            # window feel frozen even though input is still polled.
            nonlocal last_recover_t
            if last_recover_t >= 0.0 and now - last_recover_t < 1.0:
                return
            last_recover_t = now
            game.ui_cache = None
            game.ui_key = None
            game.ui_epoch += 1
            if game.mode == "blueprint":
                game.mode = "halftone"

        while not glfw.window_should_close(self.win) and not game.should_quit:
            try:
                glfw.poll_events()
            except Exception:
                report_error(time.perf_counter())
            # Apply queued resolution / fullscreen switches at the frame
            # boundary — never inside a GLFW callback — then rebuild cleanly.
            try:
                self._apply_pending()
            except Exception:
                report_error(time.perf_counter())
            now = time.perf_counter()
            dt = now - last
            last = now
            fb = self.fb
            try:
                game.update(dt)
            except Exception:
                report_error(now)
            try:
                game.render(fb)
                self.present(fb)
            except Exception:
                report_error(now)
                recover(now)
                # Keep presenting so the window stays alive instead of freezing
                # on its last frame after a single bad frame.
                try:
                    self.present(fb)
                except Exception:
                    pass
        try:
            shutdown = getattr(game, "shutdown", None)
            if shutdown is not None:
                shutdown()
            else:
                game.bgm.stop()
        except Exception:
            pass
        self.close()

    def close(self) -> None:
        try:
            glDeleteTextures(1, [self.tex])
            glDeleteBuffers(1, [self.vbo])
            glDeleteVertexArrays(1, [self.vao])
            glDeleteProgram(self.program)
        finally:
            glfw.destroy_window(self.win)
            glfw.terminate()
