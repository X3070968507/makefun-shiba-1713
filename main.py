#!/usr/bin/env python3
"""Shiba Barista Latte Art Sprint.

One original picture, drawn from scratch with a tiny stdlib-only rasterizer
(zlib + struct PNG writer, shapes/gradients/shading, 2x supersampling).
No third-party packages: the grader image has no Pillow.

Writes /output/entry.png (1024x1024) when /output exists, else ./entry.png.
"""
import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = H = 1024          # final image size (logical coordinates)
CW, CH = W * S, H * S


def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))


# palette
CREAM = C("#fff3df"); PAPER = C("#ffedd2"); INK = C("#3b2a20")
FUR = C("#e08a3c"); FUR_D = C("#c46a24"); FUR_L = C("#f2a65a")
WHITE_FUR = C("#fff7ea"); PINK = C("#f4a7a0"); NOSE = C("#33231d")
TEAL = C("#17635f"); TEAL_D = C("#0f4a47"); TEAL_L = C("#2a857c")
CORAL = C("#e4573d"); CORAL_D = C("#c2432c"); GOLD = C("#f2b33d")
WOOD = C("#9a5a33"); WOOD_D = C("#7c4525"); WOOD_L = C("#b97a47")
COFFEE = C("#6b3a1e"); COFFEE_D = C("#4e2812"); MILK = C("#fffaf0")
STEEL = C("#c9d2d6"); STEEL_D = C("#8fa0a8"); STEEL_L = C("#eef4f6")
LEAF = C("#3e8e5a"); LEAF_D = C("#2c6b42")


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def blend(self, x, y, col, a):
        if 0 <= x < CW and 0 <= y < CH:
            i = (y * CW + x) * 3
            if a >= 255:
                self.px[i], self.px[i + 1], self.px[i + 2] = col
            else:
                ia = 255 - a
                self.px[i] = (col[0] * a + self.px[i] * ia) // 255
                self.px[i + 1] = (col[1] * a + self.px[i + 1] * ia) // 255
                self.px[i + 2] = (col[2] * a + self.px[i + 2] * ia) // 255

    def vgrad(self, top, bottom, y0=0, y1=H):
        for ly in range(y0, y1):
            t = (ly - y0) / max(1, y1 - y0 - 1)
            col = bytes(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
            row = col * CW
            for yy in range(ly * S, ly * S + S):
                self.px[yy * CW * 3:(yy + 1) * CW * 3] = row

    def rect(self, x0, y0, x1, y1, col, a=255):
        for y in range(int(y0 * S), int(y1 * S)):
            for x in range(int(x0 * S), int(x1 * S)):
                self.blend(x, y, col, a)

    def ellipse(self, cx, cy, rx, ry, col, a=255, rot=0.0):
        r = max(rx, ry)
        cs, sn = math.cos(rot), math.sin(rot)
        for y in range(int((cy - r) * S), int((cy + r) * S) + 1):
            ly = y / S - cy
            for x in range(int((cx - r) * S), int((cx + r) * S) + 1):
                lx = x / S - cx
                u = (lx * cs + ly * sn) / rx
                v = (-lx * sn + ly * cs) / ry
                if u * u + v * v <= 1.0:
                    self.blend(x, y, col, a)

    def ring(self, cx, cy, rx, ry, width, col, a=255, a0=0.0, a1=360.0):
        r = max(rx, ry) + width
        for y in range(int((cy - r) * S), int((cy + r) * S) + 1):
            ly = y / S - cy
            for x in range(int((cx - r) * S), int((cx + r) * S) + 1):
                lx = x / S - cx
                d = math.sqrt((lx / rx) ** 2 + (ly / ry) ** 2)
                if abs(d - 1.0) * min(rx, ry) <= width / 2:
                    ang = math.degrees(math.atan2(ly / ry, lx / rx)) % 360
                    lo, hi = a0 % 360, a1 % 360
                    inside = lo <= ang <= hi if lo <= hi else (ang >= lo or ang <= hi)
                    if inside:
                        self.blend(x, y, col, a)

    def poly(self, pts, col, a=255):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        n = len(pts)
        for y in range(int(min(ys) * S), int(max(ys) * S) + 1):
            ly = y / S
            nodes = []
            for i in range(n):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
                if (y1 <= ly < y2) or (y2 <= ly < y1):
                    nodes.append(x1 + (ly - y1) / (y2 - y1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                for x in range(int(nodes[i] * S), int(nodes[i + 1] * S) + 1):
                    self.blend(x, y, col, a)

    def rrect(self, x0, y0, x1, y1, rad, col, a=255):
        for y in range(int(y0 * S), int(y1 * S) + 1):
            ly = y / S
            for x in range(int(x0 * S), int(x1 * S) + 1):
                lx = x / S
                dx = max(x0 + rad - lx, 0, lx - (x1 - rad))
                dy = max(y0 + rad - ly, 0, ly - (y1 - rad))
                if dx * dx + dy * dy <= rad * rad:
                    self.blend(x, y, col, a)

    def capsule(self, x1, y1, x2, y2, width, col, a=255):
        r = width / 2
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy or 1.0
        for y in range(int((min(y1, y2) - r) * S), int((max(y1, y2) + r) * S) + 1):
            ly = y / S
            for x in range(int((min(x1, x2) - r) * S), int((max(x1, x2) + r) * S) + 1):
                lx = x / S
                t = max(0.0, min(1.0, ((lx - x1) * dx + (ly - y1) * dy) / L2))
                ex, ey = lx - (x1 + t * dx), ly - (y1 + t * dy)
                if ex * ex + ey * ey <= r * r:
                    self.blend(x, y, col, a)

    def curve(self, p0, p1, p2, p3, width, col, a=255, taper=0.0):
        prev = None
        steps = 60
        for i in range(steps + 1):
            t = i / steps; u = 1 - t
            x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
            y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
            w = width * (1 - taper * t)
            if prev is not None:
                self.capsule(prev[0], prev[1], x, y, w, col, a)
            prev = (x, y)

    def heart(self, cx, cy, size, col, a=255, squash=0.62):
        pts = []
        for i in range(72):
            t = 2 * math.pi * i / 72
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            pts.append((cx + x * size / 16, cy - y * size / 16 * squash))
        self.poly(pts, col, a)


def downsample(cv):
    out = bytearray(W * H * 3)
    src = cv.px
    for y in range(H):
        for x in range(W):
            o = (y * W + x) * 3
            for k in range(3):
                ssum = 0
                for dy in range(S):
                    base = ((y * S + dy) * CW + x * S) * 3 + k
                    for dx in range(S):
                        ssum += src[base + dx * 3]
                out[o + k] = ssum // (S * S)
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def draw():
    cv = Canvas()

    # ---------- cafe background ----------
    cv.vgrad(C("#f7d9ae"), C("#eebd8d"), 0, 780)
    # sun glow + arched window (left)
    cv.ellipse(150, 250, 210, 250, C("#ffe9bf"), 110)
    cv.rrect(52, 96, 268, 470, 100, C("#fff6e3"))
    cv.rrect(68, 112, 252, 454, 86, C("#bfe3e0"))
    cv.ellipse(160, 300, 120, 130, C("#d8f0e8"), 160)
    cv.capsule(160, 118, 160, 452, 12, C("#fff6e3"))
    cv.capsule(72, 286, 248, 286, 12, C("#fff6e3"))
    cv.ellipse(112, 196, 34, 34, GOLD)                      # sun
    cv.ellipse(196, 372, 62, 30, LEAF, 200)                 # hedge
    cv.ellipse(118, 392, 56, 26, LEAF_D, 200)
    # menu board (right)
    cv.rrect(742, 84, 976, 330, 18, WOOD_D)
    cv.rrect(758, 100, 960, 314, 12, C("#24423e"))
    cv.heart(859, 158, 30, C("#ffe9bf"))
    for i, wlen in enumerate((150, 118, 138, 96)):
        cv.capsule(786, 214 + i * 26, 786 + wlen, 214 + i * 26, 7, C("#e8f2e4"), 210)
    # shelf with cups & jars (right, below board)
    cv.rect(724, 402, 984, 420, WOOD)
    for i, col in enumerate((CORAL, TEAL_L, GOLD, C("#7a9e43"))):
        x = 756 + i * 58
        cv.poly([(x - 20, 360), (x + 20, 360), (x + 15, 402), (x - 15, 402)], col)
        cv.ring(x + 24, 380, 13, 13, 6, col, 255, -80, 80)
    cv.rrect(700, 438, 762, 520, 10, C("#8a5a34"))           # bean jar
    cv.rrect(700, 438, 762, 462, 10, COFFEE_D)
    for bx, by in ((718, 486), (742, 500), (724, 508), (746, 478)):
        cv.ellipse(bx, by, 10, 7, COFFEE, 255, 0.6)
    # hanging lamps
    for lx in (330, 560, 700):
        cv.capsule(lx, 0, lx, 74, 5, INK)
        cv.poly([(lx - 46, 118), (lx + 46, 118), (lx + 18, 72), (lx - 18, 72)], TEAL)
        cv.ellipse(lx, 124, 16, 12, C("#ffd97a"))
        cv.ellipse(lx, 150, 52, 30, C("#ffdf8e"), 60)
    # bunting
    cols = (CORAL, GOLD, TEAL_L, PINK)
    prev = (268, 60)
    for i in range(1, 9):
        x = 268 + i * 60
        y = 60 + 34 * math.sin(i / 8 * math.pi)
        cv.capsule(prev[0], prev[1], x, y, 4, INK, 180)
        mx, my = (prev[0] + x) / 2, (prev[1] + y) / 2
        cv.poly([(mx - 17, my), (mx + 17, my), (mx, my + 34)], cols[i % 4])
        prev = (x, y)

    # ---------- curled tail (left, behind body) ----------
    cv.ring(188, 622, 82, 82, 44, FUR, 255, 30, 345)          # curled tail
    cv.ring(202, 614, 50, 50, 36, FUR_L, 255, 90, 360)
    cv.ring(214, 610, 24, 24, 26, WHITE_FUR, 255, 140, 360)
    cv.ellipse(268, 566, 30, 22, WHITE_FUR, 255, -0.6)        # white tail tip
    cv.ring(188, 622, 82, 82, 8, FUR_D, 150, 200, 330)        # tail shading

    # ---------- body + apron ----------
    cv.ellipse(438, 760, 238, 250, FUR)                     # torso
    cv.ellipse(438, 760, 238, 250, FUR_D, 60)
    cv.poly([(322, 566), (554, 566), (596, 860), (280, 860)], TEAL)   # apron
    cv.poly([(322, 566), (554, 566), (566, 640), (310, 640)], TEAL_L)
    cv.capsule(348, 566, 402, 486, 20, TEAL_D)               # straps
    cv.capsule(528, 566, 474, 486, 20, TEAL_D)
    cv.rrect(468, 676, 572, 750, 14, TEAL_D)                 # pocket
    cv.rrect(468, 676, 572, 700, 10, TEAL_L)
    cv.heart(438, 664, 26, CREAM)                            # apron emblem
    cv.capsule(292, 648, 584, 648, 10, CREAM, 160)           # stitching
    # neckerchief
    cv.poly([(356, 500), (520, 500), (438, 596)], CORAL)
    cv.poly([(356, 500), (520, 500), (438, 556)], CORAL_D)
    cv.ellipse(438, 512, 26, 20, GOLD)

    # ---------- head ----------
    # ears
    for sx, ex in ((-1, 292), (1, 584)):
        cv.poly([(ex - 72 * sx, 330), (ex + 30 * sx, 128), (ex + 86 * sx, 318)], FUR)
        cv.poly([(ex - 34 * sx, 306), (ex + 28 * sx, 176), (ex + 54 * sx, 300)], PINK)
        cv.poly([(ex - 72 * sx, 330), (ex + 30 * sx, 128), (ex + 8 * sx, 320)], FUR_D, 90)
    # face
    cv.ellipse(438, 392, 216, 196, FUR)
    cv.ellipse(438, 330, 190, 140, FUR_L, 120)               # forehead light
    # barista cap perched between the ears
    cv.ellipse(438, 208, 112, 48, CREAM)
    cv.ellipse(438, 196, 88, 36, C("#ffffff"), 170)
    cv.rrect(334, 214, 542, 250, 17, CORAL)
    cv.rrect(334, 214, 542, 228, 8, CORAL_D, 110)
    cv.heart(438, 234, 17, CREAM, 255, squash=0.9)
    cv.ellipse(330, 470, 108, 92, WHITE_FUR)                 # cheeks
    cv.ellipse(546, 470, 108, 92, WHITE_FUR)
    cv.ellipse(438, 500, 128, 92, WHITE_FUR)                 # muzzle
    cv.ellipse(438, 566, 74, 40, WHITE_FUR)                  # chin
    # cream brow spots (shiba markings)
    cv.ellipse(352, 330, 34, 18, WHITE_FUR, 230, -0.25)
    cv.ellipse(524, 330, 34, 18, WHITE_FUR, 230, 0.25)
    cv.ring(438, 392, 212, 192, 10, FUR_D, 90, 150, 210)      # cheek shading
    cv.ring(438, 392, 212, 192, 10, FUR_D, 90, -30, 30)
    # focused brows, angled down toward the cup
    cv.capsule(306, 356, 392, 378, 17, FUR_D)
    cv.capsule(570, 356, 484, 378, 17, FUR_D)
    # eyes looking down-right at the pour
    for ex in (356, 520):
        cv.ellipse(ex, 410, 37, 42, C("#ffffff"))
        cv.ellipse(ex + 16, 428, 21, 24, C("#4a2c17"))
        cv.ellipse(ex + 16, 428, 12, 14, NOSE)
        cv.ellipse(ex + 22, 418, 6, 6, C("#ffffff"))
        cv.ring(ex, 410, 37, 42, 7, INK, 255, 180, 360)      # upper lid line
    # nose + mouth (tongue of concentration)
    cv.ellipse(472, 492, 40, 28, NOSE)
    cv.ellipse(458, 482, 13, 8, C("#7a5c50"))
    cv.capsule(472, 518, 472, 540, 7, INK)
    cv.curve((472, 540), (448, 562), (420, 560), (406, 542), 7, INK)
    cv.curve((472, 540), (496, 562), (524, 560), (538, 542), 7, INK)
    cv.ellipse(508, 566, 24, 30, PINK, 255, 0.35)            # tongue tip
    cv.capsule(500, 546, 516, 580, 5, CORAL_D, 160)
    # blush + whisker dots
    cv.ellipse(296, 492, 34, 18, PINK, 150, -0.2)
    cv.ellipse(592, 492, 34, 18, PINK, 150, 0.2)
    for dx, dy in ((-70, 512), (-46, 528), (86, 512), (64, 528)):
        cv.ellipse(438 + dx, dy, 4, 4, FUR_D, 200)
    # neckerchief knotted under the chin, over the apron
    cv.poly([(348, 544), (438, 594), (528, 544), (438, 672)], CORAL)
    cv.poly([(348, 544), (438, 594), (438, 672)], CORAL_D, 90)
    cv.ellipse(438, 590, 27, 21, GOLD)
    cv.ellipse(430, 583, 9, 6, C("#ffe1a0"))

    cv.poly([(52, 700), (100, 700), (92, 744), (60, 744)], CORAL_D)
    for lx, ly, rot in ((52, 674, -0.7), (76, 660, 0.0), (100, 674, 0.7),
                        (64, 684, -0.35), (90, 684, 0.35)):
        cv.ellipse(lx, ly, 26, 11, LEAF, 255, rot)
    cv.ellipse(76, 672, 20, 9, LEAF_D, 200, 0.2)

    # ---------- counter ----------
    cv.rect(0, 792, W, H, TEAL_D)
    for i in range(6):
        cv.rrect(28 + i * 168, 852, 168 + i * 168, 992, 14, TEAL)
    cv.rect(0, 756, W, 800, WOOD)
    cv.rect(0, 756, W, 772, WOOD_L)
    for gy in (782, 792):
        cv.capsule(0, gy, W, gy, 3, WOOD_D, 130)
    cv.ellipse(438, 806, 300, 26, C("#000000"), 40)          # soft shadow

    # croissant plate (left foreground)
    cv.ellipse(150, 742, 108, 26, C("#ffffff"))
    cv.ellipse(150, 736, 92, 20, C("#f3e2c8"))
    for i, (cx, r) in enumerate(((92, 30), (128, 40), (166, 40), (202, 28))):
        cv.ellipse(cx, 716 - (12 if i in (1, 2) else 0), r, r * 0.72,
                   C("#d98e3f") if i % 2 else C("#c97a2e"), 255, 0.3 - i * 0.18)
    cv.curve((104, 700), (140, 682), (168, 684), (196, 702), 6, WOOD_D, 160)
    for sx in (112, 146, 180):
        cv.curve((sx, 692), (sx + 8, 706), (sx + 8, 720), (sx, 732), 5, WOOD_D, 170)
    cv.ellipse(146, 700, 34, 12, C("#f0b269"), 160, -0.15)    # baked highlight

    # ---------- arms, pitcher, cup ----------
    # left paw steadying the saucer
    cv.capsule(330, 690, 556, 718, 74, FUR)
    cv.capsule(330, 690, 556, 718, 74, FUR_D, 50)
    cv.ellipse(582, 724, 52, 38, WHITE_FUR, 255, -0.25)
    for i in range(3):
        cv.capsule(604 + i * 16, 704, 610 + i * 16, 728, 6, FUR_D, 200)
    # right arm raised, holding the pitcher
    cv.capsule(548, 648, 742, 536, 78, FUR)
    cv.capsule(548, 648, 742, 536, 30, FUR_L, 120)

    # saucer + cup (foreground right)
    cv.ellipse(742, 780, 176, 36, C("#ffffff"))
    cv.ellipse(742, 772, 150, 28, C("#f3e2c8"))
    cv.poly([(606, 642), (878, 642), (846, 768), (638, 768)], CORAL)
    cv.poly([(606, 642), (680, 642), (664, 768), (638, 768)], CORAL_D, 120)
    cv.ring(896, 700, 52, 58, 26, CORAL, 255, -95, 95)       # handle
    cv.ring(896, 700, 52, 58, 10, CORAL_D, 120, -95, 95)
    cv.heart(742, 714, 34, CREAM, 235, squash=0.9)           # cup emblem
    cv.ellipse(742, 644, 138, 40, C("#ffffff"))              # rim
    cv.ellipse(742, 644, 124, 34, COFFEE)                    # coffee surface
    cv.ellipse(742, 644, 124, 34, COFFEE_D, 70)
    # latte art: heart + rosetta leaves in milk foam
    cv.heart(742, 656, 62, MILK, 255, squash=0.55)
    cv.heart(742, 656, 42, C("#f7e3c2"), 255, squash=0.55)
    cv.heart(742, 656, 24, MILK, 255, squash=0.55)
    for i, (dx, dy, rot) in enumerate(((-86, -8, -0.5), (-64, 8, -0.35),
                                       (86, -8, 0.5), (64, 8, 0.35))):
        cv.ellipse(742 + dx, 644 + dy, 22, 8, MILK, 220, rot)
    cv.capsule(742, 620, 742, 632, 7, MILK, 230)

    # milk pitcher, tilted over the cup
    cv.poly([(648, 428), (792, 470), (756, 594), (664, 578)], STEEL)
    cv.poly([(648, 428), (706, 442), (692, 584), (664, 578)], STEEL_L, 170)
    cv.poly([(792, 470), (756, 594), (724, 588), (748, 460)], STEEL_D, 150)
    cv.ellipse(720, 450, 76, 24, STEEL_D, 255, 0.28)         # pitcher mouth
    cv.ellipse(720, 450, 64, 18, MILK, 255, 0.28)
    cv.poly([(652, 424), (606, 462), (618, 492), (662, 488)], STEEL)
    cv.poly([(652, 424), (618, 492), (662, 488)], STEEL_D, 120)     # spout
    cv.ring(800, 518, 42, 52, 18, STEEL_D, 255, -100, 100)   # handle
    # paw gripping the handle
    cv.ellipse(778, 522, 46, 40, WHITE_FUR, 255, 0.3)
    for i in range(3):
        cv.capsule(796 + i * 13, 494, 806 + i * 13, 520, 6, FUR_D, 200)
    cv.ellipse(762, 508, 16, 12, PINK, 200, 0.3)             # paw pad

    # the pour: one clean milk stream into the heart
    cv.curve((624, 486), (652, 544), (706, 592), (738, 634), 13, MILK)
    cv.curve((624, 486), (652, 544), (706, 592), (738, 634), 5, C("#ffffff"))
    cv.ellipse(740, 636, 20, 7, MILK, 200)
    for dx, dy, r in ((-26, -16, 5), (24, -22, 4), (6, -34, 3)):
        cv.ellipse(740 + dx, 636 + dy, r, r, MILK, 220)      # splash droplets

    # steam curls
    for sx in (676, 824):
        cv.curve((sx, 612), (sx - 22, 576), (sx + 22, 552), (sx - 4, 516),
                 8, C("#cfe4e6"), 150)

    # scattered coffee beans on the counter
    for bx, by, rot in ((468, 780, 0.5), (516, 790, -0.4), (946, 782, 0.8),
                        (292, 784, -0.7)):
        cv.ellipse(bx, by, 17, 12, COFFEE, 255, rot)
        cv.capsule(bx - 12 * math.cos(rot), by - 12 * math.sin(rot),
                   bx + 12 * math.cos(rot), by + 12 * math.sin(rot), 4, COFFEE_D)

    # vignette
    cv.ring(512, 512, 760, 760, 260, C("#5a3418"), 36)
    return cv


def main():
    cv = draw()
    rgb = downsample(cv)
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    size = write_png(out, rgb)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
