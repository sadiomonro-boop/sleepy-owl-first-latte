#!/usr/bin/env python3
"""Sleepy owl barista pouring a crooked latte heart.

Pure-stdlib storybook rasterizer: supersampled scanline shapes, soft
shadows, deterministic paper grain, and a hand-written PNG encoder.
Writes one 1024x1024 picture to /output/entry.png by default.
"""
import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2
W = SIZE * SS
H = SIZE * SS

# Warm morning palette.
INK = (74, 44, 32)
CREAM = (255, 243, 214)
PAPER = (250, 231, 199)
WALL_TOP = (252, 235, 201)
WALL_LOW = (240, 205, 159)
SAGE = (105, 143, 116)
SAGE_DARK = (63, 105, 87)
SAGE_PALE = (183, 205, 178)
WOOD = (146, 90, 52)
WOOD_DARK = (105, 61, 36)
WOOD_LITE = (190, 128, 75)
BROWN = (139, 88, 55)
BROWN_DARK = (103, 62, 39)
BROWN_LITE = (176, 122, 78)
BELLY = (255, 238, 205)
ORANGE = (238, 145, 55)
PINK = (244, 154, 145)
COFFEE = (91, 48, 28)
COFFEE_DARK = (62, 31, 20)
CREMA = (196, 128, 70)
FOAM = (255, 250, 235)
STEEL = (178, 194, 203)
STEEL_DARK = (112, 132, 145)
STEEL_LITE = (226, 238, 242)
MUG = (196, 84, 62)
MUG_DARK = (154, 58, 44)
MUG_LITE = (226, 124, 94)
SKY = (190, 224, 226)
SUN = (255, 211, 106)
WHITE = (255, 255, 255)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def span(self, y, x0, x1, color, alpha=255):
        """Fill one supersampled scanline span (coords already scaled)."""
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            r, g, b = color
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i] = (r * alpha + buf[i] * inv) // 255
                buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
                buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255

    def vgrad(self, y0, y1, top, bottom, x0=0, x1=SIZE):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, y1 - y0)
            self.span(yy, x0 * SS, x1 * SS - 1, mix(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0):
        if rot == 0.0:
            y_lo = int((cy - ry) * SS)
            y_hi = int((cy + ry) * SS)
            for yy in range(y_lo, y_hi + 1):
                dy = (yy / SS - cy) / ry
                if abs(dy) >= 1.0:
                    continue
                dx = rx * math.sqrt(1.0 - dy * dy)
                self.span(yy, (cx - dx) * SS, (cx + dx) * SS, color, alpha)
        else:
            # Rotated ellipse via its polygon outline.
            pts = []
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(72):
                a = 2.0 * math.pi * i / 72
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.poly(pts, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def poly(self, pts, color, alpha=255):
        """Scanline polygon fill (even-odd), points in picture coords."""
        ys = [p[1] for p in pts]
        y_lo = max(0, int(min(ys) * SS))
        y_hi = min(H - 1, int(max(ys) * SS))
        n = len(pts)
        for yy in range(y_lo, y_hi + 1):
            y = yy / SS
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, color, alpha)

    def rrect(self, x, y, w, h, r, color, alpha=255):
        self.poly(rounded_rect_pts(x, y, w, h, r), color, alpha)

    def line(self, pts, width, color, alpha=255, cap=True):
        """Thick polyline: quads between points plus round joints."""
        half = width / 2.0
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln * half, dx / ln * half
            self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                       (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        if cap:
            for x, y in pts:
                self.circle(x, y, half, color, alpha)

    def outline_poly(self, pts, width, color, alpha=255):
        self.line(list(pts) + [pts[0]], width, color, alpha)

    def outline_ellipse(self, cx, cy, rx, ry, width, color, alpha=255,
                        a0=0.0, a1=2.0 * math.pi):
        steps = max(24, int(abs(a1 - a0) * max(rx, ry) / 6))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.line(pts, width, color, alpha)

    def shadow(self, cx, cy, rx, ry, alpha=70):
        for i, f in enumerate((1.0, 0.78, 0.56)):
            self.ellipse(cx, cy, rx * f, ry * f, (90, 52, 34),
                         alpha // (2 - i) if i < 2 else alpha)


def rounded_rect_pts(x, y, w, h, r, seg=10):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -math.pi / 2),
                       (x + w - r, y + h - r, 0.0),
                       (x + r, y + h - r, math.pi / 2),
                       (x + r, y + r, math.pi)):
        for i in range(seg + 1):
            a = a0 + (math.pi / 2) * i / seg
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def bez(p0, p1, p2, p3, steps=36):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def arc_pts(cx, cy, rx, ry, a0, a1, steps=40):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
             cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
            for i in range(steps + 1)]


def crooked_heart(cx, cy, scale, tilt):
    """Deliberately lopsided heart: one huge lobe, one tiny lobe,
    a dented top and a point dragged far off-centre. Squashed in y
    so it lies in the coffee surface plane."""
    # Classic heart curve, then vandalised: the left half is stretched
    # wide and tall, the right half shrunk to a nub, so the dent sits
    # far right of centre and the point drags toward the big lobe.
    pts = []
    for i in range(90):
        t = 2.0 * math.pi * i / 90
        x = 16.0 * math.sin(t) ** 3
        y = (13.0 * math.cos(t) - 5.0 * math.cos(2 * t) -
             2.0 * math.cos(3 * t) - math.cos(4 * t))
        if x < 0:
            x *= 1.45
            y = y * 1.12 if y > 0 else y * 0.92
        else:
            x *= 0.58
            y = y * 0.62 if y > 0 else y * 1.05
        pts.append((x * 6.4, -y * 6.4))
    ca, sa = math.cos(tilt), math.sin(tilt)
    out = []
    for x, y in pts:
        x, y = x * scale, y * scale * 0.66
        out.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return out


# ---------------------------------------------------------------- scene

def draw_background(c):
    c.vgrad(0, 790, WALL_TOP, WALL_LOW)
    # Soft morning glow behind the owl.
    for r in range(460, 180, -40):
        c.circle(350, 380, r, SUN, 11)
    # Arched window, upper left.
    win = [(78, 452), (78, 210)] + arc_pts(198, 210, 120, 128,
                                           math.pi, 2 * math.pi) + [(318, 452)]
    c.poly(win, SKY)
    c.circle(150, 205, 46, SUN)
    c.circle(150, 205, 62, SUN, 60)
    for cx, cy, rx in ((245, 180, 52), (282, 205, 38), (120, 300, 44)):
        c.ellipse(cx, cy, rx, rx * 0.34, WHITE, 200)
    # Distant rooftops / hills in the window.
    c.poly([(78, 452), (78, 392), (150, 352), (222, 398), (318, 360),
            (318, 452)], SAGE_PALE)
    c.poly([(78, 452), (78, 420), (180, 388), (318, 424), (318, 452)], SAGE)
    c.outline_poly(win, 13, WOOD_DARK)
    c.line([(198, 84), (198, 452)], 9, WOOD_DARK)
    c.line([(80, 292), (316, 292)], 9, WOOD_DARK)
    c.rrect(62, 446, 272, 20, 8, WOOD)
    # Sun rays slanting in.
    for pts in ([(120, 130), (250, 110), (560, 560), (400, 600)],
                [(90, 300), (190, 280), (520, 720), (390, 745)]):
        c.poly(pts, SUN, 34)
    # Menu board, upper right: chalk squiggles, no readable text.
    c.rrect(742, 74, 224, 208, 14, WOOD_DARK)
    c.rrect(758, 90, 192, 176, 10, (58, 84, 74))
    c.line([(800, 124), (908, 124)], 7, CREAM, 220)
    c.circle(854, 108, 7, SUN)
    for i, wd in enumerate((150, 118, 142, 96)):
        y = 156 + i * 30
        wave = [(786 + j * wd / 8, y + 4 * math.sin(j * 1.7 + i))
                for j in range(9)]
        c.line(wave, 5, CREAM, 150)
        c.circle(934, y, 5, SUN, 200)
    # One hanging lamp, clear of the shelf line and the menu board.
    for lx, ly in ((648, 128),):
        c.line([(lx, 0), (lx, ly - 34)], 6, INK)
        c.circle(lx, ly + 26, 52, SUN, 42)
        c.poly([(lx - 46, ly + 22), (lx + 46, ly + 22), (lx + 20, ly - 36),
                (lx - 20, ly - 36)], SAGE_DARK)
        c.circle(lx, ly + 30, 16, SUN)
        c.circle(lx, ly + 30, 11, CREAM)
    # Bunting across the top.
    rope = bez((330, 30), (520, 96), (700, 96), (880, 26), 40)
    c.line(rope, 4, WOOD_DARK, 180)
    flag_cols = (MUG_LITE, SUN, SAGE, PINK, STEEL)
    for i in range(9):
        t = 0.08 + i * 0.105
        idx = min(len(rope) - 2, int(t * len(rope)))
        x, y = rope[idx]
        c.poly([(x - 17, y), (x + 17, y), (x, y + 38)], flag_cols[i % 5])


def draw_counter(c):
    # Counter body and top slab.
    c.vgrad(764, 1024, WOOD, WOOD_DARK)
    for x in range(70, 1024, 128):
        c.line([(x, 792), (x - 14, 1024)], 5, WOOD_DARK, 130)
    c.rrect(-10, 742, 1044, 44, 14, WOOD_LITE)
    c.line([(0, 748), (1024, 748)], 6, mix(WOOD_LITE, WHITE, 0.35))
    c.line([(0, 784), (1024, 784)], 7, WOOD_DARK, 160)
    # Scattered coffee beans on the counter.
    beans = [(96, 764), (452, 762), (496, 770), (972, 764)]
    for bx, by in beans:
        c.ellipse(bx, by, 15, 10, COFFEE, 255, rot=0.6)
        c.line([(bx - 9, by + 5), (bx, by), (bx + 9, by - 5)], 3, COFFEE_DARK)
    # Little croissant plate, lower left foreground.
    c.shadow(150, 920, 118, 26, 80)
    c.ellipse(150, 908, 122, 34, CREAM)
    c.ellipse(150, 902, 122, 34, WHITE)
    c.ellipse(150, 900, 92, 24, mix(CREAM, WOOD_LITE, 0.25))
    # A cinnamon roll on the plate: domed bun, spiral, icing drizzle.
    bun = (bez((66, 902), (62, 848), (104, 822), (150, 822)) +
           bez((150, 822), (198, 822), (238, 850), (234, 902)))
    c.poly(bun, (222, 154, 80))
    c.outline_poly(bun, 5, WOOD_DARK, 130)
    spiral = []
    for i in range(61):
        t = i / 60
        a = t * math.pi * 5.0
        r = 8 + 52 * t
        spiral.append((150 + r * math.cos(a), 866 + r * 0.52 * math.sin(a)))
    c.line(spiral, 6, WOOD_DARK, 150)
    c.line(bez((88, 848), (124, 832), (178, 832), (214, 852)), 9, CREAM, 210)
    c.line(bez((102, 876), (140, 862), (172, 864), (202, 880)), 7, CREAM, 180)


def draw_stool(c):
    c.shadow(348, 752, 130, 20, 90)
    for lx in (282, 414):
        c.line([(lx, 700), (lx - 16 if lx < 348 else lx + 16, 756)], 17, WOOD_DARK)
    c.line([(272, 736), (424, 736)], 11, WOOD)
    c.ellipse(348, 700, 112, 26, WOOD_DARK)
    c.ellipse(348, 692, 112, 26, WOOD_LITE)
    c.ellipse(348, 690, 88, 18, mix(WOOD_LITE, WHITE, 0.18))


def draw_owl(c):
    cx = 352
    # Tail feathers peeking behind, left.
    for dx, dy, rot in ((-168, 596, 0.7), (-150, 640, 0.45), (-118, 668, 0.2)):
        c.ellipse(cx + dx, dy, 62, 24, BROWN_DARK, 255, rot=rot)
    # Body: one big rounded pear.
    body = (bez((cx, 238), (cx - 178, 238), (cx - 202, 430), (cx - 168, 590)) +
            bez((cx - 168, 590), (cx - 140, 692), (cx - 60, 706), (cx, 706)) +
            bez((cx, 706), (cx + 90, 706), (cx + 168, 668), (cx + 178, 540)) +
            bez((cx + 178, 540), (cx + 190, 400), (cx + 150, 238), (cx, 238)))
    c.poly(body, BROWN)
    # Side shading and a warm rim of morning light.
    c.ellipse(cx - 128, 500, 62, 168, BROWN_DARK, 90, rot=0.12)
    c.line(bez((cx + 150, 320), (cx + 182, 450), (cx + 160, 580),
               (cx + 104, 662)), 13, SUN, 110)
    c.outline_poly(body, 7, INK, 200)
    # Ruffled ear tufts: spiky, uneven, one flopped over.
    tuft_l = [(cx - 148, 308), (cx - 192, 224), (cx - 124, 252),
              (cx - 138, 196), (cx - 76, 240), (cx - 70, 206),
              (cx - 30, 252), (cx - 56, 296)]
    # Right tuft flops sideways, too sleepy to stand up.
    tuft_r = [(cx + 48, 256), (cx + 104, 196), (cx + 116, 244),
              (cx + 188, 222), (cx + 150, 276), (cx + 196, 282),
              (cx + 146, 326), (cx + 92, 300)]
    c.poly(tuft_l, BROWN_DARK)
    c.poly(tuft_r, BROWN_DARK)
    c.outline_poly(tuft_l, 6, INK, 190)
    c.outline_poly(tuft_r, 6, INK, 190)
    # One wide stray feather flopping over the crown, bedhead-style.
    flop = (bez((cx - 30, 252), (cx - 44, 196), (cx + 6, 168), (cx + 64, 182)) +
            bez((cx + 64, 182), (cx + 34, 210), (cx + 22, 234), (cx + 30, 256)))
    c.poly(flop, BROWN_DARK)
    c.line(bez((cx - 22, 244), (cx - 26, 204), (cx + 14, 186), (cx + 54, 190)),
           5, BROWN_LITE, 170)
    # Apron neck straps first, so the face disc tucks over their tops
    # and only the runs beside the cheeks stay visible.
    c.line(bez((cx - 96, 548), (cx - 122, 492), (cx - 112, 446), (cx - 76, 424)),
           15, SAGE_DARK)
    c.line(bez((cx + 96, 548), (cx + 122, 492), (cx + 112, 446), (cx + 76, 424)),
           15, SAGE_DARK)
    # Face disc: cream heart-ish mask.
    face = (bez((cx, 300), (cx - 96, 252), (cx - 158, 322), (cx - 142, 420)) +
            bez((cx - 142, 420), (cx - 126, 506), (cx - 52, 548), (cx, 548)) +
            bez((cx, 548), (cx + 60, 548), (cx + 132, 500), (cx + 144, 414)) +
            bez((cx + 144, 414), (cx + 158, 318), (cx + 92, 252), (cx, 300)))
    c.poly(face, BELLY)
    c.outline_poly(face, 5, mix(BROWN_DARK, BELLY, 0.35), 160)
    # Brow feathers: left droopy, right raised with effort.
    c.line(bez((cx - 118, 338), (cx - 78, 318), (cx - 34, 324), (cx - 12, 344)),
           13, BROWN_DARK)
    c.line(bez((cx + 16, 330), (cx + 54, 300), (cx + 104, 300), (cx + 126, 326)),
           13, BROWN_DARK)
    # Left eye: half-shut, heavy lid sliding down.
    ex, ey = cx - 68, 404
    c.ellipse(ex, ey, 47, 52, WHITE)
    c.ellipse(ex + 6, ey + 12, 30, 34, (58, 36, 26))
    c.circle(ex + 16, ey + 2, 10, WHITE)
    c.circle(ex - 6, ey + 26, 5, WHITE, 220)
    lid = (bez((ex - 50, ey - 6), (ex - 30, ey - 58), (ex + 34, ey - 58),
               (ex + 50, ey - 4)) +
           bez((ex + 50, ey - 4), (ex + 22, ey + 22), (ex - 24, ey + 24),
               (ex - 50, ey - 6)))
    c.poly(lid, BROWN_LITE)
    c.line(bez((ex - 50, ey - 6), (ex - 20, ey + 24), (ex + 24, ey + 22),
               (ex + 50, ey - 4)), 8, INK)
    for i in range(3):  # sleepy lashes on the heavy lid
        lx = ex - 30 + i * 28
        c.line([(lx, ey + 16), (lx - 6, ey + 30)], 5, INK)
    c.outline_ellipse(ex, ey, 47, 52, 5, INK, 170,
                      math.pi * 0.05, math.pi * 0.95)
    # Right eye: wide open, pupil straining toward the mug.
    ex, ey = cx + 72, 398
    c.ellipse(ex, ey, 48, 54, WHITE)
    c.ellipse(ex + 15, ey + 14, 31, 36, (58, 36, 26))
    c.circle(ex + 26, ey + 2, 11, WHITE)
    c.circle(ex + 4, ey + 30, 5, WHITE, 220)
    c.outline_ellipse(ex, ey, 48, 54, 5, INK, 170)
    # Tiny determined mouth-line under the beak comes later; blush first.
    c.ellipse(cx - 116, 478, 34, 19, PINK, 165, rot=-0.25)
    c.ellipse(cx + 118, 474, 34, 19, PINK, 165, rot=0.25)
    # Beak: small orange diamond, slightly open with concentration.
    beak = [(cx - 24, 452), (cx + 26, 452), (cx + 2, 492)]
    c.poly(beak, ORANGE)
    c.outline_poly(beak, 5, mix(ORANGE, INK, 0.45))
    c.line([(cx - 12, 466), (cx + 14, 466)], 4, mix(ORANGE, INK, 0.4))
    c.circle(cx + 34, 500, 6, PINK, 200)  # tongue-tip of effort
    # Apron over the belly: deep sage, straps, pocket, stitching.
    apron = (bez((cx - 102, 518), (cx - 128, 606), (cx - 122, 668),
                 (cx - 96, 692)) +
             [(cx + 104, 692)] +
             bez((cx + 104, 692), (cx + 130, 616), (cx + 124, 552),
                 (cx + 100, 518)) +
             bez((cx + 100, 518), (cx + 42, 544), (cx - 44, 544), (cx - 102, 518)))
    c.poly(apron, SAGE_DARK)
    c.ellipse(cx - 66, 626, 40, 58, mix(SAGE_DARK, INK, 0.25), 90, rot=0.15)
    c.outline_poly(apron, 6, mix(SAGE_DARK, INK, 0.55))
    # Buttons where the straps meet the bib, and a stitched top edge.
    c.circle(cx - 96, 532, 10, SUN)
    c.circle(cx + 94, 532, 10, SUN)
    c.line(bez((cx - 88, 532), (cx - 30, 554), (cx + 34, 554), (cx + 86, 532)),
           4, SAGE_PALE, 180)
    # Waist tie bow at the side.
    c.ellipse(cx - 140, 612, 34, 17, SAGE, 255, rot=0.6)
    c.ellipse(cx - 138, 648, 30, 15, SAGE, 255, rot=-0.7)
    c.circle(cx - 118, 628, 13, SAGE_DARK)
    # Pocket with a tiny spoon and a stitched heart (neat one, for irony).
    c.rrect(cx - 52, 612, 104, 66, 12, SAGE)
    c.outline_poly(rounded_rect_pts(cx - 52, 612, 104, 66, 12), 4, SAGE_PALE, 200)
    c.line([(cx + 30, 616), (cx + 44, 576)], 7, STEEL_DARK)
    c.ellipse(cx + 48, 566, 13, 18, STEEL, 255, rot=0.35)
    c.poly(crooked_heart(cx - 12, 646, 0.24, 0.0), CREAM)
    # Feather scallops escaping around the apron edges (ruffled!).
    for i in range(5):
        fy = 548 + i * 34
        c.line(arc_pts(cx - 138, fy, 26, 20, -0.4, 2.2), 6, BROWN_DARK, 150)
        c.line(arc_pts(cx + 140, fy + 8, 26, 20, 0.9, 3.6), 6, BROWN_DARK, 150)
    # Droopy left wing hanging at its side.
    wing = (bez((cx - 158, 470), (cx - 216, 540), (cx - 208, 640),
                (cx - 158, 678)) +
            bez((cx - 158, 678), (cx - 128, 620), (cx - 126, 540),
                (cx - 138, 478)))
    c.poly(wing, BROWN_DARK)
    c.outline_poly(wing, 6, INK, 190)
    for i in range(3):
        c.line(bez((cx - 186 + i * 16, 540 + i * 8), (cx - 196 + i * 16, 600),
                   (cx - 178 + i * 14, 646), (cx - 160 + i * 10, 664)),
               5, BROWN_LITE, 160)
    # Feet gripping the stool.
    for fx in (cx - 62, cx + 58):
        for toe in (-20, 0, 20):
            c.ellipse(fx + toe, 700, 15, 10, ORANGE, 255, rot=toe * 0.012)
            c.outline_ellipse(fx + toe, 700, 15, 10, 3,
                              mix(ORANGE, INK, 0.4), 160,
                              math.pi, 2 * math.pi)
    # Floating sleepy Zzz drifting up-left.
    for zx, zy, s, a in ((222, 356, 14, 140), (182, 302, 20, 180),
                         (138, 238, 27, 220)):
        pts = [(zx - s, zy - s), (zx + s, zy - s), (zx - s, zy + s),
               (zx + s, zy + s)]
        c.line(pts, 9, SAGE_DARK, a)


def draw_pitcher_and_wing(c):
    # Right wing reaching out, straining toward the mug.
    wing = (bez((492, 492), (566, 452), (612, 446), (640, 470)) +
            bez((640, 470), (616, 516), (548, 548), (500, 556)) +
            bez((500, 556), (478, 536), (478, 508), (492, 492)))
    c.poly(wing, BROWN_DARK)
    c.outline_poly(wing, 6, INK, 190)
    for i in range(3):
        c.line(bez((516 + i * 8, 506 + i * 14), (566, 484 + i * 14),
                   (606, 478 + i * 12), (628, 486 + i * 10)),
               5, BROWN_LITE, 150)
    # Steel milk pitcher, tilted hard, spout over the mug.
    body = [(566, 398), (664, 358), (692, 472), (662, 550), (584, 552),
            (556, 470)]
    c.poly(body, STEEL)
    c.poly([(566, 398), (606, 384), (604, 552), (584, 552), (556, 470)],
           STEEL_LITE, 170)
    c.poly([(646, 366), (664, 358), (692, 472), (662, 550), (642, 550)],
           STEEL_DARK, 120)
    c.outline_poly(body, 7, mix(STEEL_DARK, INK, 0.45))
    # Open top with milk surface, tilted ellipse.
    c.ellipse(615, 378, 54, 19, STEEL_DARK, 255, rot=-0.36)
    c.ellipse(615, 376, 45, 14, FOAM, 255, rot=-0.36)
    # Spout lip tipped down toward the coffee; its tip is (706, 448).
    spout = [(650, 366), (712, 410), (704, 448), (664, 408)]
    c.poly(spout, STEEL)
    c.line([(650, 366), (712, 410), (704, 448)], 6, mix(STEEL_DARK, INK, 0.45))
    c.line([(664, 408), (704, 448)], 4, STEEL_DARK, 140)
    # Handle loop on the left, gripped by wing-tip feathers.
    c.line(arc_pts(556, 466, 40, 56, math.pi * 0.55, math.pi * 1.55),
           15, STEEL_DARK)
    c.line(arc_pts(556, 466, 40, 56, math.pi * 0.55, math.pi * 1.55),
           6, STEEL_LITE)
    for i in range(3):
        c.ellipse(540 + i * 6, 440 + i * 26, 26, 12, BROWN_DARK, 255,
                  rot=0.45)
    # Slim vertical highlight, kept clear of the milk stream.
    c.line(bez((592, 414), (586, 472), (590, 522), (600, 542)), 7, WHITE, 150)


def draw_mug(c):
    mx, top = 724, 648
    # Saucer.
    c.shadow(mx, 966, 252, 30, 90)
    c.ellipse(mx, 948, 258, 44, mix(MUG, INK, 0.35))
    c.ellipse(mx, 938, 258, 44, CREAM)
    c.ellipse(mx, 936, 196, 31, mix(CREAM, MUG_LITE, 0.30))
    # Handle behind the body, right side.
    c.line(arc_pts(mx + 196, 790, 82, 104, -1.25, 1.25), 44, MUG_DARK)
    c.line(arc_pts(mx + 196, 790, 82, 104, -1.25, 1.25), 30, MUG)
    c.line(arc_pts(mx + 206, 772, 78, 96, -1.1, 0.4), 9, MUG_LITE, 180)
    # Mug body: oversized foreground ceramic.
    body = (bez((mx - 216, top), (mx - 214, 800), (mx - 188, 912),
                (mx - 118, 932)) +
            [(mx + 118, 932)] +
            bez((mx + 118, 932), (mx + 190, 910), (mx + 216, 798),
                (mx + 216, top)))
    c.poly(body, MUG)
    c.ellipse(mx - 150, 792, 52, 128, MUG_DARK, 110, rot=0.08)
    c.line(bez((mx + 158, 690), (mx + 182, 800), (mx + 160, 892),
               (mx + 104, 920)), 16, MUG_LITE, 150)
    c.outline_poly(body + [(mx - 216, top)], 7, mix(MUG_DARK, INK, 0.5), 200)
    # Painted band + dots on the mug.
    c.line(bez((mx - 188, 850), (mx - 80, 880), (mx + 90, 880), (mx + 188, 846)),
           12, CREAM, 220)
    for dx in (-140, -70, 0, 70, 140):
        c.circle(mx + dx, 896 - abs(dx) * 0.06, 9, CREAM, 220)
    # Rim and coffee surface.
    c.ellipse(mx, top, 218, 80, mix(MUG, INK, 0.30))
    c.ellipse(mx, top - 4, 218, 80, MUG_LITE)
    c.ellipse(mx, top - 4, 196, 68, CREMA)
    c.ellipse(mx, top - 4, 182, 61, COFFEE)
    c.ellipse(mx - 40, top - 16, 110, 34, COFFEE_DARK, 120, rot=-0.06)
    # Crema swirls.
    for rx, ry, a0, a1 in ((150, 48, 2.6, 4.4), (118, 36, 5.2, 6.6),
                           (164, 54, 0.2, 1.5)):
        c.line(arc_pts(mx, top - 4, rx, ry, a0, a1), 6, CREMA, 150)
    # THE crooked heart: huge left lobe, tiny right lobe, tilted.
    heart = crooked_heart(mx - 8, top - 10, 0.90, -0.19)
    c.poly([(x + 5, y + 6) for x, y in heart], mix(COFFEE_DARK, FOAM, 0.25), 160)
    c.poly(heart, FOAM)
    c.outline_poly(heart, 4, mix(CREMA, WHITE, 0.4), 200)
    # Foam drips and stray blobs trailing from the pour point.
    for dx, dy, r in ((-128, -34, 15), (-96, -46, 10), (104, 26, 13),
                      (132, 8, 8), (58, 44, 9), (-58, 46, 7)):
        c.ellipse(mx + dx, top + dy, r, r * 0.55, FOAM, 235)
    c.line(bez((mx - 118, top - 30), (mx - 84, top - 20), (mx - 60, top - 30),
               (mx - 40, top - 18)), 9, FOAM, 220)


def draw_pour_and_steam(c):
    # Thin milk stream from the spout tip (706,448) down to the coffee,
    # landing just beside the heart's dent.
    stream = bez((706, 448), (700, 520), (672, 578), (656, 624), 40)
    c.line([(x + 4, y + 3) for x, y in stream], 13, mix(COFFEE, WHITE, 0.35), 120)
    c.line(stream, 10, FOAM)
    c.line(stream, 4, WHITE)
    c.ellipse(654, 630, 30, 11, FOAM)
    c.ellipse(654, 628, 17, 7, WHITE)
    for dx, dy, r in ((-34, -16, 6), (26, -22, 5), (-14, -30, 4)):
        c.circle(654 + dx, 630 + dy, r, FOAM, 230)
    # Steam curls: two lazy spirals over the mug, one over the pitcher.
    for sx, sy, s, a in ((800, 548, 0.9, 175), (884, 570, 0.7, 140)):
        pts = []
        for i in range(41):
            t = i / 40
            pts.append((sx + 34 * s * math.sin(t * 5.2) * (1 - t * 0.4),
                        sy - 128 * s * t))
        c.line(pts, 11 * s, WHITE, a)
        c.line(pts, 5 * s, WHITE, min(255, a + 50))


def finish(c):
    """Downsample 2x with a whisper of deterministic paper grain."""
    out = bytearray(SIZE * SIZE * 3)
    buf = c.buf
    row = W * 3
    for y in range(SIZE):
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * SIZE * 3
        for x in range(SIZE):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            # Sparse deterministic grain: only ~1 pixel in 23 shifts by
            # one step, enough for paper feel without bloating the PNG.
            grain = 1 if ((x * 73856093) ^ (y * 19349663)) % 23 == 0 else 0
            for k in range(3):
                v = (buf[i0 + k] + buf[i0 + 3 + k] +
                     buf[i1 + k] + buf[i1 + 3 + k] + 2) // 4
                out[o + k] = clamp(v + grain)
            o += 3
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        line = rgb[y * stride:(y + 1) * stride]
        raw.append(1)  # Sub filter: flat shapes compress well.
        prev = bytearray(3)
        for i in range(0, stride, 3):
            raw += bytes(((line[i] - prev[0]) & 255,
                          (line[i + 1] - prev[1]) & 255,
                          (line[i + 2] - prev[2]) & 255))
            prev = line[i:i + 3]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    c = Canvas()
    draw_background(c)
    draw_counter(c)
    draw_stool(c)
    draw_owl(c)
    draw_mug(c)
    draw_pitcher_and_wing(c)
    draw_pour_and_steam(c)
    path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    size = write_png(path, finish(c))
    print(f"wrote {path}: {SIZE}x{SIZE}, {size} bytes")


if __name__ == "__main__":
    main()
