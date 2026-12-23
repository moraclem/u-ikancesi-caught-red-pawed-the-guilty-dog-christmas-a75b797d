#!/usr/bin/env python3
"""Chef Biscuit Swears He Was Only Serving.

A purely procedural 1024x1024 picture, drawn with the standard library
alone: layered shapes, seeded fur strokes, soft shadows and warm bokeh,
then written out through a small hand-rolled PNG encoder.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
rng = random.Random(20261225)
pix = bytearray(W * H * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def blend_px(x, y, col, alpha):
    if 0 <= x < W and 0 <= y < H and alpha > 0:
        i = (y * W + x) * 3
        if alpha >= 255:
            pix[i], pix[i + 1], pix[i + 2] = col
        else:
            inv = 255 - alpha
            pix[i] = (pix[i] * inv + col[0] * alpha) // 255
            pix[i + 1] = (pix[i + 1] * inv + col[1] * alpha) // 255
            pix[i + 2] = (pix[i + 2] * inv + col[2] * alpha) // 255


_blend_tables = {}


def ellipse(cx, cy, rx, ry, col, alpha=255):
    """Filled ellipse, painted scanline by scanline.

    Translucent fills blend through per-channel byte tables, so a big
    soft shadow costs C-speed translation instead of a Python loop
    over every pixel it covers.
    """
    if rx <= 0 or ry <= 0:
        return
    tables = None
    if alpha < 255:
        key = (col, alpha)
        tables = _blend_tables.get(key)
        if tables is None:
            inv = 255 - alpha
            tables = tuple(
                bytes((v * inv + col[c] * alpha) // 255 for v in range(256))
                for c in range(3))
            _blend_tables[key] = tables
    y0 = max(0, int(cy - ry))
    y1 = min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        span = rx * math.sqrt(max(0.0, 1.0 - t * t))
        x0 = max(0, int(cx - span))
        x1 = min(W - 1, int(cx + span))
        if x1 < x0:
            continue
        i = (y * W + x0) * 3
        n = (x1 - x0 + 1) * 3
        if tables is None:
            pix[i:i + n] = bytes(col) * (x1 - x0 + 1)
        else:
            seg = pix[i:i + n]
            out = bytearray(n)
            out[0::3] = seg[0::3].translate(tables[0])
            out[1::3] = seg[1::3].translate(tables[1])
            out[2::3] = seg[2::3].translate(tables[2])
            pix[i:i + n] = out


def soft_ellipse(cx, cy, rx, ry, col, alpha):
    """Ellipse with a feathered rim, built from shrinking passes."""
    for k in range(6, 0, -1):
        f = 1.0 + 0.09 * k
        ellipse(cx, cy, rx * f, ry * f, col, max(4, alpha // (k + 2)))
    ellipse(cx, cy, rx, ry, col, alpha)


def polygon(points, col, alpha=255):
    ys = [p[1] for p in points]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        hits = []
        for a in range(n):
            x1, yy1 = points[a]
            x2, yy2 = points[(a + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                hits.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        hits.sort()
        for a in range(0, len(hits) - 1, 2):
            x0 = max(0, int(hits[a]))
            x1 = min(W - 1, int(hits[a + 1]))
            if x1 < x0:
                continue
            if alpha >= 255:
                i = (y * W + x0) * 3
                pix[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
            else:
                for x in range(x0, x1 + 1):
                    blend_px(x, y, col, alpha)


def stamp(cx, cy, r, col, alpha):
    ellipse(cx, cy, r, r, col, alpha)


def capsule(x1, y1, x2, y2, r, col, alpha=255):
    """Thick rounded stroke from one point to another."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.5, r * 0.45)))
    for s in range(steps + 1):
        t = s / steps
        stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col, alpha)


def stroke(x1, y1, x2, y2, width, col, alpha=200):
    """Thin painterly stroke: a short run of small blended dabs.

    The blend is inlined (no per-pixel function call) because the coat
    alone is thousands of these strokes.
    """
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / 1.6))
    half = width // 2
    inv = 255 - alpha
    ra, ga, ba = col[0] * alpha, col[1] * alpha, col[2] * alpha
    buf = pix
    for s in range(steps + 1):
        t = s / steps
        cx = int(x1 + (x2 - x1) * t)
        cy = int(y1 + (y2 - y1) * t)
        for dy in range(-half, half + 1):
            y = cy + dy
            if not 0 <= y < H:
                continue
            base = y * W * 3
            for dx in range(-half, half + 1):
                x = cx + dx
                if dx * dx + dy * dy <= half * half + 1 and 0 <= x < W:
                    i = base + x * 3
                    buf[i] = (buf[i] * inv + ra) // 255
                    buf[i + 1] = (buf[i + 1] * inv + ga) // 255
                    buf[i + 2] = (buf[i + 2] * inv + ba) // 255


def arc(cx, cy, rx, ry, a0, a1, width, col, alpha=255):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
    px = py = None
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        x = cx + rx * math.cos(a)
        y = cy + ry * math.sin(a)
        if px is not None:
            stroke(px, py, x, y, width, col, alpha)
        px, py = x, y


def vary(col, amt):
    return tuple(clamp(c + rng.randint(-amt, amt)) for c in col)


def fur(cx, cy, rx, ry, base, count, length=26, down=1.0, alpha=110):
    """Hundreds of short seeded strokes clipped to an ellipse."""
    for _ in range(count):
        a = rng.uniform(0, math.tau)
        rr = math.sqrt(rng.uniform(0, 1))
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        # Strokes mostly sweep downward and outward, like real coat.
        ang = math.pi / 2 * down + (x - cx) / max(rx, 1) * 0.55
        ang += rng.uniform(-0.35, 0.35)
        ln = length * rng.uniform(0.5, 1.25)
        tone = rng.choice((-34, -20, -9, 0, 12, 24, 38))
        col = tuple(clamp(c + tone + rng.randint(-7, 7)) for c in base)
        stroke(x, y, x + ln * math.cos(ang), y + ln * math.sin(ang),
               rng.choice((3, 3, 4, 5)), col, alpha)


def dabs(cx, cy, rx, ry, col, count, alpha=42, size=9):
    for _ in range(count):
        a = rng.uniform(0, math.tau)
        rr = math.sqrt(rng.uniform(0, 1))
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        ellipse(x, y, rng.uniform(3, size), rng.uniform(2, size * 0.55),
                vary(col, 16), alpha)


# ---------------------------------------------------------------- scene

def background():
    top = (46, 18, 16)
    mid = (104, 42, 28)
    low = (74, 30, 22)
    for y in range(H):
        t = y / H
        if t < 0.55:
            f = t / 0.55
            col = tuple(int(top[i] + (mid[i] - top[i]) * f) for i in range(3))
        else:
            f = (t - 0.55) / 0.45
            col = tuple(int(mid[i] + (low[i] - mid[i]) * f) for i in range(3))
        # A warm pool of light behind the dog, cached by glow level.
        row = bytearray()
        cache = {}
        for x in range(0, W, 4):
            glow = max(0.0, 1.0 - math.hypot(x - 590, y - 400) / 720)
            level = int(glow * 40)
            c = cache.get(level)
            if c is None:
                g = level / 40
                c = bytes(clamp(col[i] + g * (58, 34, 12)[i])
                          for i in range(3))
                cache[level] = c
            row += c * 4
        i = y * W * 3
        pix[i:i + W * 3] = row[:W * 3]
    dabs(512, 360, 540, 380, (128, 58, 34), 420, alpha=26, size=16)
    dabs(512, 360, 540, 380, (52, 22, 18), 300, alpha=24, size=14)


def tree_and_lights():
    # Blurred Christmas tree down the left edge.
    for cx, cy, rx, ry in ((120, 300, 150, 190), (105, 470, 175, 210),
                           (95, 650, 190, 220)):
        soft_ellipse(cx, cy, rx, ry, (24, 62, 40), 210)
    for _ in range(260):
        x = rng.gauss(110, 95)
        y = rng.uniform(150, 800)
        stroke(x, y, x + rng.uniform(-16, 16), y + rng.uniform(8, 26),
               4, vary((34, 92, 52), 22), 120)
    # Bokeh baubles and fairy lights.
    for _ in range(44):
        x = rng.gauss(120, 110)
        y = rng.uniform(130, 790)
        col = rng.choice(((255, 196, 84), (255, 120, 90), (255, 226, 150),
                          (140, 220, 190), (240, 80, 80)))
        r = rng.uniform(4, 12)
        ellipse(x, y, r * 1.9, r * 1.9, col, 26)
        ellipse(x, y, r, r, col, 125)
        ellipse(x - r * 0.3, y - r * 0.3, r * 0.32, r * 0.32,
                (255, 250, 230), 200)
    # String of lights sagging across the top.
    for s in range(46):
        t = s / 45
        x = 20 + t * 984
        y = 34 + 66 * math.sin(t * math.pi) + 10 * math.sin(t * 9)
        col = rng.choice(((255, 205, 92), (255, 140, 100), (255, 235, 170)))
        ellipse(x, y, 15, 15, col, 40)
        ellipse(x, y, 6, 6, col, 230)


GOLD = (196, 138, 76)
GOLD_LIGHT = (226, 176, 108)
GOLD_DARK = (138, 90, 46)
CREAM = (246, 226, 192)
EAR = (104, 62, 34)


def dog_body_and_arms():
    # Soft shadow the dog casts on the wall.
    soft_ellipse(628, 470, 330, 340, (30, 12, 10), 120)
    # Body and cream chest, mostly hidden later by the table.
    ellipse(590, 790, 315, 300, GOLD_DARK)
    ellipse(590, 775, 295, 285, GOLD)
    ellipse(590, 800, 175, 215, CREAM)
    fur(590, 780, 285, 270, GOLD, 900, length=30)
    fur(590, 800, 165, 205, CREAM, 420, length=26)
    # Raised arms, bent at the elbow, ending where the paws will sit.
    capsule(385, 720, 300, 600, 58, GOLD_DARK)
    capsule(385, 715, 302, 598, 50, GOLD)
    capsule(800, 720, 888, 598, 58, GOLD_DARK)
    capsule(798, 715, 886, 596, 50, GOLD)
    fur(340, 650, 70, 95, GOLD, 260, length=22)
    fur(845, 650, 70, 95, GOLD, 260, length=22)


def paw(cx, cy, tilt):
    """One raised paw, pad to the camera, gravy and all."""
    ellipse(cx + 7, cy + 10, 82, 100, (90, 54, 28), 160)
    ellipse(cx, cy, 80, 98, GOLD)
    fur(cx, cy, 72, 90, GOLD, 300, length=20)
    # Toe beans and the big pad.
    for dx, dy in ((-46, -58), (-16, -74), (16, -74), (46, -58)):
        ellipse(cx + dx, cy + dy, 17, 23, (128, 72, 60))
        ellipse(cx + dx - 5, cy + dy - 8, 6, 8, (178, 114, 98), 200)
    ellipse(cx, cy + 22, 40, 46, (128, 72, 60))
    ellipse(cx - 13, cy + 4, 14, 17, (180, 116, 100), 190)
    # Gravy smeared across the pad: the evidence.
    for _ in range(9):
        x = cx + rng.uniform(-52, 52)
        y = cy + rng.uniform(-40, 62)
        ellipse(x, y, rng.uniform(9, 26), rng.uniform(5, 13),
                vary((122, 72, 30), 18), 150)
    ellipse(cx + tilt * 30, cy - 88, 10, 10, (96, 168, 62))  # one pea


def dog_head():
    # Floppy ears first, framing the face.
    for cx, sgn in ((338, -1), (842, 1)):
        ellipse(cx, 452, 96, 218, (74, 42, 24))
        ellipse(cx - sgn * 8, 442, 84, 202, EAR)
        fur(cx, 452, 78, 196, EAR, 650, length=34)
        ellipse(cx + sgn * 26, 500, 34, 120, (128, 80, 46), 110)
    # Skull: dark rim, golden coat, lit forehead and cheeks.
    ellipse(598, 408, 272, 256, GOLD_DARK)
    ellipse(590, 398, 264, 248, GOLD)
    ellipse(590, 300, 205, 150, GOLD_LIGHT, 150)
    ellipse(448, 500, 105, 105, GOLD_LIGHT, 110)
    ellipse(732, 500, 105, 105, GOLD_LIGHT, 110)
    fur(590, 398, 256, 240, GOLD, 2100, length=28)
    # Cream blaze running down to the muzzle.
    ellipse(590, 430, 92, 190, CREAM, 120)
    fur(590, 430, 86, 182, CREAM, 520, length=24)
    # Muzzle.
    ellipse(590, 566, 158, 112, (214, 182, 140))
    ellipse(590, 556, 150, 104, CREAM)
    fur(590, 560, 142, 96, CREAM, 620, length=18)
    # Gravy all round the chops, plus a cranberry blob on one cheek.
    for _ in range(16):
        a = rng.uniform(0.15, math.pi - 0.15)
        x = 590 + 128 * math.cos(a) * rng.uniform(0.55, 1.0)
        y = 566 + 88 * math.sin(a) * rng.uniform(0.6, 1.0)
        ellipse(x, y, rng.uniform(12, 34), rng.uniform(6, 16),
                vary((126, 74, 30), 20), 165)
    ellipse(716, 566, 17, 14, (168, 28, 38))
    ellipse(710, 560, 6, 5, (235, 120, 120), 220)
    ellipse(468, 522, 11, 11, (96, 168, 62))  # pea stuck to his cheek


def chef_hat():
    # Tilted toque: the whole alibi in one hat.
    soft_ellipse(566, 196, 215, 60, (70, 36, 22), 110)
    for cx, cy, r in ((430, 150, 88), (520, 104, 104), (624, 98, 100),
                      (716, 140, 84), (574, 150, 112)):
        ellipse(cx, cy, r, r * 0.82, (224, 216, 200))
    for cx, cy, r in ((430, 142, 80), (520, 96, 96), (624, 90, 92),
                      (716, 132, 76), (574, 140, 104)):
        ellipse(cx, cy, r, r * 0.8, (250, 246, 238))
    dabs(574, 128, 190, 78, (232, 222, 204), 130, alpha=60, size=13)
    # Band, slightly askew.
    polygon([(398, 196), (752, 168), (758, 240), (404, 268)],
            (240, 234, 222))
    polygon([(398, 196), (752, 168), (754, 196), (400, 224)],
            (255, 252, 244))
    for x in range(430, 740, 44):
        y = 238 - (x - 398) * 0.079
        stroke(x, y - 34, x + 4, y, 5, (206, 196, 178), 150)
    # One gravy splat on the hat gives the game away.
    ellipse(668, 118, 30, 20, (126, 74, 30), 210)
    ellipse(700, 140, 13, 9, (126, 74, 30), 200)
    ellipse(660, 110, 10, 6, (196, 140, 84), 220)


def face():
    # Raised, worried brows.
    arc(492, 330, 74, 44, math.pi * 1.08, math.pi * 1.92, 13,
        (96, 58, 30), 235)
    arc(690, 330, 74, 44, math.pi * 1.08, math.pi * 1.92, 13,
        (96, 58, 30), 235)
    # Huge wide eyes, pupils slid sideways toward the viewer.
    for cx in (492, 690):
        ellipse(cx, 402, 66, 76, (120, 76, 42))
        ellipse(cx, 400, 60, 70, (252, 250, 244))
        # Pupils slid hard sideways and down, toward the ruined platter.
        ellipse(cx - 27, 410, 31, 36, (84, 48, 26))
        ellipse(cx - 27, 410, 25, 30, (38, 22, 16))
        ellipse(cx - 38, 396, 10, 12, (255, 255, 255))
        ellipse(cx - 15, 426, 5, 6, (255, 255, 255), 220)
        arc(cx, 398, 62, 72, math.pi * 1.12, math.pi * 1.88, 7,
            (96, 58, 30), 220)
    # Big nose with a cranberry-red tip.
    ellipse(590, 528, 62, 46, (52, 34, 30))
    ellipse(590, 520, 56, 40, (74, 48, 42))
    ellipse(566, 504, 20, 12, (168, 132, 118), 210)
    ellipse(612, 540, 13, 10, (178, 34, 42), 235)
    ellipse(608, 536, 5, 4, (240, 140, 140), 230)
    # Tight, wobbly, innocent mouth with one tooth showing.
    pts = [(512, 618), (548, 606), (578, 620), (606, 606), (638, 620),
           (668, 610)]
    for a in range(len(pts) - 1):
        stroke(pts[a][0], pts[a][1], pts[a + 1][0], pts[a + 1][1],
               8, (92, 54, 40), 240)
    polygon([(574, 616), (600, 616), (598, 640), (577, 640)],
            (252, 248, 238))
    stroke(590, 528 + 44, 590, 606, 6, (150, 112, 84), 200)


def table():
    # Cloth-covered table across the foreground.
    polygon([(0, 742), (1024, 716), (1024, 1024), (0, 1024)],
            (226, 206, 178))
    polygon([(0, 742), (1024, 716), (1024, 792), (0, 822)],
            (246, 232, 206))
    for y in range(742, 1024, 6):
        f = (y - 742) / 282
        col = tuple(clamp(c - f * 46) for c in (246, 232, 206))
        polygon([(0, y), (1024, y - 26), (1024, y - 20), (0, y + 6)],
                col, 90)
    # Red runner stripe and cloth folds.
    polygon([(0, 806), (1024, 780), (1024, 818), (0, 846)], (150, 38, 40))
    polygon([(0, 806), (1024, 780), (1024, 792), (0, 818)], (178, 54, 54))
    for x in range(60, 1024, 130):
        stroke(x, 850, x - 26, 1010, 7, (196, 172, 142), 110)
    dabs(512, 890, 520, 140, (240, 224, 196), 260, alpha=40, size=13)
    # Gravy paw-prints trailing across the cloth toward Biscuit.
    for cx, cy, s in ((688, 900, 1.0), (640, 852, 0.85), (700, 806, 0.7)):
        ellipse(cx, cy, 26 * s, 20 * s, (130, 80, 36), 175)
        for dx in (-26, -9, 9, 26):
            ellipse(cx + dx * s, cy - 26 * s, 8 * s, 10 * s,
                    (130, 80, 36), 175)


def ruined_dinner():
    # The platter, front and centre-left: picked clean.
    soft_ellipse(312, 902, 282, 92, (90, 60, 40), 130)
    ellipse(312, 884, 278, 88, (168, 168, 176))
    ellipse(312, 876, 262, 80, (214, 214, 220))
    ellipse(312, 876, 222, 62, (188, 188, 196))
    # Gravy pool and cranberry splat left behind.
    ellipse(392, 892, 118, 34, (128, 76, 32), 215)
    ellipse(360, 884, 52, 15, (176, 118, 62), 200)
    ellipse(168, 896, 44, 16, (164, 30, 40), 220)
    ellipse(150, 888, 16, 7, (226, 104, 104), 210)
    # Turkey skeleton: a tall picked-clean carcass, ribs outlined so
    # they read at thumbnail size, and two bare drumstick bones.
    ellipse(272, 838, 136, 62, (176, 140, 102))
    ellipse(272, 828, 126, 56, (232, 208, 170))
    ellipse(272, 818, 96, 42, (244, 226, 192))
    for k in range(6):
        x = 192 + k * 32
        arc(x, 862, 27, 40, math.pi * 1.05, math.pi * 1.95, 10,
            (150, 116, 80), 245)
        arc(x, 860, 27, 40, math.pi * 1.05, math.pi * 1.95, 6,
            (252, 246, 230), 250)
    capsule(176, 824, 376, 814, 11, (150, 116, 80))
    capsule(176, 822, 376, 812, 7, (252, 246, 230))
    for x1, y1, x2, y2 in ((350, 826, 452, 772), (206, 820, 128, 758)):
        capsule(x1, y1, x2, y2, 13, (238, 226, 200))
        capsule(x1, y1, x2, y2, 7, (252, 248, 236))
        ellipse(x2 - 10, y2 - 6, 17, 15, (252, 248, 236))
        ellipse(x2 + 12, y2 + 4, 16, 14, (246, 238, 220))
    # A few meat scraps nobody got to.
    for cx, cy in ((238, 862), (322, 856), (286, 876)):
        ellipse(cx, cy, rng.uniform(20, 34), rng.uniform(10, 16),
                vary((158, 102, 58), 16))
    # Scattered peas and carrot batons across the cloth.
    for _ in range(46):
        x = rng.gauss(430, 260)
        y = rng.uniform(790, 985)
        ellipse(x, y, 9, 9, vary((92, 164, 60), 18))
        ellipse(x - 3, y - 3, 3, 3, (196, 238, 160), 220)
    for _ in range(12):
        x = rng.gauss(500, 300)
        y = rng.uniform(800, 970)
        a = rng.uniform(0, math.tau)
        capsule(x, y, x + 44 * math.cos(a), y + 44 * math.sin(a), 8,
                vary((232, 124, 44), 16))
    # Toppled wine glass on the right, spill and all.
    ellipse(856, 918, 118, 26, (140, 26, 40), 205)
    ellipse(820, 910, 48, 12, (196, 70, 80), 190)
    polygon([(792, 856), (884, 838), (902, 892), (812, 908)],
            (206, 228, 234), 120)
    polygon([(884, 838), (902, 892), (926, 888), (910, 846)],
            (226, 242, 246), 150)
    capsule(806, 884, 742, 902, 7, (214, 234, 240), 180)
    ellipse(736, 904, 30, 9, (214, 234, 240), 170)
    arc(850, 872, 52, 30, math.pi * 0.1, math.pi * 0.9, 5,
        (255, 255, 255), 190)


def finish():
    # Feathered dark corners pull the eye onto the face without the
    # banding a hard radial ramp would leave. No per-pixel grain:
    # the fur strokes already carry the texture, and grain would push
    # the PNG past the size gate for nothing.
    for cx, cy in ((0, 0), (W, 0), (0, H), (W, H)):
        soft_ellipse(cx, cy, 230, 230, (22, 9, 7), 30)


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        row = pix[y * stride:(y + 1) * stride]
        # Sub filter: each byte stored against its left neighbour.
        filt = bytearray(stride)
        for i in range(stride):
            left = row[i - 3] if i >= 3 else 0
            filt[i] = (row[i] - left) & 0xFF
        raw.append(1)
        raw += filt

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    background()
    tree_and_lights()
    dog_body_and_arms()
    dog_head()
    chef_hat()
    face()
    paw(282, 512, -1)
    paw(900, 496, 1)
    table()
    ruined_dinner()
    finish()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    size = write_png(out)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
