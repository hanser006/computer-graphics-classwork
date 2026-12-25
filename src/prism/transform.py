"""Hand-written homogeneous transforms, projections and vector helpers.

No numpy / glm math is used for the transforms: 3x3 matrices drive 2D UI and
puzzle effects, 4x4 matrices drive 3D props and the Aether Core.  The room uses
an isometric orthographic projection so that "depth" is a simple linear form.
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

Vec3 = tuple[float, float, float]
Mat3 = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]
Mat4 = tuple[
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
]


# ---------------------------------------------------------------------------
# 2D homogeneous transforms (3x3, column vectors)
# ---------------------------------------------------------------------------
def m3_identity() -> Mat3:
    return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def m3_mul(a: Mat3, b: Mat3) -> Mat3:
    return tuple(
        tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3))
        for i in range(3)
    )  # type: ignore[return-value]


def m3_translate(tx: float, ty: float) -> Mat3:
    return ((1.0, 0.0, tx), (0.0, 1.0, ty), (0.0, 0.0, 1.0))


def m3_rotate(deg: float) -> Mat3:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def m3_scale(sx: float, sy: float) -> Mat3:
    return ((sx, 0.0, 0.0), (0.0, sy, 0.0), (0.0, 0.0, 1.0))


def m3_shear(kx: float, ky: float) -> Mat3:
    return ((1.0, kx, 0.0), (ky, 1.0, 0.0), (0.0, 0.0, 1.0))


def m3_reflect_x() -> Mat3:
    return ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0))


def m3_reflect_y() -> Mat3:
    return ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def apply3(m: Mat3, p: tuple[float, float]) -> tuple[float, float]:
    x, y = p
    return (
        m[0][0] * x + m[0][1] * y + m[0][2],
        m[1][0] * x + m[1][1] * y + m[1][2],
    )


def apply3_many(m: Mat3, pts: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    return [apply3(m, p) for p in pts]


# ---------------------------------------------------------------------------
# 3D homogeneous transforms (4x4, column vectors)
# ---------------------------------------------------------------------------
def m4_identity() -> Mat4:
    return (
        (1.0, 0.0, 0.0, 0.0),
        (0.0, 1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def m4_mul(a: Mat4, b: Mat4) -> Mat4:
    return tuple(
        tuple(sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4))
        for i in range(4)
    )  # type: ignore[return-value]


def m4_translate(tx: float, ty: float, tz: float) -> Mat4:
    return (
        (1.0, 0.0, 0.0, tx),
        (0.0, 1.0, 0.0, ty),
        (0.0, 0.0, 1.0, tz),
        (0.0, 0.0, 0.0, 1.0),
    )


def m4_scale(sx: float, sy: float, sz: float) -> Mat4:
    return (
        (sx, 0.0, 0.0, 0.0),
        (0.0, sy, 0.0, 0.0),
        (0.0, 0.0, sz, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def m4_rot_x(deg: float) -> Mat4:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (
        (1.0, 0.0, 0.0, 0.0),
        (0.0, c, -s, 0.0),
        (0.0, s, c, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def m4_rot_y(deg: float) -> Mat4:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (
        (c, 0.0, s, 0.0),
        (0.0, 1.0, 0.0, 0.0),
        (-s, 0.0, c, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def m4_rot_z(deg: float) -> Mat4:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (
        (c, -s, 0.0, 0.0),
        (s, c, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def apply4(m: Mat4, p: Vec3) -> Vec3:
    x, y, z = p
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
        m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
        m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
    )


def apply4_dir(m: Mat4, v: Vec3) -> Vec3:
    x, y, z = v
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z,
        m[1][0] * x + m[1][1] * y + m[1][2] * z,
        m[2][0] * x + m[2][1] * y + m[2][2] * z,
    )


def euler_core_matrix(yaw: float, pitch: float, roll: float) -> Mat4:
    """Aether Core orientation: yaw about vertical Z, pitch about X, roll about Y."""
    return m4_mul(m4_mul(m4_rot_z(yaw), m4_rot_x(pitch)), m4_rot_y(roll))


# ---------------------------------------------------------------------------
# Vector helpers
# ---------------------------------------------------------------------------
def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def v_len(a: Vec3) -> float:
    return math.sqrt(v_dot(a, a))


def v_norm(a: Vec3) -> Vec3:
    length = v_len(a)
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return (a[0] / length, a[1] / length, a[2] / length)


# ---------------------------------------------------------------------------
# Isometric projector (orthographic axonometric)
# ---------------------------------------------------------------------------
class IsoProjector:
    """World (x right-back, y left-back, z up) -> screen pixels.

    sx = ox + (x - y) * cos(30°) * s
    sy = oy + (x + y) * sin(30°) * s - z * s
    Camera sits along (+1,+1,+1) looking at the back corner (0,0,0).
    """

    def __init__(self, ox: float, oy: float, s: float):
        self.ox = float(ox)
        self.oy = float(oy)
        self.s = float(s)
        self.cx = math.cos(math.radians(30.0)) * self.s
        self.cy = 0.5 * self.s
        self.cz = self.s
        self.view_dir = v_norm((1.0, 1.0, 1.0))

    def project(self, x: float, y: float, z: float = 0.0) -> tuple[float, float]:
        return (self.ox + (x - y) * self.cx, self.oy + (x + y) * self.cy - z * self.cz)

    def project3(self, p: Vec3) -> tuple[float, float]:
        return self.project(p[0], p[1], p[2])

    def depth(self, x: float, y: float, z: float = 0.0) -> float:
        # Larger = closer to the camera (used by the painter's algorithm).
        return x + y + 0.9 * z

    def depth3(self, p: Vec3) -> float:
        return self.depth(p[0], p[1], p[2])


def rotate_point_2d(px: float, py: float, deg: float) -> tuple[float, float]:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (px * c - py * s, px * s + py * c)
