#!/usr/bin/env python3
"""Loaf Achieved - a flour-dusted robot hoists its first sourdough.

Pure-stdlib procedural render: span-fill rasteriser, 2x supersampling,
box downsample to 1024x1024, PNG written with zlib/struct.
Writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png, or ./output/).
"""
import hashlib
import math
import os
import struct
import sys
import zlib

S = 2
W = 1024 * S
H = 1024 * S
buf = bytearray(W * H * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


def span(y, x0, x1, color, alpha=1.0):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    base = y * W * 3
    if alpha >= 0.999:
        n = x1 - x0 + 1
        buf[base + x0 * 3: base + (x1 + 1) * 3] = bytes(color) * n
    else:
        ia = 1.0 - alpha
        r, g, b = color
        for x in range(x0, x1 + 1):
            i = base + x * 3
            buf[i] = clamp(buf[i] * ia + r * alpha)
            buf[i + 1] = clamp(buf[i + 1] * ia + g * alpha)
            buf[i + 2] = clamp(buf[i + 2] * ia + b * alpha)


def rect(x, y, w, h, color, alpha=1.0):
    for yy in range(int(y * S), int((y + h) * S)):
        span(yy, x * S, (x + w) * S - 1, color, alpha)


def vgrad(x, y, w, h, top, bottom):
    y0, y1 = int(y * S), int((y + h) * S)
    for yy in range(y0, y1):
        t = (yy - y0) / max(1, y1 - y0 - 1)
        span(yy, x * S, (x + w) * S - 1, mix(top, bottom, t))


def ellipse(cx, cy, rx, ry, color, alpha=1.0, angle=0.0, grad=None):
    """Filled ellipse; grad=(top,bottom) shades by vertical position."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    ca, sa = math.cos(angle), math.sin(angle)
    ext_y = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
    y0, y1 = int(cy - ext_y), int(cy + ext_y)
    # quadratic coefficients for rotated ellipse, per row dy
    # ((dx*ca+dy*sa)/rx)^2 + ((-dx*sa+dy*ca)/ry)^2 = 1
    A = (ca / rx) ** 2 + (sa / ry) ** 2
    for yy in range(y0, y1 + 1):
        dy = yy - cy
        B = 2 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
        C = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
        disc = B * B - 4 * A * C
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        dx0 = (-B - sq) / (2 * A)
        dx1 = (-B + sq) / (2 * A)
        col = color
        if grad is not None:
            t = (yy - y0) / max(1, y1 - y0)
            col = mix(grad[0], grad[1], t)
        span(yy, cx + dx0, cx + dx1, col, alpha)


def polygon(points, color, alpha=1.0, grad=None):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= yy < yy2) or (yy2 <= yy < yy1):
                xs.append(x1 + (yy - yy1) * (x2 - x1) / (yy2 - yy1))
        if len(xs) < 2:
            continue
        xs.sort()
        col = color
        if grad is not None:
            t = (yy - y0) / max(1, y1 - y0)
            col = mix(grad[0], grad[1], t)
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i], xs[i + 1], col, alpha)


def line(x1, y1, x2, y2, width, color, alpha=1.0):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist * S / max(2.0, width * S * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                width / 2, width / 2, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
    steps = 90
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], width, color, alpha)
        prev = p


def rrect(x, y, w, h, r, color, alpha=1.0, grad=None):
    # rounded rect via central rect + corner ellipses; grad approximated by rows
    y0, y1 = int(y * S), int((y + h) * S)
    for yy in range(y0, y1):
        v = yy / S
        inset = 0.0
        if v < y + r:
            d = (y + r) - v
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        elif v > y + h - r:
            d = v - (y + h - r)
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        col = color
        if grad is not None:
            col = mix(grad[0], grad[1], (yy - y0) / max(1, y1 - y0))
        span(yy, (x + inset) * S, (x + w - inset) * S - 1, col, alpha)


# palette
TEAL_D = (16, 52, 50)
TEAL = (24, 78, 72)
TEAL_L = (38, 105, 94)
CREAM = (250, 238, 214)
CREAM_D = (222, 199, 164)
STEEL = (196, 205, 200)
STEEL_D = (128, 143, 140)
FACE = (22, 42, 46)
AMBER = (255, 183, 64)
AMBER_L = (255, 224, 150)
SAGE = (126, 160, 118)
SAGE_D = (92, 126, 88)
BREAD = (205, 138, 62)
BREAD_L = (238, 183, 102)
BREAD_D = (150, 88, 36)
WOOD = (146, 96, 54)
WOOD_D = (102, 62, 32)
WOOD_L = (188, 134, 78)
FLOUR = (253, 250, 240)
COPPER = (196, 110, 66)
PINK = (244, 150, 138)


def draw():
    # ---- warm teal kitchen wall ----
    vgrad(0, 0, 1024, 790, (14, 48, 48), (34, 96, 84))

    # wall tiles hint (very subtle horizontal lines)
    for yy in range(90, 760, 92):
        rect(0, yy, 1024, 3, (255, 255, 255), alpha=0.045)

    # ---- round window upper right ----
    ellipse(838, 196, 138, 138, (92, 58, 34))
    ellipse(838, 196, 124, 124, (255, 226, 158))
    ellipse(838, 196, 124, 124, (255, 240, 190), alpha=0.55)
    ellipse(792, 150, 58, 46, (255, 252, 226), alpha=0.9)   # morning sun blob
    # distant hills in window
    polygon([(742, 286), (806, 226), (864, 262), (914, 234), (940, 286),
             (920, 306), (762, 306)], (168, 190, 132), alpha=0.75)
    ellipse(838, 196, 124, 124, (0, 0, 0), alpha=0.0)
    # re-clip-ish: redraw frame ring segments + cross bars
    arc(838, 196, 131, 131, 0, math.tau, 15, (110, 68, 38))
    rect(832, 74, 12, 244, (110, 68, 38))
    rect(716, 190, 244, 12, (110, 68, 38))
    # (no light-shaft polygon: its hard alpha edge read as a glass pane)

    # ---- shelf + jars, upper left (small, dark) ----
    rect(38, 252, 238, 16, WOOD_D)
    rect(38, 252, 238, 5, WOOD_L)
    for jx, jw, jh, jc in [(62, 52, 84, (70, 110, 102)),
                           (128, 44, 64, (150, 96, 58)),
                           (186, 58, 96, (88, 122, 104))]:
        rrect(jx, 252 - jh, jw, jh, 12, jc)
        rect(jx + 6, 252 - jh - 12, jw - 12, 14, WOOD_D)
        rect(jx + 8, 252 - jh + 14, 9, jh - 34, (255, 255, 255), alpha=0.16)
    # hanging copper pan left
    line(112, 300, 112, 356, 10, (70, 44, 28))
    ellipse(112, 430, 74, 74, COPPER)
    ellipse(112, 430, 58, 58, (168, 84, 46))
    ellipse(92, 404, 26, 18, (255, 205, 160), alpha=0.55, angle=-0.6)

    # ---- string of warm bulbs across the top ----
    for i in range(9):
        bx = 60 + i * 112
        by = 44 + 30 * math.sin(i / 8 * math.pi)
        if i:
            px = 60 + (i - 1) * 112
            py = 44 + 30 * math.sin((i - 1) / 8 * math.pi)
            arc((px + bx) / 2, min(py, by) - 26, 56, 34, 0.15, math.pi - 0.15,
                4, (40, 34, 26))
        ellipse(bx, by + 14, 26, 26, (255, 190, 90), alpha=0.20)
        ellipse(bx, by + 14, 11, 13, (255, 214, 130))
        rect(bx - 5, by - 4, 10, 10, (60, 48, 36))

    # ---- wooden counter ----
    vgrad(0, 768, 1024, 256, (172, 116, 64), (104, 64, 34))
    rect(0, 768, 1024, 10, (214, 158, 96))
    for yy in (828, 894, 962):
        rect(0, yy, 1024, 5, WOOD_D, alpha=0.55)
    for xx in (150, 420, 700, 920):
        rect(xx, 780, 5, 244, WOOD_D, alpha=0.35)
    # warm oven glow lower right: small, tucked in the corner
    ellipse(1010, 1010, 150, 120, (255, 150, 60), alpha=0.10)

    # robot shadow
    ellipse(478, 908, 252, 42, (40, 22, 12), alpha=0.38)
    ellipse(478, 902, 190, 30, (40, 22, 12), alpha=0.30)

    # ---- tipped flour bag, lower left ----
    polygon([(110, 888), (122, 770), (168, 738), (252, 748), (286, 800),
             (272, 888)], (232, 216, 182),
            grad=((240, 226, 194), (206, 184, 142)))
    polygon([(122, 770), (168, 738), (252, 748), (262, 782), (150, 792)],
             (196, 172, 128))
    ellipse(208, 762, 56, 20, FLOUR, angle=-0.08)          # flour in mouth
    ellipse(196, 752, 34, 15, FLOUR)
    # irregular spill, layered mounds rather than one plate
    ellipse(318, 890, 96, 24, FLOUR, alpha=0.92)
    ellipse(268, 876, 62, 20, FLOUR)
    ellipse(376, 902, 58, 15, FLOUR, alpha=0.75)
    ellipse(322, 872, 40, 16, FLOUR)
    # wheat mark on bag (simple stalk, no text)
    line(196, 858, 196, 806, 6, (176, 132, 70))
    for k in range(4):
        gy = 850 - k * 13
        line(196, gy, 178, gy - 12, 6, (190, 146, 78))
        line(196, gy, 214, gy - 12, 6, (190, 146, 78))

    # flour footprints toward robot
    for fx, fy, fa in [(430, 924, 0.4), (492, 944, -0.3), (556, 926, 0.3)]:
        ellipse(fx, fy, 26, 13, FLOUR, alpha=0.75, angle=fa)

    # ================= ROBOT =================
    # legs: knees bent, leaning back under the load
    line(430, 806, 404, 862, 34, STEEL_D)
    line(404, 862, 414, 898, 30, STEEL)
    line(540, 806, 574, 858, 34, STEEL_D)
    line(574, 858, 562, 898, 30, STEEL)
    ellipse(408, 906, 46, 18, (84, 96, 94))                 # feet
    ellipse(568, 906, 46, 18, (84, 96, 94))
    ellipse(396, 900, 30, 10, FLOUR, alpha=0.85)            # flour on feet
    ellipse(580, 900, 26, 9, FLOUR, alpha=0.8)

    # arms raised overhead (behind board, drawn before body top)
    line(372, 640, 300, 470, 30, STEEL_D)
    line(300, 470, 330, 356, 26, STEEL)
    line(596, 640, 672, 470, 30, STEEL_D)
    line(672, 470, 646, 356, 26, STEEL)
    ellipse(300, 470, 22, 22, STEEL_D)                      # elbows
    ellipse(672, 470, 22, 22, STEEL_D)

    # round body, leaning slightly
    ellipse(484, 706, 158, 148, CREAM, grad=((252, 242, 220), (216, 192, 156)))
    ellipse(484, 706, 158, 148, (120, 90, 60), alpha=0.0)
    arc(484, 706, 152, 142, 0.25, math.pi - 0.25, 7, CREAM_D, alpha=0.8)

    # sage apron
    polygon([(408, 620), (560, 620), (596, 830), (372, 830)],
            SAGE, grad=((142, 178, 132), (96, 130, 90)))
    polygon([(408, 620), (560, 620), (568, 664), (400, 664)], SAGE_D)
    line(428, 622, 452, 566, 13, SAGE_D)                    # straps
    line(540, 622, 518, 566, 13, SAGE_D)
    rrect(448, 744, 76, 58, 12, SAGE_D)                     # pocket
    # big flour handprint on apron: palm + long splayed fingers
    ellipse(486, 712, 27, 30, FLOUR, alpha=0.92)
    for hx, hy, hl, ha in [(448, 668, 26, -0.35), (472, 656, 30, -0.12),
                           (497, 654, 30, 0.10), (520, 666, 25, 0.32),
                           (530, 702, 20, 0.85)]:
        ellipse(hx, hy, 9, hl, FLOUR, alpha=0.92, angle=ha)
    # flour dusting on body/apron
    for dx, dy, dr, da in [(402, 660, 34, 0.35), (576, 700, 30, 0.32),
                           (430, 806, 42, 0.22), (552, 800, 34, 0.20),
                           (484, 620, 46, 0.30)]:
        ellipse(dx, dy, dr, dr * 0.55, FLOUR, alpha=da)

    # neck + head (big, round, cream)
    rect(458, 552, 52, 34, STEEL_D)
    ellipse(484, 452, 168, 150, CREAM, grad=((254, 246, 226), (224, 202, 166)))
    # ear caps
    ellipse(318, 462, 26, 40, COPPER)
    ellipse(650, 462, 26, 40, COPPER)
    ellipse(318, 462, 13, 24, (150, 76, 42))
    ellipse(650, 462, 13, 24, (150, 76, 42))
    # bent antenna, tip tucked behind the board (flour blob peeks left)
    line(392, 338, 344, 300, 11, STEEL_D)
    ellipse(338, 296, 17, 13, FLOUR, alpha=0.95, angle=-0.5)

    # face screen
    ellipse(484, 462, 132, 112, FACE, grad=((34, 60, 62), (16, 34, 38)))
    ellipse(430, 398, 66, 30, (255, 255, 255), alpha=0.10, angle=-0.45)

    # eyes: left wide & hopeful (looking up), right squinting with pride
    ellipse(428, 448, 34, 42, AMBER_L)                      # glow halo L
    ellipse(428, 448, 34, 42, AMBER, alpha=0.35)
    ellipse(428, 442, 25, 34, AMBER)
    ellipse(428, 430, 13, 18, (255, 240, 196))              # pupil up
    ellipse(420, 420, 6, 8, (255, 255, 255))
    # squint: proud closed arc, thick amber
    arc(544, 452, 34, 26, math.pi * 1.08, math.pi * 1.92, 15, AMBER)
    arc(544, 452, 34, 26, math.pi * 1.15, math.pi * 1.85, 7, AMBER_L)
    # raised proud brow over squint, hopeful brow over wide eye
    arc(544, 414, 36, 20, math.pi * 1.12, math.pi * 1.88, 9, CREAM_D)
    arc(428, 398, 34, 18, math.pi * 1.15, math.pi * 1.85, 9, CREAM_D)

    # small open smile
    ellipse(486, 516, 30, 22, (90, 40, 34))
    ellipse(486, 526, 20, 11, (232, 120, 110))              # tongue
    arc(486, 508, 32, 24, 0.12, math.pi - 0.12, 8, (70, 44, 36))
    # rosy cheek lights
    ellipse(382, 508, 26, 16, PINK, alpha=0.75)
    ellipse(590, 508, 26, 16, PINK, alpha=0.75)

    # flour dusted across face / head (lost the fight)
    for dx, dy, dr, da in [(392, 356, 52, 0.70), (560, 340, 44, 0.65),
                           (484, 322, 58, 0.55), (352, 470, 28, 0.38),
                           (618, 452, 30, 0.40), (430, 540, 34, 0.32),
                           (556, 548, 28, 0.35)]:
        ellipse(dx, dy, dr, dr * 0.5, FLOUR, alpha=da, angle=-0.3)
    # flour smear on cheek + nose bridge
    ellipse(484, 486, 16, 10, FLOUR, alpha=0.8)
    ellipse(606, 500, 22, 13, FLOUR, alpha=0.7, angle=0.5)

    # hands gripping board (over arms, under board drawn next)
    ellipse(330, 348, 27, 24, STEEL)
    ellipse(646, 348, 27, 24, STEEL)

    # ================= BOARD + LOPSIDED LOAF =================
    # board, tilted, loaf sliding to the right
    polygon([(238, 336), (748, 300), (758, 330), (248, 368)],
            WOOD_L, grad=((204, 150, 90), (150, 98, 52)))
    polygon([(248, 368), (758, 330), (758, 346), (248, 384)], WOOD_D)
    line(270, 344, 720, 312, 5, WOOD_D, alpha=0.5)
    # fingers over board edge
    for fx in (312, 336, 360):
        ellipse(fx, 356, 11, 15, STEEL)
    for fx in (622, 646, 670):
        ellipse(fx, 340, 11, 15, STEEL)
    # flour dust on board
    ellipse(360, 332, 70, 12, FLOUR, alpha=0.65, angle=-0.06)
    ellipse(640, 312, 56, 10, FLOUR, alpha=0.6, angle=-0.06)

    # loaf: huge domed mass, sagging right, about to slide off.
    # Flattened base sits on the board; tall left shoulder, drooping right.
    polygon([(300, 330), (292, 252), (348, 168), (470, 112), (614, 124),
             (714, 188), (756, 268), (724, 326), (560, 342), (400, 342)],
            BREAD, grad=((244, 194, 112), (170, 104, 46)))
    ellipse(508, 226, 226, 116, BREAD, angle=0.10,
            grad=((244, 194, 112), (172, 106, 48)))
    # sagging lobe drooping over the right edge of the board
    ellipse(706, 268, 78, 66, BREAD, angle=0.5,
            grad=((236, 176, 96), (158, 92, 38)))
    ellipse(744, 326, 22, 36, (222, 162, 84))               # drip of dough
    ellipse(748, 358, 11, 16, (232, 176, 98))
    # left shoulder higher (lopsided)
    ellipse(368, 196, 96, 80, BREAD_L, angle=-0.25,
            grad=((246, 200, 122), (200, 134, 64)))
    # rounded left cheek of the loaf (no straight vertical side)
    ellipse(352, 282, 76, 62, BREAD, grad=((238, 182, 102), (186, 122, 58)))
    # scored slash grinning open: one diagonal pale gash, toasted lip above
    line(410, 214, 620, 170, 27, (252, 232, 190))
    line(426, 219, 604, 179, 11, (232, 196, 138))
    line(398, 198, 632, 150, 9, (196, 132, 62), alpha=0.85)
    # second smaller score, lower left
    line(326, 276, 432, 250, 20, (250, 228, 182))
    line(326, 264, 432, 238, 7, (196, 132, 62), alpha=0.8)
    # faint flour streaks on crust (thin, low alpha: dust, not spots)
    for dx, dy, dr, da in [(452, 132, 64, 0.42), (626, 206, 48, 0.34),
                           (352, 300, 44, 0.30), (548, 302, 56, 0.26)]:
        ellipse(dx, dy, dr, dr * 0.30, FLOUR, alpha=da, angle=0.15)
    # toasted blush
    for dx, dy, dr in [(486, 258, 34), (618, 278, 26), (410, 306, 22)]:
        ellipse(dx, dy, dr, dr * 0.55, BREAD_D, alpha=0.32, angle=0.2)
    # highlight sheen
    ellipse(448, 152, 118, 34, (255, 238, 196), alpha=0.28, angle=0.12)

    # (steam curls and flour-puff ovals were cut in revision: at this
    # scale they read as hooks and bubbles, not vapour)
    # drifting flour specks
    specks = [(180, 470), (260, 380), (760, 460), (820, 580), (150, 600),
              (860, 700), (340, 180), (700, 150), (240, 720), (800, 360),
              (420, 90), (620, 70), (120, 380), (900, 470)]
    for sx, sy in specks:
        ellipse(sx, sy, 6, 5, FLOUR, alpha=0.8)

    # (no vignette ellipses: hard alpha edges showed as arcs)


def downsample():
    out = bytearray(1024 * 1024 * 3)
    row = W * 3
    for y in range(1024):
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        with open(path, "wb") as f:
            f.write(data)
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.png")
        with open(path, "wb") as f:
            f.write(data)
    print(path, len(data), hashlib.sha256(data).hexdigest())
    if "--verify" in sys.argv:
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(data) <= 1048576, len(data)
        print("verify ok: 1024x1024 PNG,", len(data), "bytes")


if __name__ == "__main__":
    main()
