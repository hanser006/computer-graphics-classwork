"""Polyhedral models and a tiny painter's-algorithm 3D renderer.

Shapes are represented as boundary meshes (vertices + planar faces): boxes,
n-gonal prisms and a regular icosahedron generated from the golden ratio.  The
renderer performs normal computation, flat Lambert shading, back-face culling,
depth sorting and scan-line rasterization of every projected polygon.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Iterable, Sequence

from . import theme as T
from .raster import Framebuffer, lerp_color, scale_color
from .transform import (
    IsoProjector, Mat4, Vec3, apply4, apply4_dir, m4_identity, v_cross, v_dot, v_len, v_norm, v_sub,
)

LIGHT = v_norm((0.35, 0.25, 0.90))

Face = tuple[list[Vec3], tuple[int, int, int], Vec3]


def make_face(points: Sequence[Vec3], color, normal: Vec3 | None = None) -> Face:
    pts = [tuple(map(float, p)) for p in points]
    if normal is None:
        normal = v_norm(v_cross(v_sub(pts[1], pts[0]), v_sub(pts[2], pts[0])))
    return (pts, tuple(color), normal)  # type: ignore[arg-type]


def box_faces(
    x0: float, y0: float, z0: float, x1: float, y1: float, z1: float,
    color, top_color=None, side_color=None,
) -> list[Face]:
    c = tuple(color)
    top = tuple(top_color) if top_color is not None else c
    side = tuple(side_color) if side_color is not None else c
    return [
        make_face([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], c, (0.0, 0.0, -1.0)),
        make_face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], top, (0.0, 0.0, 1.0)),
        make_face([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], side, (1.0, 0.0, 0.0)),
        make_face([(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], side, (-1.0, 0.0, 0.0)),
        make_face([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], side, (0.0, 1.0, 0.0)),
        make_face([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], side, (0.0, -1.0, 0.0)),
    ]


def prism_faces(
    cx: float, cy: float, z0: float, z1: float, radius: float, sides: int,
    color, top_color=None, phase: float = 0.0, side_colors: Sequence[tuple[int, int, int]] | None = None,
) -> list[Face]:
    """Regular n-gonal prism around the vertical axis."""
    pts_bottom: list[Vec3] = []
    pts_top: list[Vec3] = []
    for i in range(sides):
        a = phase + 2.0 * math.pi * i / sides
        x, y = cx + radius * math.cos(a), cy + radius * math.sin(a)
        pts_bottom.append((x, y, z0))
        pts_top.append((x, y, z1))
    faces: list[Face] = []
    top = tuple(top_color) if top_color is not None else tuple(color)
    faces.append(make_face(pts_top, top, (0.0, 0.0, 1.0)))
    faces.append(make_face(list(reversed(pts_bottom)), tuple(color), (0.0, 0.0, -1.0)))
    for i in range(sides):
        j = (i + 1) % sides
        a = phase + 2.0 * math.pi * (i + 0.5) / sides
        n = (math.cos(a), math.sin(a), 0.0)
        c = tuple(side_colors[i % len(side_colors)]) if side_colors else tuple(color)
        faces.append(make_face([pts_bottom[i], pts_bottom[j], pts_top[j], pts_top[i]], c, n))
    return faces


# ---------------------------------------------------------------------------
# Icosahedron (12 vertices, 30 edges, 20 triangular faces)
# ---------------------------------------------------------------------------
def build_icosahedron(radius: float = 1.0):
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    raw = []
    for a in (-1.0, 1.0):
        for b in (-phi, phi):
            raw.append((0.0, a, b))
            raw.append((a, b, 0.0))
            raw.append((b, 0.0, a))
    # normalise to requested radius
    verts: list[Vec3] = []
    for v in raw:
        length = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
        verts.append((v[0] / length * radius, v[1] / length * radius, v[2] / length * radius))

    palette = [
        (48, 202, 224), (72, 228, 234), (38, 172, 204), (96, 240, 236),
        (52, 212, 226), (80, 232, 232), (40, 180, 208), (66, 222, 230),
    ]
    faces: list[tuple[int, int, int, tuple[int, int, int]]] = []
    n = len(verts)
    for i, j, k in itertools.combinations(range(n), 3):
        a, b, c = verts[i], verts[j], verts[k]
        normal = v_cross(v_sub(b, a), v_sub(c, a))
        if v_len(normal) < 1e-9:
            continue
        normal = v_norm(normal)
        d = v_dot(normal, a)
        dists = [v_dot(normal, p) - d for p in verts]
        if all(x <= 1e-6 for x in dists) or all(x >= -1e-6 for x in dists):
            centroid = ((a[0] + b[0] + c[0]) / 3.0, (a[1] + b[1] + c[1]) / 3.0, (a[2] + b[2] + c[2]) / 3.0)
            if v_dot(normal, centroid) < 0.0:
                j, k = k, j
            faces.append((i, j, k, palette[len(faces) % len(palette)]))
    return verts, faces


def icosa_edges(faces) -> list[tuple[int, int]]:
    edges: set[tuple[int, int]] = set()
    for i, j, k, *_ in faces:
        for a, b in ((i, j), (j, k), (k, i)):
            edges.add((a, b) if a < b else (b, a))
    return sorted(edges)


ICO_VERTS, ICO_FACES = build_icosahedron(1.0)
ICO_EDGES = icosa_edges(ICO_FACES)


def shade_color(base, normal: Vec3, light: Vec3 = LIGHT, ambient: float = 0.68, diffuse: float = 0.42):
    f = ambient + diffuse * max(0.0, v_dot(normal, light))
    return scale_color(base, f)


def draw_faces(
    fb: Framebuffer, faces: Sequence[Face], proj: IsoProjector,
    wire: bool = False, outline=T.INK, outline_width: int = 2,
    wire_color=T.CYAN, wire_width: int = 1, vertex_color=T.CREAM,
    cull: bool = True, sort: bool = True, dot_radius: int = 2,
    alpha: float = 1.0, light: Vec3 = LIGHT,
) -> int:
    """Render world-space faces with the painter's algorithm."""
    if wire:
        seen: set[tuple[int, int]] = set()
        vertices: set[tuple[int, int]] = set()
        for pts, _color, _normal in faces:
            p2 = [proj.project3(p) for p in pts]
            n = len(p2)
            for i in range(n):
                a = (int(round(p2[i][0])), int(round(p2[i][1])))
                b = (int(round(p2[(i + 1) % n][0])), int(round(p2[(i + 1) % n][1])))
                key = (a, b) if a <= b else (b, a)
                if key not in seen:
                    seen.add(key)
                    fb.line(a[0], a[1], b[0], b[1], wire_color, wire_width, alpha=alpha, caps=False)
                vertices.add(a)
                vertices.add(b)
        if dot_radius > 0:
            for x, y in vertices:
                fb.fill_circle(x, y, dot_radius, vertex_color)
        return len(seen)

    items: list[tuple[float, list[tuple[float, float]], tuple[int, int, int]]] = []
    for pts, color, normal in faces:
        if cull and v_dot(normal, proj.view_dir) <= 1e-4:
            continue
        depth = sum(proj.depth3(p) for p in pts) / len(pts)
        p2 = [proj.project3(p) for p in pts]
        items.append((depth, p2, shade_color(color, normal, light)))
    if sort:
        items.sort(key=lambda it: it[0])
    for _depth, p2, col in items:
        fb.polygon(p2, col, alpha=alpha)
        if outline is not None and outline_width > 0:
            fb.polygon_outline(p2, outline, width=outline_width, closed=True, caps=False)
    return len(items)


def draw_icosa(
    fb: Framebuffer, proj: IsoProjector, matrix: Mat4, radius: float = 1.0,
    fill: bool = True, wire: bool = False, ghost: bool = False,
    edge_color=T.INK, edge_width: int = 2, face_alpha: float = 1.0,
    vertex_dots: bool = True, dot_color=T.CREAM_LIGHT, light: Vec3 = LIGHT,
    tint=None, wire_alpha: float = 1.0,
) -> None:
    """Render the unit icosahedron rotated by matrix around the projector origin."""
    verts = [apply4(matrix, (v[0] * radius, v[1] * radius, v[2] * radius)) for v in ICO_VERTS]
    p2 = [proj.project3(v) for v in verts]

    if ghost or wire or not fill:
        col = edge_color
        for a, b in ICO_EDGES:
            fb.line(p2[a][0], p2[a][1], p2[b][0], p2[b][1], col, edge_width, alpha=wire_alpha, caps=False)
        if vertex_dots:
            for x, y in p2:
                fb.fill_circle(x, y, 2 if wire else 1, dot_color, wire_alpha)
        return

    items: list[tuple[float, list[tuple[float, float]], tuple[int, int, int], tuple[int, int, int]]] = []
    for i, j, k, base in ICO_FACES:
        a, b, c = verts[i], verts[j], verts[k]
        n = v_norm(v_cross(v_sub(b, a), v_sub(c, a)))
        if v_dot(n, proj.view_dir) <= 0.0:
            continue
        depth = (proj.depth3(a) + proj.depth3(b) + proj.depth3(c)) / 3.0
        col = shade_color(tint if tint is not None else base, n, light)
        items.append((depth, [p2[i], p2[j], p2[k]], col, (i, j, k)))
    items.sort(key=lambda it: it[0])
    for _depth, tri, col, _idx in items:
        fb.polygon(tri, col, alpha=face_alpha)
        if edge_color is not None and edge_width > 0:
            fb.polygon_outline(tri, edge_color, width=edge_width, closed=True, caps=False)
    if vertex_dots:
        # only vertices on the silhouette / front side add sparkle; keep all small
        for x, y in p2:
            fb.fill_circle(x, y, 2, dot_color, 0.9)
