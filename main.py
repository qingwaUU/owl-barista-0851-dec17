#!/usr/bin/env python3
"""One Pour Past Bedtime.

A tiny sleepy owl barista pours one last latte in a deep-indigo,
pre-dawn cafe.  The cream heart lands hilariously crooked.

Pure Python standard library only (math / os / struct / zlib).
Rendered at 2048x2048 with a small hand-rolled rasterizer, then
box-downsampled to a deterministic 1024x1024 PNG.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
OUT = 1024                  # final size
W = OUT * SS                # render size (2048)
H = OUT * SS

_buf = bytearray(W * H * 3)
_blend_tables = {}


# --------------------------------------------------------------------------
# colour helpers
# --------------------------------------------------------------------------
def C(hexstr):
    """'#rrggbb' -> (r, g, b)"""
    return (int(hexstr[1:3], 16), int(hexstr[3:5], 16), int(hexstr[5:7], 16))


def mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


def shade(col, f):
    return (max(0, min(255, int(col[0] * f))),
            max(0, min(255, int(col[1] * f))),
            max(0, min(255, int(col[2] * f))))


# palette -------------------------------------------------------------------
INDIGO_TOP = C("#101736")
INDIGO_MID = C("#232050")
INDIGO_LOW = C("#2b1f47")
WINDOW_BLUE = C("#1d2c63")
WINDOW_DEEP = C("#16224e")
MOON = C("#f6ead0")
STAR = C("#ffeec4")
BULB = C("#ffd98a")
BULB_CORE = C("#fff3cf")
COUNTER = C("#33201a")
COUNTER_DARK = C("#211410")
COUNTER_LINE = C("#1a0f0b")

FEATHER = C("#8a5a33")
FEATHER_DARK = C("#6b4223")
FEATHER_DEEP = C("#4f2f18")
FEATHER_LIGHT = C("#a9743f")
FACE = C("#f7e7c8")
FACE_SHADE = C("#ecd3a8")
INK = C("#2a1a10")
IRIS = C("#e8a33d")
BEAK = C("#f08c2e")
BEAK_DARK = C("#c96a1c")
CHEEK = C("#f2a18c")
CAP_TEAL = C("#2e7f86")
CAP_TEAL_DARK = C("#22646b")
CAP_CREAM = C("#f3e5c3")
APRON = C("#7d9b76")
APRON_DARK = C("#5f7d58")
APRON_LIGHT = C("#93ad8a")
STEEL = C("#b9c4cc")
STEEL_DARK = C("#7e8d97")
STEEL_DEEP = C("#55636d")
MILK = C("#fffaf0")
MUG_RED = C("#a52a30")
MUG_DARK = C("#7c1d24")
MUG_LIGHT = C("#c0403f")
CREAM_RIM = C("#f6ead2")
LATTE = C("#b57a45")
LATTE_DARK = C("#96602f")
CREMA = C("#d9a868")
HEART = C("#fff4de")
STEAM = C("#ffffff")


# --------------------------------------------------------------------------
# rasterizer (all coordinates are in 1024-space, scaled internally)
# --------------------------------------------------------------------------
def _span(y, x0, x1, col, alpha):
    """Fill horizontal span [x0, x1) on render row y."""
    if y < 0 or y >= H:
        return
    if x0 < 0:
        x0 = 0
    if x1 > W:
        x1 = W
    if x1 <= x0:
        return
    base = y * W * 3
    if alpha >= 0.999:
        _buf[base + x0 * 3: base + x1 * 3] = bytes(col) * (x1 - x0)
    else:
        # alpha blend at C speed: per-channel byte translation tables
        # (cached, alpha quantized to 1/255) applied to strided slices
        key = (col, int(alpha * 255 + 0.5))
        tables = _blend_tables.get(key)
        if tables is None:
            a = key[1] / 255.0
            ia = 1.0 - a
            tables = tuple(
                bytes(int(v * ia + c * a) for v in range(256)) for c in col)
            _blend_tables[key] = tables
        buf = _buf
        for ch in range(3):
            lo = base + x0 * 3 + ch
            hi = base + x1 * 3 + ch
            buf[lo:hi:3] = buf[lo:hi:3].translate(tables[ch])


def _clip_span(y1024, clip):
    """x-range (1024-space) of axis-aligned clip ellipse on a row, or None."""
    cx, cy, rx, ry = clip
    t = (y1024 - cy) / ry
    if t <= -1.0 or t >= 1.0:
        return None
    dx = rx * math.sqrt(1.0 - t * t)
    return (cx - dx, cx + dx)


def ellipse(cx, cy, rx, ry, col, alpha=1.0, clip=None):
    y0 = int((cy - ry) * SS)
    y1 = int((cy + ry) * SS) + 1
    for y in range(max(0, y0), min(H, y1)):
        yk = (y + 0.5) / SS
        t = (yk - cy) / ry
        if t <= -1.0 or t >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        xa, xb = cx - dx, cx + dx
        if clip is not None:
            cs = _clip_span(yk, clip)
            if cs is None:
                continue
            xa = max(xa, cs[0])
            xb = min(xb, cs[1])
        _span(y, int(xa * SS), int(xb * SS) + 1, col, alpha)


def polygon(points, col, alpha=1.0, clip=None):
    """Scanline even-odd polygon fill; points in 1024-space."""
    ys = [p[1] for p in points]
    y0 = int(min(ys) * SS)
    y1 = int(max(ys) * SS) + 1
    n = len(points)
    edges = [(points[i], points[(i + 1) % n]) for i in range(n)]
    for y in range(max(0, y0), min(H, y1)):
        yk = (y + 0.5) / SS
        xs = []
        for (ax, ay), (bx, by) in edges:
            if (ay <= yk < by) or (by <= yk < ay):
                xs.append(ax + (yk - ay) * (bx - ax) / (by - ay))
        if len(xs) < 2:
            continue
        xs.sort()
        cs = _clip_span(yk, clip) if clip is not None else None
        if clip is not None and cs is None:
            continue
        for i in range(0, len(xs) - 1, 2):
            xa, xb = xs[i], xs[i + 1]
            if cs is not None:
                xa = max(xa, cs[0])
                xb = min(xb, cs[1])
            _span(y, int(xa * SS), int(xb * SS) + 1, col, alpha)


def capsule(p1, p2, width, col, alpha=1.0, clip=None):
    """Thick line segment with round caps; width is diameter."""
    r = width * 0.5
    x0 = int((min(p1[0], p2[0]) - r) * SS)
    x1 = int((max(p1[0], p2[0]) + r) * SS) + 1
    y0 = int((min(p1[1], p2[1]) - r) * SS)
    y1 = int((max(p1[1], p2[1]) + r) * SS) + 1
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    seg2 = dx * dx + dy * dy
    r2 = r * r
    for y in range(max(0, y0), min(H, y1)):
        yk = (y + 0.5) / SS
        cs = _clip_span(yk, clip) if clip is not None else None
        if clip is not None and cs is None:
            continue
        run_start = None
        for x in range(max(0, x0), min(W, x1) + 1):
            inside = False
            if x < min(W, x1):
                xk = (x + 0.5) / SS
                if seg2 == 0:
                    t = 0.0
                else:
                    t = ((xk - p1[0]) * dx + (yk - p1[1]) * dy) / seg2
                    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                px = p1[0] + t * dx - xk
                py = p1[1] + t * dy - yk
                inside = px * px + py * py <= r2
                if inside and cs is not None and not (cs[0] <= xk <= cs[1]):
                    inside = False
            if inside and run_start is None:
                run_start = x
            elif not inside and run_start is not None:
                _span(y, run_start, x, col, alpha)
                run_start = None


def polyline(points, width, col, alpha=1.0, clip=None, width_end=None):
    """Thick polyline stamped with overlapping discs (fast span fills)."""
    n = len(points) - 1
    # stamps overlap, so soften per-stamp alpha to hit the target overall
    spacing = max(1.6, width * 0.20)
    if alpha < 0.999:
        stamp_alpha = 1.0 - (1.0 - alpha) ** (spacing / max(width, 1.0))
    else:
        stamp_alpha = 1.0
    for i in range(n):
        w = width
        if width_end is not None and n > 0:
            w = width + (width_end - width) * (i / n)
        (ax, ay), (bx, by) = points[i], points[i + 1]
        seg = math.hypot(bx - ax, by - ay)
        steps = max(1, int(seg / spacing) + 1)
        for j in range(steps + 1):
            t = j / steps
            ellipse(ax + (bx - ax) * t, ay + (by - ay) * t,
                    w * 0.5, w * 0.5, col, stamp_alpha, clip)


def bezier(p0, p1, p2, p3, steps=40):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def arc(cx, cy, rx, ry, a0, a1, width, col, alpha=1.0, clip=None):
    """Elliptical arc stroke; angles in degrees, 0=east, 90=south."""
    sweep = abs(a1 - a0)
    steps = max(8, int(sweep / 3.0))
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    polyline(pts, width, col, alpha, clip)


def crescent(cx, cy, r, dx, dy, col, alpha=1.0):
    """Disc with an offset disc bitten out of it."""
    y0 = int((cy - r) * SS)
    y1 = int((cy + r) * SS) + 1
    for y in range(max(0, y0), min(H, y1)):
        yk = (y + 0.5) / SS
        t = (yk - cy) / r
        if t <= -1.0 or t >= 1.0:
            continue
        half = r * math.sqrt(1.0 - t * t)
        xa, xb = cx - half, cx + half
        # subtract inner disc span
        ti = (yk - (cy + dy)) / (r * 0.86)
        if -1.0 < ti < 1.0:
            hi = r * 0.86 * math.sqrt(1.0 - ti * ti)
            ia, ib = cx + dx - hi, cx + dx + hi
            if ia > xa:
                _span(y, int(xa * SS), int(min(ia, xb) * SS) + 1, col, alpha)
            if ib < xb:
                _span(y, int(max(ib, xa) * SS), int(xb * SS) + 1, col, alpha)
        else:
            _span(y, int(xa * SS), int(xb * SS) + 1, col, alpha)


def radial_glow(cx, cy, rx, ry, col, max_alpha):
    """Soft elliptical glow / shadow with quadratic falloff (2px blocks)."""
    y0 = int((cy - ry) * SS)
    y1 = int((cy + ry) * SS) + 1
    x0 = int((cx - rx) * SS)
    x1 = int((cx + rx) * SS) + 1
    # merge horizontal runs of equal quantized alpha into single spans
    for y in range(max(0, y0), min(H, y1), 2):
        yk = (y + 1.0) / SS
        ty = (yk - cy) / ry
        run_x = None
        run_a = 0.0
        x = max(0, x0)
        x_end = min(W, x1)
        while x <= x_end:
            a = 0.0
            if x < x_end:
                xk = (x + 3.0) / SS
                tx = (xk - cx) / rx
                d2 = tx * tx + ty * ty
                if d2 < 1.0:
                    a = round(max_alpha * (1.0 - d2) ** 2 * 96) / 96.0
            if a != run_a:
                if run_x is not None and run_a > 0.004:
                    _span(y, run_x, x, col, run_a)
                    _span(y + 1, run_x, x, col, run_a)
                run_x = x
                run_a = a
            x += 4


def rounded_rect(x, y, w, h, r, col, alpha=1.0, clip=None):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for i in range(7):
            a = math.radians(a0 + 90.0 * i / 6)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    polygon(pts, col, alpha, clip)


def heart_points(cx, cy, w, h, rot_deg, squash=1.0, big_side=1.22):
    """Parametric heart; one lobe swollen, rotated, perspective-squashed."""
    pts = []
    rot = math.radians(rot_deg)
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(90):
        t = 2.0 * math.pi * i / 90
        x = 16.0 * math.sin(t) ** 3
        y = (13.0 * math.cos(t) - 5.0 * math.cos(2 * t)
             - 2.0 * math.cos(3 * t) - math.cos(4 * t))
        if x > 0:
            x *= big_side            # swollen right lobe
        x = x / 17.0 * (w * 0.5)
        y = -y / 17.0 * (h * 0.5)
        xr = x * cr - y * sr
        yr = (x * sr + y * cr) * squash
        pts.append((cx + xr, cy + yr))
    return pts


def star(cx, cy, r, col, alpha=1.0):
    ellipse(cx, cy, r, r, col, alpha)
    capsule((cx - r * 2.6, cy), (cx + r * 2.6, cy), r * 0.55, col, alpha * 0.55)
    capsule((cx, cy - r * 2.6), (cx, cy + r * 2.6), r * 0.55, col, alpha * 0.55)


# --------------------------------------------------------------------------
# scene
# --------------------------------------------------------------------------
def draw_background():
    # vertical indigo gradient
    for y in range(H):
        t = y / H
        if t < 0.55:
            col = mix(INDIGO_TOP, INDIGO_MID, t / 0.55)
        else:
            col = mix(INDIGO_MID, INDIGO_LOW, (t - 0.55) / 0.45)
        _span(y, 0, W, col, 1.0)

    # arched window, upper right
    wx0, wx1, wy_top, wy_bot = 588, 972, 64, 560
    arch_cx, arch_r = (wx0 + wx1) / 2.0, (wx1 - wx0) / 2.0
    arch_cy = wy_top + arch_r
    frame = []
    for i in range(25):
        a = math.radians(180 + 180.0 * i / 24)
        frame.append((arch_cx + (arch_r + 14) * math.cos(a),
                      arch_cy + (arch_r + 14) * math.sin(a)))
    frame += [(wx1 + 14, wy_bot), (wx0 - 14, wy_bot)]
    polygon(frame, C("#3d2a1e"))
    glass = []
    for i in range(25):
        a = math.radians(180 + 180.0 * i / 24)
        glass.append((arch_cx + arch_r * math.cos(a),
                      arch_cy + arch_r * math.sin(a)))
    glass += [(wx1, wy_bot), (wx0, wy_bot)]
    polygon(glass, WINDOW_BLUE)
    polygon([(wx0, 400), (wx1, 330), (wx1, wy_bot), (wx0, wy_bot)],
            WINDOW_DEEP, alpha=0.55)
    # mullions
    capsule((arch_cx, wy_top + 6), (arch_cx, wy_bot), 13, C("#3d2a1e"))
    capsule((wx0 + 4, 330), (wx1 - 4, 330), 13, C("#3d2a1e"))
    capsule((wx0 - 20, wy_bot), (wx1 + 20, wy_bot), 22, C("#4a3423"))

    # crescent moon + stars inside the window
    radial_glow(852, 168, 120, 120, C("#f2dfae"), 0.30)
    crescent(852, 168, 52, 26, -14, MOON)
    for sx, sy, sr in ((660, 140, 3.4), (716, 96, 2.6), (770, 210, 2.8),
                       (648, 262, 2.4), (918, 292, 3.0), (700, 420, 2.2),
                       (902, 448, 2.5), (800, 478, 2.0), (640, 500, 2.2),
                       (760, 130, 2.0), (930, 130, 2.4)):
        star(sx, sy, sr, STAR, alpha=0.9)

    # warm lamplight pool behind the owl and mug
    radial_glow(470, 520, 620, 560, C("#ffbe78"), 0.34)
    radial_glow(720, 760, 420, 340, C("#ffa860"), 0.26)

    # string lights sagging across the top
    for (x0, y0, x1, y1, sag, n) in ((30, 46, 560, 26, 92, 7),
                                     (520, 30, 1010, 58, 84, 7)):
        pts = []
        for i in range(41):
            t = i / 40
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t + sag * 4 * t * (1 - t)
            pts.append((x, y))
        polyline(pts, 3.2, C("#191126"), alpha=0.85)
        for i in range(n):
            t = (i + 0.5) / n
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t + sag * 4 * t * (1 - t)
            capsule((x, y), (x, y + 15), 4, C("#191126"))
            radial_glow(x, y + 27, 34, 34, BULB, 0.5)
            ellipse(x, y + 27, 10.5, 12.5, BULB)
            ellipse(x - 3, y + 22, 4, 5, BULB_CORE)

    # soft bokeh dots in the dark
    for bx, by, br, ba in ((90, 430, 26, 0.07), (150, 620, 18, 0.06),
                           (60, 760, 30, 0.055), (520, 120, 15, 0.07),
                           (980, 640, 22, 0.07), (430, 80, 12, 0.06),
                           (250, 90, 17, 0.055)):
        ellipse(bx, by, br, br, BULB, alpha=ba)
        ellipse(bx, by, br * 0.62, br * 0.62, BULB, alpha=ba * 0.8)

    # counter
    for y in range(int(838 * SS), H):
        t = (y / SS - 838) / (1024 - 838)
        _span(y, 0, W, mix(COUNTER, COUNTER_DARK, t), 1.0)
    capsule((0, 840), (1024, 840), 5, C("#553723"))
    for ly in (892, 946, 994):
        capsule((0, ly), (1024, ly), 3.4, COUNTER_LINE, alpha=0.75)
    for lx in (150, 470, 800):
        capsule((lx, 846), (lx - 26, 1020), 3.0, COUNTER_LINE, alpha=0.5)


def draw_owl_body():
    # small body under the big head
    ellipse(362, 726, 238, 252, FEATHER_DARK)
    ellipse(362, 726, 238, 252, FEATHER, clip=(362, 700, 238, 252))
    ellipse(300, 660, 180, 210, FEATHER_LIGHT, alpha=0.35,
            clip=(362, 726, 238, 252))
    # belly scallops peeking at the sides of the apron
    for row, yy in enumerate((700, 762, 824, 884)):
        for xx in (168, 556):
            arc(xx, yy, 30, 22, 15, 165, 5, FEATHER_DEEP, alpha=0.5)

    # apron: straps, bib, skirt, pocket
    capsule((268, 588), (300, 700), 30, APRON_DARK)
    capsule((462, 588), (432, 700), 30, APRON_DARK)
    apron_pts = [(252, 648), (478, 648), (540, 905), (520, 962),
                 (210, 962), (192, 905)]
    polygon(apron_pts, APRON)
    polygon([(252, 648), (478, 648), (492, 760), (238, 760)],
            APRON_LIGHT, alpha=0.55)
    polygon([(430, 648), (478, 648), (540, 905), (520, 962), (462, 962)],
            APRON_DARK, alpha=0.45)
    capsule((252, 648), (478, 648), 12, APRON_DARK)
    # neck-strap V where the apron bib meets the chest feathers
    capsule((322, 646), (365, 692), 15, APRON_DARK)
    capsule((408, 646), (365, 692), 15, APRON_DARK)
    ellipse(365, 694, 12, 12, CAP_CREAM)
    # waist tie bow at the left
    ellipse(206, 800, 34, 20, APRON_DARK)
    ellipse(196, 842, 26, 17, APRON_DARK)
    ellipse(222, 820, 13, 13, APRON)
    # pocket with stitching and a tiny spoon
    rounded_rect(298, 796, 140, 112, 16, APRON_DARK)
    rounded_rect(310, 808, 116, 88, 12, APRON)
    for i in range(6):
        capsule((322 + i * 18, 820), (332 + i * 18, 820), 3.4,
                CAP_CREAM, alpha=0.85)
    capsule((398, 812), (416, 762), 8, STEEL)
    ellipse(420, 752, 13, 18, STEEL)
    ellipse(420, 752, 8, 12, STEEL_DARK)
    # a stray milk splodge on the apron (he is sleepy, after all)
    ellipse(282, 726, 15, 11, MILK, alpha=0.9)
    ellipse(300, 740, 8, 6, MILK, alpha=0.9)
    ellipse(266, 742, 6, 5, MILK, alpha=0.9)


def draw_owl_head():
    hx, hy, hrx, hry = 368, 392, 292, 272
    head_clip = (hx, hy, hrx, hry)

    # ear tufts: left one up and ruffled, right one flopped over
    polygon([(128, 300), (104, 150), (168, 214), (178, 118), (226, 208),
              (262, 150), (282, 262), (210, 330)], FEATHER_DARK)
    polygon([(150, 280), (138, 188), (186, 240), (200, 170), (238, 244)],
            FEATHER)
    polygon([(560, 238), (668, 196), (614, 268), (700, 268), (600, 330),
              (640, 380), (540, 372)], FEATHER_DARK)
    polygon([(566, 262), (640, 238), (592, 296), (652, 306), (566, 340)],
            FEATHER)

    # head mass + shading + warm rim light on the right
    ellipse(hx, hy, hrx, hry, FEATHER)
    ellipse(hx + 120, hy + 90, hrx, hry, FEATHER_DARK, alpha=0.55,
            clip=head_clip)
    ellipse(hx - 110, hy - 90, 210, 190, FEATHER_LIGHT, alpha=0.5,
            clip=head_clip)
    arc(hx, hy, hrx - 7, hry - 7, -58, 62, 13, C("#ffb877"), alpha=0.75)
    arc(hx, hy, hrx - 20, hry - 20, -46, 48, 7, C("#ffd2a0"), alpha=0.6)

    # ruffled feather fringe around the lower head
    for i in range(9):
        a = math.radians(28 + i * 15.5)
        fx = hx + (hrx - 26) * math.cos(a)
        fy = hy + (hry - 22) * math.sin(a)
        arc(fx, fy, 34, 26, 10, 170, 6, FEATHER_DEEP, alpha=0.45)
    for i in range(6):
        a = math.radians(196 + i * 14)
        fx = hx + (hrx - 30) * math.cos(a)
        fy = hy + (hry - 26) * math.sin(a)
        arc(fx, fy, 28, 20, 190, 350, 5, FEATHER_DEEP, alpha=0.35)

    # cream heart-shaped face disc
    ellipse(368, 414, 212, 204, FACE)
    ellipse(286, 330, 118, 104, FACE)
    ellipse(452, 330, 118, 104, FACE)
    ellipse(368, 470, 168, 150, FACE_SHADE, alpha=0.5,
            clip=(368, 414, 212, 204))
    # soft brown notch between the brow lobes + tan eye patches
    ellipse(272, 398, 84, 78, FACE_SHADE, alpha=0.55)
    ellipse(468, 398, 84, 78, FACE_SHADE, alpha=0.55)
    polygon([(368, 262), (398, 318), (368, 346), (338, 318)], FEATHER,
            alpha=0.85)
    for fx in (352, 368, 384):
        capsule((fx, 292), (368 + (fx - 368) * 0.4, 332), 5,
                FEATHER_DARK, alpha=0.55)
    # faint feather scallops on the face disc edges
    for fx, fy in ((196, 400), (206, 452), (540, 400), (530, 452),
                   (268, 566), (368, 584), (468, 566)):
        arc(fx, fy, 30, 22, 15, 165, 5, FACE_SHADE, alpha=0.8)

    # rosy cheeks
    ellipse(216, 492, 46, 30, CHEEK, alpha=0.65)
    ellipse(522, 492, 46, 30, CHEEK, alpha=0.65)
    ellipse(216, 488, 28, 18, CHEEK, alpha=0.5)
    ellipse(522, 488, 28, 18, CHEEK, alpha=0.5)

    # LEFT eye: fully closed, a sleepy crescent with lashes
    arc(272, 392, 56, 44, 18, 162, 13, INK)
    for lx, ly, ang in ((224, 414, 128), (272, 436, 96), (320, 414, 58)):
        a = math.radians(ang)
        capsule((lx, ly), (lx + 20 * math.cos(a), ly + 20 * math.sin(a)),
                8, INK)
    # heavy brow ridge above the closed eye
    arc(272, 372, 66, 50, 196, 338, 10, FEATHER_DARK, alpha=0.65)

    # RIGHT eye: half-open under a heavy droopy lid, gazing down at the mug
    ex, ey = 468, 398
    ellipse(ex, ey, 57, 62, C("#fff8ea"))
    ellipse(ex + 14, ey + 20, 34, 36, IRIS)          # iris low + right
    ellipse(ex + 16, ey + 24, 18, 20, INK)           # pupil
    ellipse(ex + 8, ey + 12, 7, 8, C("#ffffff"))     # catchlight
    ellipse(ex + 26, ey + 36, 3.6, 3.6, C("#ffffff"), alpha=0.9)
    # droopy lid: face-coloured slab with a curved lower edge
    lid = [(ex - 62, ey - 66), (ex + 62, ey - 66), (ex + 62, ey - 2)]
    for i in range(13):
        t = i / 12
        lid.append((ex + 62 - 124 * t, ey - 2 + 30 * math.sin(math.pi * t)))
    lid.append((ex - 62, ey - 2))
    polygon(lid, FACE)
    polygon([(ex - 62, ey - 20), (ex + 62, ey - 20), (ex + 62, ey - 2),
             (ex, ey + 28), (ex - 62, ey - 2)], FACE_SHADE, alpha=0.55)
    arc(ex, ey - 2, 62, 30, 4, 176, 11, INK)         # lid line
    for lx, ly, ang in ((ex - 52, ey + 16, 122), (ex, ey + 29, 92),
                        (ex + 52, ey + 16, 56)):
        a = math.radians(ang)
        capsule((lx, ly), (lx + 18 * math.cos(a), ly + 18 * math.sin(a)),
                7.5, INK)
    arc(ex, ey - 30, 70, 54, 200, 336, 10, FEATHER_DARK, alpha=0.65)

    # small orange beak, slightly open
    polygon([(332, 470), (406, 470), (369, 528)], BEAK)
    polygon([(332, 470), (369, 470), (369, 528)], BEAK_DARK, alpha=0.45)
    polygon([(346, 512), (392, 512), (369, 540)], BEAK_DARK)
    ellipse(369, 511, 15, 6, C("#7a3a12"))
    capsule((340, 476), (362, 506), 6, C("#ffc07a"), alpha=0.8)


def draw_nightcap():
    # striped cap: a tapering chain of bands drooping to the left,
    # with a fat pompom hanging by the owl's cheek
    path = [(588, 222), (500, 154), (398, 124), (296, 130), (206, 166),
            (140, 232), (104, 318), (98, 392)]
    # resample the path evenly
    samples = []
    for i in range(len(path) - 1):
        p, q = path[i], path[i + 1]
        seg = math.hypot(q[0] - p[0], q[1] - p[1])
        steps = max(2, int(seg / 14))
        for j in range(steps):
            t = j / steps
            samples.append((p[0] + (q[0] - p[0]) * t,
                            p[1] + (q[1] - p[1]) * t))
    samples.append(path[-1])
    total = len(samples)
    for i, (x, y) in enumerate(samples):
        t = i / max(1, total - 1)
        width = 152 - 92 * t
        band = int(i / 3.4) % 2
        col = CAP_TEAL if band == 0 else CAP_CREAM
        ellipse(x, y, width * 0.5, width * 0.5, col)
    # soft shading along the underside of the cap
    for i, (x, y) in enumerate(samples):
        t = i / max(1, total - 1)
        width = 152 - 92 * t
        ellipse(x + 4, y + width * 0.34, width * 0.40, width * 0.16,
                CAP_TEAL_DARK, alpha=0.16)
    # brim band hugging the forehead curve, low over the brow
    brim = bezier((262, 268), (364, 228), (482, 220), (580, 238), 30)
    polyline(brim, 44, CAP_CREAM)
    polyline([(x, y + 13) for x, y in brim], 15, CAP_TEAL, alpha=0.9)
    polyline([(x, y - 13) for x, y in brim], 9, C("#ffffff"), alpha=0.55)
    # pompom: cluster of cream puffs
    for px, py, pr in ((98, 418, 44), (66, 398, 30), (130, 400, 30),
                       (72, 440, 28), (126, 440, 28), (98, 454, 30)):
        ellipse(px, py, pr, pr, CAP_CREAM)
    ellipse(84, 408, 20, 16, C("#ffffff"), alpha=0.8)
    for px, py in ((76, 430), (116, 424), (98, 450)):
        arc(px, py, 14, 11, 20, 170, 4.5, FACE_SHADE)


def draw_wings():
    # left wing propping up the sleepy cheek
    polyline(bezier((196, 760), (110, 700), (118, 580), (196, 528), 30),
             104, FEATHER_DARK, width_end=72)
    polyline(bezier((206, 748), (140, 690), (146, 592), (208, 540), 30),
             76, FEATHER, width_end=54)
    for i in range(4):
        yy = 596 + i * 42
        arc(168, yy, 34, 24, 96, 262, 6, FEATHER_DEEP, alpha=0.55)
    # wing-tip feathers splayed on the cheek
    for fx, fy in ((196, 528), (228, 512), (256, 522)):
        capsule((196, 548), (fx, fy), 26, FEATHER)
    ellipse(214, 540, 40, 30, FEATHER_LIGHT, alpha=0.5)

    # right wing reaching up to grip the pitcher handle
    polyline(bezier((540, 700), (660, 640), (760, 520), (838, 428), 34),
             96, FEATHER_DARK, width_end=58)
    polyline(bezier((548, 684), (662, 622), (754, 512), (830, 424), 34),
             70, FEATHER, width_end=44)
    for i in range(4):
        t = i / 3
        fx = 640 + 150 * t
        fy = 606 - 128 * t
        arc(fx, fy, 30, 21, 30, 196, 5.5, FEATHER_DEEP, alpha=0.5)
    polyline(bezier((586, 656), (690, 596), (782, 496), (840, 430), 26),
             9, C("#ffb877"), alpha=0.5)


def draw_mug():
    cx, top_y, rx, ry = 688, 692, 248, 104
    bot_y = 952
    # contact shadow on the counter
    radial_glow(cx, 958, 300, 52, C("#000000"), 0.55)
    # handle (right side, behind the body edge)
    arc(922, 818, 86, 104, -78, 78, 44, MUG_DARK)
    arc(922, 818, 86, 104, -78, 78, 30, MUG_RED)
    arc(922, 818, 86, 104, -60, 10, 10, MUG_LIGHT, alpha=0.8)
    # body: tapered sides curving into a rounded base
    body = [(cx - rx, top_y), (cx + rx, top_y), (cx + rx - 26, bot_y - 46)]
    for i in range(13):
        a = math.radians(0 + 180.0 * i / 12)
        body.append((cx + (rx - 26) * math.cos(a),
                     bot_y - 46 + 46 * math.sin(a)))
    body.append((cx - rx + 26, bot_y - 46))
    polygon(body, MUG_RED)
    # shading: dark right flank, warm highlight left, rim light right edge
    polygon([(cx + 96, top_y), (cx + rx, top_y), (cx + rx - 26, bot_y - 46),
             (cx + 120, bot_y - 8)], MUG_DARK, alpha=0.55)
    ellipse(cx - 150, 812, 66, 128, MUG_LIGHT, alpha=0.55,
            clip=(cx, 826, rx - 8, 150))
    capsule((cx - 196, 748), (cx - 182, 884), 26, C("#e0685e"), alpha=0.6)
    arc(cx, 826, rx - 12, 140, -52, 44, 9, C("#ff9d7a"), alpha=0.7)
    # cream band near the base
    polygon([(cx - rx + 34, 896), (cx + rx - 34, 896),
             (cx + rx - 44, 922), (cx - rx + 44, 922)],
            CREAM_RIM, alpha=0.9)
    # soft shadow pooling in front of the mug base
    radial_glow(cx, 958, 260, 34, C("#000000"), 0.4)

    # rim + latte surface
    ellipse(cx, top_y, rx, ry, CREAM_RIM)
    ellipse(cx, top_y, rx - 14, ry - 12, C("#e8d9b8"))
    latte_clip = (cx, top_y, rx - 30, ry - 24)
    ellipse(cx, top_y, rx - 30, ry - 24, LATTE)
    ellipse(cx - 70, top_y - 22, 170, 58, LATTE_DARK, alpha=0.55,
            clip=latte_clip)
    ellipse(cx + 96, top_y + 30, 150, 52, CREMA, alpha=0.5, clip=latte_clip)
    # crema swirls
    arc(cx - 128, top_y + 34, 62, 22, 8, 300, 9, CREMA, alpha=0.75,
        clip=latte_clip)
    arc(cx + 138, top_y - 36, 54, 19, 160, 470, 8, CREMA, alpha=0.7,
        clip=latte_clip)
    arc(cx + 30, top_y + 52, 84, 26, 20, 250, 8, LATTE_DARK, alpha=0.6,
        clip=latte_clip)
    # rim highlight
    arc(cx, top_y, rx - 6, ry - 6, 118, 236, 9, C("#ffffff"), alpha=0.85)

    # ---- the hilariously crooked heart (the payoff) ----
    heart = heart_points(cx - 4, top_y + 2, 306, 330, 24, squash=0.56,
                         big_side=1.16)
    shadow = [(x + 7, y + 9) for x, y in heart]
    polygon(shadow, LATTE_DARK, alpha=0.65, clip=latte_clip)
    polygon(heart, HEART, clip=latte_clip)
    # soft inner shading so the cream reads as foam, not a sticker
    inner = heart_points(cx + 10, top_y + 14, 228, 246, 24, squash=0.56,
                         big_side=1.16)
    polygon(inner, C("#f7e3c2"), alpha=0.38, clip=latte_clip)
    # stray blob escaping toward the rim, with a wobbly trail
    polyline(bezier((cx + 128, top_y + 52), (cx + 168, top_y + 66),
                    (cx + 188, top_y + 44), (cx + 206, top_y + 58), 20),
             17, HEART, width_end=11)
    ellipse(cx + 214, top_y + 60, 26, 15, HEART)
    ellipse(cx + 188, top_y + 30, 11, 7, HEART, alpha=0.95)
    # milk impact ripple where the stream lands
    arc(cx - 66, top_y - 6, 40, 15, 0, 360, 6, HEART, alpha=0.85,
        clip=latte_clip)
    arc(cx - 66, top_y - 6, 62, 23, 0, 360, 5, HEART, alpha=0.5,
        clip=latte_clip)


def draw_pitcher_and_stream():
    # steel pitcher tipped toward the mug, spout low-left
    pcx, pcy = 812, 348
    ang = math.radians(-38)
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(x, y):
        return (pcx + x * ca - y * sa, pcy + x * sa + y * ca)

    # handle arc on the upper-right of the pitcher
    handle = [rot(86 + 62 * math.cos(math.radians(a)),
                  -6 + 74 * math.sin(math.radians(a)))
              for a in range(-96, 97, 8)]
    polyline(handle, 21, STEEL_DEEP)
    polyline(handle, 13, STEEL_DARK)

    # body: flared jug profile in local space
    body_local = [(-118, -64), (-58, -84), (62, -84), (96, -40),
                  (88, 74), (52, 116), (-52, 116), (-92, 66), (-104, -18)]
    polygon([rot(x, y) for x, y in body_local], STEEL)
    shade_local = [(30, -84), (62, -84), (96, -40), (88, 74), (52, 116),
                   (6, 116)]
    polygon([rot(x, y) for x, y in shade_local], STEEL_DARK, alpha=0.75)
    hi_local = [(-84, -52), (-52, -66), (-40, 96), (-72, 84)]
    polygon([rot(x, y) for x, y in hi_local], C("#e8f0f4"), alpha=0.85)
    base_local = [(-52, 116), (52, 116), (44, 96), (-44, 96)]
    polygon([rot(x, y) for x, y in base_local], STEEL_DEEP, alpha=0.8)
    # spout beak pointing down-left
    polygon([rot(-104, -18), rot(-152, 6), rot(-96, 34)], STEEL)
    polygon([rot(-104, -18), rot(-152, 6), rot(-110, 14)], STEEL_DARK,
            alpha=0.7)
    # open top: rim ellipse + milk surface inside
    rim_c = rot(2, -84)
    rim_pts = []
    for i in range(37):
        a = 2 * math.pi * i / 36
        rim_pts.append(rot(2 + 66 * math.cos(a), -84 + 20 * math.sin(a)))
    polygon(rim_pts, STEEL_DEEP)
    milk_pts = []
    for i in range(37):
        a = 2 * math.pi * i / 36
        milk_pts.append(rot(2 + 56 * math.cos(a), -84 + 15 * math.sin(a)))
    polygon(milk_pts, MILK)
    arc(rim_c[0], rim_c[1], 60, 30, 150, 320, 7, C("#ffffff"), alpha=0.7)

    # measurement ticks + spout lip highlight on the steel
    for tx, ty in ((38, 6), (44, 40), (48, 74)):
        a, b = rot(tx, ty), rot(tx + 26, ty)
        capsule(a, b, 6, STEEL_DEEP, alpha=0.75)
    lip_a, lip_b = rot(-150, 4), rot(-118, 26)
    capsule(lip_a, lip_b, 8, C("#eef4f8"), alpha=0.9)

    # wingtip feathers gripping the handle
    for fx, fy in ((866, 404), (892, 428), (884, 458)):
        capsule((838, 436), (fx, fy), 27, FEATHER)
    ellipse(850, 440, 34, 28, FEATHER_LIGHT, alpha=0.55)
    for fx, fy in ((866, 404), (892, 428)):
        capsule((850, 432), (fx, fy), 9, FEATHER_DEEP, alpha=0.6)

    # wobbly S-curve milk stream from spout to latte
    spout = rot(-148, 8)
    stream = bezier(spout, (spout[0] - 58, spout[1] + 130),
                    (700, 540), (622, 682), 44)
    polyline(stream, 23, C("#e8d9b8"), alpha=0.85)
    polyline(stream, 15, MILK, width_end=10)
    polyline([(x - 4, y) for x, y in stream], 5, C("#ffffff"), alpha=0.9)
    # stray sleepy droplets beside the stream
    for dx, dy, dr in ((612, 470, 7), (648, 566, 6), (596, 606, 5),
                       (664, 640, 5)):
        ellipse(dx, dy, dr, dr * 1.35, MILK, alpha=0.95)
    # splash crown at impact
    for sx, sy in ((602, 670), (646, 658), (666, 670)):
        ellipse(sx, sy, 7, 10, MILK)
    ellipse(622, 684, 28, 10, MILK)


def draw_steam():
    # translucent steam wisps rising off the mug's left rim, curling
    # into a small crescent against the dark background (kept clear
    # of the owl's face so it never reads as bubbles)
    radial_glow(516, 566, 96, 130, STEAM, 0.10)
    wisp = bezier((512, 648), (468, 606), (526, 572), (492, 522), 34)
    polyline(wisp, 16, STEAM, alpha=0.27)
    polyline(wisp, 8, STEAM, alpha=0.27)
    wisp2 = bezier((576, 640), (548, 600), (592, 566), (566, 524), 30)
    polyline(wisp2, 12, STEAM, alpha=0.21)
    # faint crescent-moon steam curl in the dark gap beside the stream
    crescent(668, 498, 40, 22, -12, STEAM, alpha=0.20)
    # open crescent curl at the top of the main wisp
    pts = []
    for i in range(30):
        t = i / 29
        a = math.radians(118 - 268 * t)
        r = 40 - 17 * t
        pts.append((500 + r * math.cos(a), 486 + r * 0.9 * math.sin(a)))
    polyline(pts, 15, STEAM, alpha=0.32, width_end=8)


def draw_finish():
    # gentle vignette
    for cx, cy in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
        radial_glow(cx, cy, 520, 520, C("#07041a"), 0.30)
    # a few foreground bokeh sparks
    for bx, by, br in ((70, 250, 13), (962, 210, 11), (120, 920, 15)):
        ellipse(bx, by, br, br, BULB, alpha=0.14)
        ellipse(bx, by, br * 0.55, br * 0.55, BULB_CORE, alpha=0.16)


def render():
    draw_background()
    draw_owl_body()
    draw_owl_head()
    draw_nightcap()
    draw_wings()
    draw_mug()
    draw_pitcher_and_stream()
    draw_steam()
    draw_finish()


# --------------------------------------------------------------------------
# PNG output
# --------------------------------------------------------------------------
def downsample():
    """Box-downsample the 2048 render to 1024 RGB rows."""
    rows = []
    buf = _buf
    stride = W * 3
    for y in range(OUT):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        row = bytearray(OUT * 3)
        for x in range(OUT):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            o = x * 3
            row[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            row[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            row[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    raw = bytearray()
    for row in rows:
        raw.append(0)
        raw += row

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    render()
    data = png_bytes(downsample())

    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if not (os.path.isdir(out_dir) and os.access(out_dir, os.W_OK)):
        # Local preview fallback only; in the grader MAKEFUN_OUTPUT_DIR
        # (or /output) exists and is writable, and the repo may be
        # read-only, so never write beside __file__ there.
        if os.environ.get("MAKEFUN_OUTPUT_DIR"):
            os.makedirs(out_dir, exist_ok=True)
        else:
            out_dir = os.path.join(os.getcwd(), "output")
            os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o644)
    print(path)


if __name__ == "__main__":
    main()
