"""Shared palette for the warm isometric chamber and its holographic UI."""
from __future__ import annotations

# Night backdrop / ink
BG = (24, 18, 38)
BG_DEEP = (14, 11, 26)
INK = (35, 23, 46)
INK_SOFT = (78, 52, 92)
SHADOW = (10, 8, 22)

# Chamber
CORAL = (224, 120, 98)
CORAL_LIGHT = (244, 160, 126)
CORAL_DEEP = (190, 94, 90)
CREAM = (246, 214, 176)
CREAM_LIGHT = (255, 236, 208)
CREAM_DEEP = (228, 184, 146)
PLUM = (104, 62, 102)
PLUM_DARK = (58, 36, 72)
PLUM_DEEP = (42, 27, 56)
MAUVE = (150, 86, 112)

# Portal / tech
CYAN = (52, 230, 230)
CYAN_BRIGHT = (166, 255, 250)
CYAN_SOFT = (96, 214, 224)
CYAN_DIM = (38, 132, 152)
CYAN_DARK = (20, 72, 96)
TEAL_DEEP = (15, 42, 62)

# Accents
AMBER = (255, 194, 88)
AMBER_BRIGHT = (255, 228, 156)
GREEN = (112, 240, 184)
GREEN_DIM = (44, 150, 126)
RED = (255, 112, 118)

# Prism pillar runes: the third seal cycles through these four colours.
PILLAR_COLORS = (CYAN, AMBER, CREAM_LIGHT, CORAL_LIGHT)
PILLAR_TARGET = (0, 1, 2)   # wall banner order: cyan, amber, cream

# UI — restrained sci-fi chrome: one primary accent (CYAN), semantic
# AMBER/GREEN/RED, and a single low-saturation border tone for all edges.
PANEL = (20, 22, 38)
PANEL_DEEP = (13, 16, 34)
PANEL_EDGE = (64, 82, 118)
CARD = (15, 19, 36)
WHITE = (244, 240, 236)
MUTED = (166, 156, 190)
DIM = (104, 98, 138)
