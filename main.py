#!/usr/bin/env python3
"""The Fridge at 3 A.M. -- one PNG, pure stdlib.

Scene: inside an open fridge in a dark kitchen, the leftovers hold a
secret 3 a.m. tribunal around a little round table. The milk carton
stands guard and shines a flashlight at the cake, which is missing a
whole slice, wears sunglasses, and shrugs like it has no idea what
happened. A cheese in a party hat, a pickle with playing cards and a
row of wide-eyed eggs watch. The wall clock says exactly 3:00.

Rendering: everything is drawn with flat vector-ish shapes (rects,
rounded rects, ellipses, polygons, thick lines) into a 2x supersampled
RGB buffer, box-downscaled for anti-aliasing, and encoded as PNG with
zlib + struct. No third-party imports.
"""

import math
import os
import struct
import zlib

W = H = 1024          # final image size
SS = 2                # supersampling factor
IW, IH = W * SS, H * SS
buf = bytearray(IW * IH * 3)


# ---------------------------------------------------------------- colours
def C(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


INK = C("#1c2442")        # outline navy
NIGHT_TOP = C("#060b22")
NIGHT_BOT = C("#14204a")
FRIDGE_OUT = C("#9fb6d8")
FRIDGE_EDGE = C("#d7e5f7")
INNER_TOP = C("#fff2cf")  # warm fridge light
INNER_BOT = C("#cfe4f2")
SHELF = C("#8fb2d4")
CREAM = C("#fffaf0")
MILK_BLUE = C("#2f7fe0")
CAKE_PINK = C("#ff7fae")
CAKE_DEEP = C("#e84f86")
CAKE_SPONGE = C("#ffe3a3")
CHEESE = C("#ffc93c")
CHEESE_DARK = C("#eda812")
PICKLE = C("#58b368")
PICKLE_DARK = C("#2e7d46")
EGG = C("#fff6e8")
YOLK = C("#ffb627")
RED = C("#e63946")
TEAL = C("#14b8a6")
PURPLE = C("#7c5cd6")
WOOD = C("#b07a45")
WOOD_DARK = C("#7c4f27")
BEAM = C("#ffe98a")
GREY = C("#5b6b8c")


# ------------------------------------------------------------- primitives
def _row(y, x0, x1, col):
    """Fill internal pixels [x0, x1) on row y with col."""
    if x1 <= x0 or y < 0 or y >= IH:
        return
    x0 = max(0, x0)
    x1 = min(IW, x1)
    if x1 <= x0:
        return
    start = (y * IW + x0) * 3
    buf[start:start + (x1 - x0) * 3] = bytes(col) * (x1 - x0)


def rect(x, y, w, h, col):
    x0, y0 = round(x * SS), round(y * SS)
    x1, y1 = round((x + w) * SS), round((y + h) * SS)
    for yy in range(y0, y1):
        _row(yy, x0, x1, col)


def rrect(x, y, w, h, r, col):
    x0, y0 = round(x * SS), round(y * SS)
    x1, y1 = round((x + w) * SS), round((y + h) * SS)
    rr = r * SS
    for yy in range(y0, y1):
        # distance into the corner zone, if any
        dy = 0
        if yy < y0 + rr:
            dy = (y0 + rr) - yy
        elif yy >= y1 - rr:
            dy = yy - (y1 - rr) + 1
        inset = 0
        if dy:
            inset = int(rr - math.sqrt(max(0.0, rr * rr - dy * dy)))
        _row(yy, x0 + inset, x1 - inset, col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry) + 1
    for yy in range(y0, y1):
        t = (yy + 0.5 - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _row(yy, int(cx - dx), int(cx + dx) + 1, col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def poly(points, col):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys)) + 1
    n = len(pts)
    for yy in range(y0, y1):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1e = pts[i]
            x2, y2e = pts[(i + 1) % n]
            if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _row(yy, int(xs[i]), int(xs[i + 1]) + 1, col)


def line(x1, y1, x2, y2, w, col):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.0, w * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col)


def polyline(points, w, col, closed=False):
    pts = list(points) + ([points[0]] if closed else [])
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, col)


def arc(cx, cy, r, a0, a1, w, col):
    """Thick arc; angles in degrees, 0 = east, growing clockwise (y down)."""
    steps = max(8, int(abs(a1 - a0) / 6))
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    polyline(pts, w, col)


def gradient_rect(x, y, w, h, top, bot):
    y0, y1 = round(y * SS), round((y + h) * SS)
    for yy in range(y0, y1):
        t = (yy - y0) / max(1, y1 - y0 - 1)
        _row(yy, round(x * SS), round((x + w) * SS), mix(top, bot, t))


# ------------------------------------------------------------ face helpers
def eye(cx, cy, r, look_x=0, look_y=0, closed=False):
    if closed:
        arc(cx, cy - r * 0.4, r * 0.9, 25, 155, max(3, r * 0.32), INK)
        return
    ellipse(cx, cy, r, r * 1.18, C("#ffffff"))
    ellipse(cx, cy, r, r * 1.18, INK) if False else None
    circle(cx + look_x * r * 0.38, cy + look_y * r * 0.38, r * 0.52, INK)
    circle(cx + look_x * r * 0.38 - r * 0.18,
           cy + look_y * r * 0.38 - r * 0.2, r * 0.17, C("#ffffff"))


def blush(cx, cy, rx=17):
    ellipse(cx, cy, rx, rx * 0.55, C("#ffb3c2"))


def arm(x1, y1, x2, y2, col, w=17):
    line(x1, y1, x2, y2, w + 7, INK)
    line(x1, y1, x2, y2, w, col)
    circle(x2, y2, w * 0.62 + 3, INK)
    circle(x2, y2, w * 0.62, col)


# ------------------------------------------------------------------- scene
def draw_background():
    gradient_rect(0, 0, W, H, NIGHT_TOP, NIGHT_BOT)
    # a few sleepy stars / kitchen sparkles in the dark corners
    for sx, sy, sr in [(70, 110, 7), (120, 300, 5), (60, 560, 6),
                       (950, 150, 7), (920, 420, 5), (965, 700, 6),
                       (105, 830, 5), (900, 900, 5)]:
        poly([(sx, sy - sr * 2), (sx + sr * 0.55, sy - sr * 0.55),
              (sx + sr * 2, sy), (sx + sr * 0.55, sy + sr * 0.55),
              (sx, sy + sr * 2), (sx - sr * 0.55, sy + sr * 0.55),
              (sx - sr * 2, sy), (sx - sr * 0.55, sy - sr * 0.55)],
             C("#ffe9a8"))
    # crescent moon, top-left corner of the kitchen
    circle(96, 84, 42, C("#ffe9a8"))
    circle(118, 70, 38, NIGHT_TOP)


def draw_fridge():
    # pool of fridge light spilling onto the dark kitchen floor
    ellipse(470, 978, 400, 38, mix(NIGHT_BOT, C("#ffe6a8"), 0.22))
    ellipse(470, 972, 330, 32, mix(NIGHT_BOT, C("#ffe6a8"), 0.45))
    # ---- open door, swung out to the right (the fridge cue) ----
    door = [(722, 66), (958, 128), (958, 910), (722, 956)]
    poly(door, INK)
    poly([(732, 78), (946, 138), (946, 898), (732, 942)], FRIDGE_OUT)
    liner = [(748, 104), (926, 158), (926, 876), (748, 916)]
    poly(liner, INK)
    poly([(756, 114), (918, 166), (918, 866), (756, 904)], C("#e8f1fb"))
    # door bins with bottles/jars silhouetted in them
    for bin_y, items in [(330, [RED, C("#ffd34d"), TEAL]),
                         (560, [MILK_BLUE, C("#ff9f43")]),
                         (790, [PURPLE, PICKLE, RED])]:
        # bottles standing in the bin
        for i, col in enumerate(items):
            bx = 792 + i * 44
            by = bin_y - 108 + i * 4
            rrect(bx, by + 26, 34, 84, 9, INK)
            rrect(bx + 5, by + 31, 24, 74, 6, col)
            rrect(bx + 10, by, 14, 30, 5, INK)
            rrect(bx + 13, by + 4, 8, 22, 3, C("#fff3b0"))
            rrect(bx + 9, by + 52, 16, 26, 4, C("#ffffff"))
        # the bin rail itself, slanted with the door's perspective
        poly([(762, bin_y), (914, bin_y + 34), (914, bin_y + 78),
              (762, bin_y + 44)], INK)
        poly([(768, bin_y + 6), (908, bin_y + 38), (908, bin_y + 70),
              (768, bin_y + 38)], mix(FRIDGE_OUT, C("#ffffff"), 0.35))
    # door handle on the far edge + hinges at the body
    line(934, 430, 934, 620, 17, INK)
    line(934, 430, 934, 620, 9, FRIDGE_EDGE)
    for hy in (150, 830):
        rrect(706, hy, 34, 44, 8, INK)
        rrect(712, hy + 6, 22, 32, 6, GREY)
    # ---- fridge body + open cavity ----
    rrect(92, 46, 644, 932, 42, INK)
    rrect(100, 54, 628, 916, 36, FRIDGE_OUT)
    rrect(128, 82, 572, 862, 28, INK)
    # interior: warm at the top where the bulb is, cooler below
    gradient_rect(138, 92, 552, 842, INNER_TOP, INNER_BOT)
    rrect(138, 92, 552, 26, 13, INNER_TOP)
    # rubber door seal just inside the frame
    polyline([(150, 104), (678, 104), (678, 922), (150, 922)], 7,
             mix(FRIDGE_OUT, INK, 0.35), closed=True)
    # shelf lines + crisper drawer at the bottom
    for sy in (306, 926):
        rect(138, sy, 552, 12, SHELF)
        rect(138, sy + 12, 552, 5, mix(SHELF, INK, 0.25))
    rrect(162, 856, 504, 68, 14, mix(INNER_BOT, SHELF, 0.45))
    rrect(162, 856, 504, 68, 14, mix(INNER_BOT, SHELF, 0.45))
    line(162, 856, 666, 856, 7, SHELF)
    rrect(364, 876, 100, 14, 7, SHELF)          # crisper handle
    # little feet
    for fx in (170, 640):
        rrect(fx, 970, 54, 22, 8, INK)


def draw_bulb_and_clock():
    # glowing bulb hanging centre-top inside
    for r, t in [(92, 0.22), (66, 0.42), (44, 0.65)]:
        ellipse(414, 168, r, r, mix(INNER_TOP, C("#ffd34d"), t))
    rect(400, 92, 28, 30, GREY)
    circle(414, 162, 38, INK)
    circle(414, 162, 32, C("#ffe066"))
    circle(402, 148, 10, C("#fff7d6"))
    for ang in (165, 205, 250, 295, 340, 15):
        a = math.radians(ang)
        line(414 + 50 * math.cos(a), 162 + 50 * math.sin(a),
             414 + 68 * math.cos(a), 162 + 68 * math.sin(a), 8, C("#f4b942"))
    # wall clock: exactly 3:00
    cx, cy, r = 592, 196, 68
    circle(cx, cy, r + 7, INK)
    circle(cx, cy, r, C("#ffffff"))
    for k in range(12):
        a = math.radians(k * 30)
        big = k % 3 == 0
        line(cx + (r - (20 if big else 13)) * math.sin(a),
             cy - (r - (20 if big else 13)) * math.cos(a),
             cx + (r - 7) * math.sin(a), cy - (r - 7) * math.cos(a),
             8 if big else 5, INK)
    line(cx, cy, cx, cy - 52, 11, INK)          # minute hand: up
    line(cx, cy, cx + 40, cy, 13, RED)          # hour hand: 3
    circle(cx, cy, 10, INK)


def draw_top_shelf_sleepers():
    """Small sleepy items on the top shelf, either side of the bulb/clock."""
    # jam jar dozing on the top shelf, left of the bulb
    x, y = 196, 214
    rrect(x, y, 92, 92, 18, INK)
    rrect(x + 6, y + 6, 80, 80, 14, C("#d94f70"))
    rrect(x - 4, y - 22, 100, 28, 10, INK)
    rrect(x + 2, y - 17, 88, 18, 8, RED)
    ellipse(x + 46, y + 56, 26, 20, C("#ffd9e2"))
    eye(x + 30, y + 42, 8, closed=True)
    eye(x + 62, y + 42, 8, closed=True)
    arc(x + 46, y + 50, 9, 30, 150, 5, INK)
    # floating Zzz as two small zigzags above the jar
    for zx, zy, s in [(258, 156, 12), (290, 120, 16)]:
        polyline([(zx - s, zy - s), (zx + s, zy - s),
                  (zx - s, zy + s), (zx + s, zy + s)], 7, PURPLE)
    # ketchup bottle standing very still beside the jam
    x = 316
    poly([(x, 306), (x, 240), (x + 14, 212), (x + 40, 212), (x + 54, 240),
          (x + 54, 306)], INK)
    poly([(x + 6, 302), (x + 6, 242), (x + 18, 220), (x + 36, 220),
          (x + 48, 242), (x + 48, 302)], RED)
    rrect(x + 18, 188, 18, 28, 6, INK)
    rrect(x + 22, 192, 10, 20, 4, C("#ffd34d"))
    eye(x + 18, 264, 7, look_x=1)
    eye(x + 38, 264, 7, look_x=1)


def draw_bunting():
    """Secret-party bunting strung across the main compartment."""
    cols = [RED, C("#ffd34d"), TEAL, CAKE_PINK, PURPLE]
    for x0, x1, sag in [(150, 414, 46), (414, 678, 46)]:
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((x0 + (x1 - x0) * t,
                        348 + sag * 4 * t * (1 - t)))
        polyline(pts, 5, INK)
        for i in range(6):
            t = (i + 0.5) / 6
            fx = x0 + (x1 - x0) * t
            fy = 348 + sag * 4 * t * (1 - t)
            poly([(fx - 21, fy - 2), (fx + 21, fy - 2), (fx, fy + 42)], INK)
            poly([(fx - 15, fy + 2), (fx + 15, fy + 2), (fx, fy + 34)],
                 cols[i % len(cols)])


def shadow(cx, cy, rx):
    ellipse(cx, cy, rx, rx * 0.20, mix(INNER_BOT, INK, 0.28))


def draw_cheese():
    """Cheese wedge in a party hat, behind the table, waving a tiny flag."""
    cx, base = 362, 618
    shadow(cx, base + 8, 96)
    # wedge body
    pts = [(cx - 98, base), (cx + 98, base), (cx + 30, base - 168)]
    poly([(x, y) for x, y in pts], INK)
    inner = [(cx - 86, base - 9), (cx + 86, base - 9), (cx + 28, base - 150)]
    poly(inner, CHEESE)
    for hx, hy, hr in [(cx - 46, base - 38, 17), (cx + 34, base - 34, 13),
                       (cx - 6, base - 86, 12), (cx + 52, base - 78, 9)]:
        circle(hx, hy, hr, CHEESE_DARK)
    # face, looking right at the cake
    eye(cx - 18, base - 62, 13, look_x=1)
    eye(cx + 22, base - 62, 13, look_x=1)
    arc(cx + 2, base - 44, 15, 20, 160, 6, INK)
    blush(cx - 44, base - 40, 13)
    # party hat
    hx, hy = cx + 22, base - 158
    poly([(hx - 34, hy + 6), (hx + 34, hy + 6), (hx + 6, hy - 88)], INK)
    poly([(hx - 27, hy), (hx + 27, hy), (hx + 5, hy - 74)], TEAL)
    line(hx - 18, hy - 24, hx + 20, hy - 24, 11, C("#ffd34d"))
    circle(hx + 6, hy - 92, 15, INK)
    circle(hx + 6, hy - 92, 11, RED)
    # arm waving
    arm(cx + 66, base - 54, cx + 116, base - 104, CHEESE)


def draw_pickle_jar():
    """Pickles in their jar behind the table, one pressed to the glass."""
    cx, top, base = 570, 442, 656
    shadow(cx, base + 8, 82)
    rrect(cx - 72, top, 144, base - top, 26, INK)
    rrect(cx - 64, top + 8, 128, base - top - 16, 20, C("#bfe6c8"))
    # pickles inside
    for px, py, tilt in [(cx - 34, top + 92, -14), (cx + 30, top + 86, 12),
                         (cx - 2, top + 128, 0)]:
        ellipse(px, py, 27, 58, INK)
        ellipse(px, py, 21, 52, PICKLE)
        for bx, by in [(-9, -26), (8, -6), (-7, 18), (9, 34)]:
            circle(px + bx, py + by, 4, PICKLE_DARK)
    # the front pickle's face, squished on the glass
    eye(cx - 16, top + 112, 10, look_x=-1)
    eye(cx + 14, top + 112, 10, look_x=-1)
    circle(cx - 1, top + 140, 8, INK)
    # lid, popped open and tilted
    poly([(cx - 78, top + 2), (cx + 60, top - 26), (cx + 70, top + 2),
          (cx - 66, top + 26)], INK)
    poly([(cx - 68, top + 2), (cx + 56, top - 18), (cx + 62, top),
          (cx - 58, top + 18)], C("#f4b942"))
    # glass shine
    line(cx - 46, top + 34, cx - 46, base - 44, 11, C("#eaffef"))


def draw_table():
    cx, cy = 414, 712
    # legs
    for lx in (cx - 132, cx + 132):
        poly([(lx - 17, cy + 26), (lx + 17, cy + 26),
              (lx + 26, cy + 178), (lx - 26, cy + 178)], INK)
        poly([(lx - 10, cy + 30), (lx + 10, cy + 30),
              (lx + 17, cy + 170), (lx - 17, cy + 170)], WOOD_DARK)
    shadow(cx, cy + 196, 240)
    # tabletop
    ellipse(cx, cy, 216, 72, INK)
    ellipse(cx, cy - 7, 208, 66, WOOD)
    ellipse(cx, cy - 12, 178, 50, mix(WOOD, C("#ffffff"), 0.16))
    # evidence on the table: the missing slice on a plate, a fork beside it.
    # Side view of a wedge: tall cut face on the right, point to the left,
    # pink frosting along the slanted top, sponge layers across the face.
    px, py = cx - 58, cy - 22
    ellipse(px, py + 18, 92, 24, INK)
    ellipse(px, py + 14, 86, 21, C("#ffffff"))
    poly([(px - 62, py + 10), (px + 50, py + 10), (px + 50, py - 46)], INK)
    poly([(px - 52, py + 4), (px + 42, py + 4), (px + 42, py - 38)],
         CAKE_SPONGE)
    line(px - 52, py + 2, px + 42, py - 38, 13, CAKE_DEEP)   # frosting top
    line(px + 14, py - 12, px + 42, py - 12, 9, CAKE_PINK)   # layer stripes
    line(px + 26, py + 2 - 26, px + 42, py - 24, 9, CAKE_PINK)
    circle(px + 34, py - 48, 14, INK)
    circle(px + 34, py - 48, 10, RED)
    circle(px + 30, py - 52, 3, C("#ffb3c2"))
    # fork
    line(px - 92, py + 24, px - 116, py - 30, 9, GREY)
    for fx in (-11, 0, 11):
        line(px - 116 + fx, py - 30, px - 120 + fx, py - 54, 6, GREY)
    # two tiny mugs + scattered playing cards (the meeting ran long)
    for kx, ky, ka in [(cx - 96, cy + 20, -18), (cx - 52, cy + 30, 12)]:
        a = math.radians(ka)
        corners = []
        for dx, dy in [(-24, -34), (24, -34), (24, 34), (-24, 34)]:
            corners.append((kx + dx * math.cos(a) - dy * math.sin(a),
                            ky + dx * math.sin(a) + dy * math.cos(a)))
        poly(corners, INK)
        inner = [(kx + (x - kx) * 0.82, ky + (y - ky) * 0.82) for x, y in corners]
        poly(inner, C("#ffffff"))
        circle(kx, ky, 8, RED)


def draw_milk_guard():
    """Milk carton on guard duty, flashlight aimed at the cake."""
    x, top, base, w = 166, 436, 884, 140
    shadow(x + w / 2, base + 10, 92)
    # legs / boots
    for lx in (x + 34, x + w - 34):
        line(lx, base - 6, lx, base + 26, 22, INK)
        ellipse(lx + 8, base + 32, 30, 13, INK)
    # carton body
    rrect(x, top + 62, w, base - top - 62, 16, INK)
    rrect(x + 7, top + 69, w - 14, base - top - 76, 12, CREAM)
    # gabled top
    poly([(x, top + 70), (x + w / 2, top), (x + w, top + 70)], INK)
    poly([(x + 10, top + 64), (x + w / 2, top + 10), (x + w - 10, top + 64)],
         MILK_BLUE)
    rect(x + w / 2 - 30, top - 8, 60, 18, INK)
    rect(x + w / 2 - 24, top - 4, 48, 10, C("#ffd34d"))
    # blue label band with a white drop (no words needed)
    rect(x + 7, base - 150, w - 14, 96, MILK_BLUE)
    poly([(x + w / 2, base - 138), (x + w / 2 - 24, base - 92),
          (x + w / 2 + 24, base - 92)], C("#ffffff"))
    circle(x + w / 2, base - 92, 24, C("#ffffff"))
    # stern face, eyes locked on the cake
    eye(x + 46, top + 128, 15, look_x=1)
    eye(x + w - 46, top + 128, 15, look_x=1)
    line(x + 28, top + 100, x + 64, top + 112, 9, INK)     # brows
    line(x + w - 28, top + 100, x + w - 64, top + 112, 9, INK)
    line(x + w / 2 - 20, top + 176, x + w / 2 + 20, top + 176, 8, INK)
    # left arm on hip, right arm holding the flashlight out
    arm(x + 8, top + 210, x - 34, top + 300, CREAM)
    arm(x + w - 6, top + 216, x + w + 66, top + 176, CREAM)
    # flashlight
    fx, fy = x + w + 78, top + 168
    poly([(fx - 34, fy - 20), (fx + 26, fy - 30), (fx + 26, fy + 30),
          (fx - 34, fy + 20)], INK)
    poly([(fx - 26, fy - 14), (fx + 18, fy - 22), (fx + 18, fy + 22),
          (fx - 26, fy + 14)], GREY)
    ellipse(fx + 24, fy, 10, 27, C("#fff3b0"))


def draw_beam():
    # Flashlight cone from the milk's torch onto the cake. Drawn after the
    # table (so it visibly crosses the scene) but before the milk and cake
    # themselves, with bright edges so it reads at thumbnail size.
    poly([(392, 584), (516, 618), (516, 800), (392, 628)], BEAM)
    line(392, 584, 516, 618, 7, C("#f4b942"))
    line(392, 628, 516, 800, 7, C("#f4b942"))
    # dust motes caught in the beam
    for dx, dy in [(430, 618), (462, 652), (446, 692), (486, 716)]:
        circle(dx, dy, 5, C("#fff7d6"))


def draw_cake():
    """The suspect: big pink cake, one slice gone, sunglasses, shrugging."""
    cx, base = 556, 884
    shadow(cx, base + 10, 128)
    # boots
    for lx in (cx - 58, cx + 58):
        line(lx, base - 4, lx, base + 26, 22, INK)
        ellipse(lx + 8, base + 32, 30, 13, INK)
    # shrug arms, palms up
    arm(cx - 106, base - 196, cx - 156, base - 262, CAKE_PINK)
    arm(cx + 106, base - 196, cx + 140, base - 264, CAKE_PINK)
    # body: cylinder with the front-right wedge cut away
    top = base - 268
    rrect(cx - 122, top, 244, base - top, 26, INK)
    rrect(cx - 114, top + 8, 228, base - top - 16, 20, CAKE_PINK)
    # frosting drips along the top
    ellipse(cx, top + 16, 114, 34, CAKE_DEEP)
    for dx, dl in [(-92, 44), (-52, 62), (-8, 40), (38, 58), (82, 42)]:
        ellipse(cx + dx, top + 30 + dl / 2, 17, dl / 2 + 12, CAKE_DEEP)
    # the missing wedge: pale sponge layers where the slice was
    poly([(cx + 18, top + 22), (cx + 114, top + 66), (cx + 114, base - 26),
          (cx + 18, base - 62)], INK)
    poly([(cx + 26, top + 30), (cx + 106, top + 70), (cx + 106, base - 34),
          (cx + 26, base - 66)], CAKE_SPONGE)
    for ly in (top + 108, top + 168):
        line(cx + 30, ly, cx + 104, ly + 34, 13, CAKE_DEEP)
    # crumbs trailing from the cut
    for kx, ky, kr in [(cx + 96, base + 2, 9), (cx + 52, base + 14, 7),
                       (cx + 128, base + 18, 6), (cx - 20, base + 10, 6)]:
        circle(kx, ky, kr, CAKE_SPONGE)
    # cherry on top, still there (suspiciously)
    arc(cx - 34, top - 34, 30, 180, 320, 7, PICKLE_DARK)
    circle(cx - 40, top - 12, 26, INK)
    circle(cx - 40, top - 12, 20, RED)
    circle(cx - 48, top - 20, 6, C("#ffb3c2"))
    # sunglasses + innocent whistle mouth
    for sx in (cx - 62, cx + 2):
        rrect(sx, top + 84, 58, 42, 16, INK)
        line(sx + 10, top + 116, sx + 34, top + 92, 8, C("#7dd3fc"))
    line(cx - 4, top + 98, cx + 2, top + 98, 9, INK)
    line(cx - 122, top + 92, cx - 62, top + 96, 8, INK)
    circle(cx - 34, top + 168, 13, INK)          # whistling 'o'
    circle(cx - 34, top + 168, 7, C("#8a2b4d"))
    blush(cx - 88, top + 156, 15)


def draw_eggs():
    """Egg carton audience along the front, gasping at the evidence."""
    cx, base = 414, 946
    # eggs peeking over the carton
    for i, ex in enumerate((cx - 104, cx - 36, cx + 36, cx + 104)):
        ey = base - 66 - (14 if i % 2 else 0)
        ellipse(ex, ey, 40, 50, INK)
        ellipse(ex, ey, 34, 44, EGG)
        eye(ex - 13, ey - 6, 9, look_x=1)
        eye(ex + 13, ey - 6, 9, look_x=1)
        circle(ex, ey + 18, 7, INK)              # little gasp
    # carton front
    rrect(cx - 168, base - 58, 336, 62, 14, INK)
    rrect(cx - 160, base - 50, 320, 46, 10, C("#c9a876"))
    for gx in range(cx - 128, cx + 140, 64):
        line(gx, base - 48, gx, base - 8, 6, mix(C("#c9a876"), INK, 0.3))


def draw():
    draw_background()
    draw_fridge()
    draw_bulb_and_clock()
    draw_top_shelf_sleepers()
    draw_bunting()
    draw_cheese()
    draw_pickle_jar()
    draw_beam()
    draw_table()
    draw_milk_guard()
    draw_cake()
    draw_eggs()


# --------------------------------------------------------------- PNG output
def downscale():
    """Box-downscale the 2x buffer to the final size."""
    out = bytearray(W * H * 3)
    stride = IW * 3
    for y in range(H):
        r1 = (2 * y) * stride
        r2 = r1 + stride
        o = y * W * 3
        row1 = buf[r1:r1 + stride]
        row2 = buf[r2:r2 + stride]
        for x in range(W):
            i = x * 6
            j = o + x * 3
            out[j] = (row1[i] + row1[i + 3] + row2[i] + row2[i + 3]) >> 2
            out[j + 1] = (row1[i + 1] + row1[i + 4] + row2[i + 1] + row2[i + 4]) >> 2
            out[j + 2] = (row1[i + 2] + row1[i + 5] + row2[i + 2] + row2[i + 5]) >> 2
    return bytes(out)


def png_bytes(pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: none
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downscale())
    for path in ("/output/entry.png", os.path.join("output", "entry.png")):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
            print(f"wrote {path} ({len(data)} bytes, {W}x{H})")
            return
        except OSError:
            continue
    raise SystemExit("could not write entry.png anywhere")


if __name__ == "__main__":
    main()
