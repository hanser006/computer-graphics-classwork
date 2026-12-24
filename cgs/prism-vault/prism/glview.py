"""OpenGL 3.3 display layer.

The software rasterizer finishes a complete 1280x800 RGB image in RAM.  This
module owns a GLFW window, a 2D texture and a fullscreen quad.  Each frame the
framebuffer is uploaded with glTexSubImage2D and drawn with a 15-line GLSL
program - OpenGL does no line, polygon, fill, clipping, transform or text work.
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


class GLView:
    def __init__(self, width: int, height: int, title: str, visible: bool = True):
        self.fb_w, self.fb_h = width, height
        self._glfw_error = ""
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
        self.win = glfw.create_window(width, height, title, None, None)
        if not self.win:
            glfw.terminate()
            raise RuntimeError(f"Could not create an OpenGL 3.3 window: {self._glfw_error}")
        glfw.make_context_current(self.win)
        glfw.swap_interval(1)
        glfw.set_window_size_limits(self.win, width, height, width, height)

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
        glBufferData(GL_ARRAY_BUFFER, verts.nbytes, verts, GL_STATIC_DRAW)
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
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB8, width, height, 0, GL_RGB, GL_UNSIGNED_BYTE, None)

    def _on_glfw_error(self, code, description) -> None:
        self._glfw_error = f"{code}: {description}"

    @staticmethod
    def _gl_str(name: int) -> str:
        raw = glGetString(name)
        return raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)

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
        def to_fb(x, y):
            ww, wh = glfw.get_window_size(self.win)
            return (x * fb.w / max(1, ww), y * fb.h / max(1, wh))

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
            game.on_key(key, action, mods)

        @_safe
        def on_cursor(_win, x, y):
            fx, fy = to_fb(x, y)
            game.on_mouse_move(fx, fy)

        @_safe
        def on_mouse(_win, button, action, _mods):
            if button == glfw.MOUSE_BUTTON_LEFT and action == glfw.PRESS:
                x, y = glfw.get_cursor_pos(self.win)
                fx, fy = to_fb(x, y)
                game.on_mouse_down(fx, fy, 0)

        glfw.set_key_callback(self.win, on_key)
        glfw.set_cursor_pos_callback(self.win, on_cursor)
        glfw.set_mouse_button_callback(self.win, on_mouse)

    # ------------------------------------------------------------------ frame
    def present(self, fb, swap: bool = True) -> None:
        glfw.make_context_current(self.win)
        data = np.ascontiguousarray(fb.px, dtype=np.uint8)
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.tex)
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, fb.w, fb.h, GL_RGB, GL_UNSIGNED_BYTE, data)
        fw, fh = glfw.get_framebuffer_size(self.win)
        glViewport(0, 0, fw, fh)
        glClearColor(0.055, 0.043, 0.09, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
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
        while not glfw.window_should_close(self.win) and not game.should_quit:
            glfw.poll_events()
            now = time.perf_counter()
            dt = now - last
            last = now
            try:
                game.update(dt)
                game.render(fb)
                self.present(fb)
            except Exception:
                import sys, traceback
                traceback.print_exc(file=sys.stderr)
                sys.stderr.flush()
                # Keep the window alive on a single bad frame instead of dying.
                # Reset the mode to a known-good state so repeated crashes stop.
                if game.mode == "blueprint":
                    game.mode = "halftone"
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
