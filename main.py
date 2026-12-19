#!/usr/bin/env python3
"""The Mug Is Bigger Than the Barista.

A tiny sleepy owl barista, standing on a stool in a cozy morning cafe,
pours steamed milk into a giant mug and produces a hilariously crooked
latte-art heart: one lobe small and pointy, the other huge and round,
the tip bent sideways like a hook, with a stray blob escaping over the rim.

Pure Python standard library only (math, os, struct, zlib).  The picture is
drawn with a hand-rolled rasterizer at 2048x2048 (2x supersampling), box
downsampled to 1024x1024, and written with a hand-written PNG encoder.
Fully deterministic: no randomness anywhere.
"""

import math
import os
import struct
import zlib

# --------------------------------------------------------------------------
# Canvas geometry.  All drawing code works in a 1024x1024 "picture space";
# the rasterizer scales coordinates by SS into the supersampled buffer.
# --------------------------------------------------------------------------

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersample factor
W = SIZE * SS        # internal buffer width
H = SIZE * SS        # internal buffer height


def C(hex_color):
    """Turn '#rrggbb' into an (r, g, b) tuple of ints."""
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    """Linear blend between two RGB tuples."""
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


# Warm storybook palette.
INK = C("#5b3a29")          # soft dark-brown outline
CREAM = C("#fff3dd")
FOAM = C("#fff8ec")
WALL_TOP = C("#f9e7c8")
WALL_BOT = C("#f3c493")
WOOD = C("#a9743f")
WOOD_DARK = C("#8a5a2e")
WOOD_LIGHT = C("#c08b4e")
TEAL = C("#17655c")
TEAL_DARK = C("#0f4a44")
TEAL_LIGHT = C("#2b8577")
LATTE = C("#8a5a34")
LATTE_LIGHT = C("#a6703e")
CREMA = C("#c99a5e")
OWL_BROWN = C("#9a6a3e")
OWL_DARK = C("#7c5230")
OWL_LIGHT = C("#b98a54")
FACE = C("#f7e3c2")
SAGE = C("#8fae7c")
SAGE_DARK = C("#74925f")
PINK = C("#f2a7a0")
ORANGE = C("#e8862e")
AMBER = C("#d98a1f")
STEEL = C("#c9d2d6")
STEEL_DARK = C("#93a5ab")
WHITE = C("#ffffff")


class Canvas:
    """A tiny RGB rasterizer with alpha blending and optional clipping.

    The clip, when set, is a callable taking an internal y coordinate and
    returning the allowed (x0, x1) internal x interval for that row, or
    None for an empty row.  That is enough to clip to arched windows,
    tapered mug bodies and latte ellipses.
    """

    def __init__(self):
        self.buf = bytearray(W * H * 3)
        self.clip = None
        self._blend_tables = {}

    def _tables_for(self, color, alpha):
        """Per-channel lookup tables for one (colour, alpha) blend.

        Blending a flat colour at a fixed alpha is a pure function of the
        destination byte, so a 256-entry table per channel lets bytes
        translation do the work in C instead of a Python per-pixel loop.
        """
        key = (color, round(alpha, 3))
        tables = self._blend_tables.get(key)
        if tables is None:
            ia = 1.0 - alpha
            tables = tuple(
                bytes(int(c * alpha + v * ia) for v in range(256))
                for c in color)
            self._blend_tables[key] = tables
        return tables

    # -- lowest level ------------------------------------------------------

    def hspan(self, y, x0, x1, color, alpha=1.0):
        """Fill internal row y from x0 to x1 inclusive."""
        if y < 0 or y >= H:
            return
        if x0 > x1:
            x0, x1 = x1, x0
        if self.clip is not None:
            allowed = self.clip(y)
            if allowed is None:
                return
            x0 = max(x0, allowed[0])
            x1 = min(x1, allowed[1])
        x0 = max(x0, 0)
        x1 = min(x1, W - 1)
        if x0 > x1:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 0.999:
            self.buf[base:base + n * 3] = bytes(color) * n
            return
        if alpha <= 0.0:
            return
        tr, tg, tb = self._tables_for(color, alpha)
        seg = self.buf[base:base + n * 3]
        seg[0::3] = seg[0::3].translate(tr)
        seg[1::3] = seg[1::3].translate(tg)
        seg[2::3] = seg[2::3].translate(tb)
        self.buf[base:base + n * 3] = seg

    def set_clip(self, fn):
        self.clip = fn

    def clear_clip(self):
        self.clip = None

    # -- basic shapes (picture-space coordinates) --------------------------

    def gradient(self, top, bottom):
        """Full-canvas vertical gradient, one flat colour per row."""
        for y in range(H):
            t = y / (H - 1)
            self.hspan(y, 0, W - 1, mix(top, bottom, t))

    def rect(self, x, y, w, h, color, alpha=1.0):
        x0, x1 = int(x * SS), int((x + w) * SS) - 1
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.hspan(yy, x0, x1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        if rot:
            pts = ellipse_points(cx, cy, rx, ry, rot)
            self.polygon(pts, color, alpha)
            return
        cx_i, cy_i = cx * SS, cy * SS
        rx_i, ry_i = rx * SS, ry * SS
        y0 = int(math.floor(cy_i - ry_i))
        y1 = int(math.ceil(cy_i + ry_i))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy_i) / ry_i
            if abs(dy) >= 1.0:
                continue
            dx = rx_i * math.sqrt(1.0 - dy * dy)
            self.hspan(y, int(math.floor(cx_i - dx)),
                       int(math.ceil(cx_i + dx)), color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, points, color, alpha=1.0):
        """Scanline polygon fill (even-odd), points in picture space."""
        pts = [(x * SS, y * SS) for (x, y) in points]
        ys = [p[1] for p in pts]
        y0 = max(int(math.floor(min(ys))), 0)
        y1 = min(int(math.ceil(max(ys))), H - 1)
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    t = (yc - yy1) / (yy2 - yy1)
                    nodes.append(x1 + t * (x2 - x1))
            if len(nodes) < 2:
                continue
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.hspan(y, int(math.floor(nodes[i])),
                           int(math.ceil(nodes[i + 1])), color, alpha)

    def capsule(self, p1, p2, r, color, alpha=1.0):
        """A thick line segment with round caps."""
        x1, y1 = p1
        x2, y2 = p2
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 0.001:
            self.circle(x1, y1, r, color, alpha)
            return
        nx, ny = -dy / length * r, dx / length * r
        self.polygon(
            [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
            color, alpha)
        self.circle(x1, y1, r, color, alpha)
        self.circle(x2, y2, r, color, alpha)

    def polyline(self, points, r, color, alpha=1.0, closed=False):
        pts = list(points)
        if closed and pts:
            pts = pts + [pts[0]]
        for i in range(len(pts) - 1):
            self.capsule(pts[i], pts[i + 1], r, color, alpha)
        if len(pts) == 1:
            self.circle(pts[0][0], pts[0][1], r, color, alpha)

    def tapered_polyline(self, points, r0, r1, color, alpha=1.0):
        """Polyline whose radius eases from r0 to r1 along its length."""
        n = max(len(points) - 1, 1)
        for i in range(len(points) - 1):
            t = i / n
            r = r0 + (r1 - r0) * t
            self.capsule(points[i], points[i + 1], r, color, alpha)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, r, color, alpha=1.0):
        """Elliptical arc stroke.  Angles: 0 = right, 90 = bottom."""
        sweep = end_deg - start_deg
        steps = max(int(abs(sweep) / 4), 2)
        pts = []
        for i in range(steps + 1):
            a = math.radians(start_deg + sweep * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, r, color, alpha)

    def ring(self, cx, cy, rx, ry, r, color, alpha=1.0):
        self.arc(cx, cy, rx, ry, 0, 360, r, color, alpha)

    def rounded_rect(self, x, y, w, h, rad, color, alpha=1.0):
        rad = min(rad, w / 2.0, h / 2.0)
        pts = []
        corners = [
            (x + w - rad, y + rad, -90, 0),
            (x + w - rad, y + h - rad, 0, 90),
            (x + rad, y + h - rad, 90, 180),
            (x + rad, y + rad, 180, 270),
        ]
        for (ccx, ccy, a0, a1) in corners:
            for i in range(7):
                a = math.radians(a0 + (a1 - a0) * i / 6)
                pts.append((ccx + rad * math.cos(a),
                            ccy + rad * math.sin(a)))
        self.polygon(pts, color, alpha)

    def soft_shadow(self, cx, cy, rx, ry, strength=0.20):
        """Concentric translucent ellipses make a soft oval shadow."""
        for i in range(6, 0, -1):
            t = i / 6.0
            self.ellipse(cx, cy, rx * t, ry * t, C("#6e4525"),
                          alpha=strength / 6.0)

    def glow(self, cx, cy, r, color, strength=0.16):
        for i in range(8, 0, -1):
            t = i / 8.0
            self.circle(cx, cy, r * t, color, alpha=strength / 8.0)


# --------------------------------------------------------------------------
# Curve helpers
# --------------------------------------------------------------------------

def ellipse_points(cx, cy, rx, ry, rot_deg=0.0, n=72):
    rot = math.radians(rot_deg)
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(n):
        a = 2.0 * math.pi * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * cos_r - y * sin_r,
                    cy + x * sin_r + y * cos_r))
    return pts


def rotate_point(p, center, rot_deg):
    a = math.radians(rot_deg)
    cos_a, sin_a = math.cos(a), math.sin(a)
    x, y = p[0] - center[0], p[1] - center[1]
    return (center[0] + x * cos_a - y * sin_a,
            center[1] + x * sin_a + y * cos_a)


def smooth_curve(points, samples=10):
    """Catmull-Rom spline through the given control points."""
    if len(points) < 3:
        return list(points)
    ext = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(len(ext) - 3):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            out.append((
                0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3),
                0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3),
            ))
    out.append(points[-1])
    return out


def heart_points(cx, cy, width, rot_deg=0.0, squash=1.0, crooked=False,
                 post_squash=1.0):
    """Parametric heart curve as a polygon.

    With crooked=True the heart goes hilariously wrong in a deliberate way:
    the left lobe shrinks and turns pointy, the right lobe balloons round,
    and the bottom tip bends sideways like a hook.  post_squash flattens
    the rotated heart vertically, the way latte art flattens on the surface
    of a drink seen at an angle.
    """
    scale = width / 32.0
    rot = math.radians(rot_deg)
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(120):
        t = 2.0 * math.pi * i / 120
        x = 16.0 * math.sin(t) ** 3
        y = (13.0 * math.cos(t) - 5.0 * math.cos(2 * t)
             - 2.0 * math.cos(3 * t) - math.cos(4 * t))
        px, py = x, -y            # screen space: lobes up, tip down
        if crooked:
            if px < 0:
                px *= 0.58        # small left lobe...
                if py < 0:
                    py *= 0.72    # ...and lower, so it reads pointy
            else:
                px *= 1.30        # huge right lobe...
                if py < 0:
                    py *= 1.22    # ...and taller and rounder
            px -= 5.0             # re-centre the lopsided shape
        py -= 2.5                 # centre the -12..17 vertical range
        py *= squash
        if crooked and py > 3.0:
            # Bend the tip sideways, more the further down it goes.
            px += 0.045 * (py - 3.0) ** 2
        rx = px * cos_r - py * sin_r
        ry = (px * sin_r + py * cos_r) * post_squash
        pts.append((cx + rx * scale, cy + ry * scale))
    return pts


def arch_points(cx, top_cy, rx, ry, bottom):
    """Outline of an arched window: semicircular top, straight sides."""
    pts = [(cx - rx, bottom), (cx - rx, top_cy)]
    for i in range(25):
        a = math.radians(180 + 180 * i / 24)
        pts.append((cx + rx * math.cos(a), top_cy + ry * math.sin(a)))
    pts.append((cx + rx, bottom))
    return pts


def arch_clip(cx, top_cy, rx, ry, bottom):
    """Row-clip callable matching an arch shape (internal coordinates)."""
    def clip(y):
        yp = y / SS
        if yp > bottom:
            return None
        if yp >= top_cy:
            half = rx
        else:
            dy = (top_cy - yp) / ry
            if dy >= 1.0:
                return None
            half = rx * math.sqrt(1.0 - dy * dy)
        return (int((cx - half) * SS), int((cx + half) * SS))
    return clip


def ellipse_clip(cx, cy, rx, ry):
    def clip(y):
        yp = y / SS
        dy = (yp - cy) / ry
        if abs(dy) >= 1.0:
            return None
        half = rx * math.sqrt(1.0 - dy * dy)
        return (int((cx - half) * SS), int((cx + half) * SS))
    return clip


# --------------------------------------------------------------------------
# Background: wall, window, shelf, lamp, counter
# --------------------------------------------------------------------------

def draw_window(cv):
    cx, top_cy, bottom = 205, 195, 395
    # Outer frame, then the sunrise clipped inside the inner arch.
    cv.polygon(arch_points(cx, top_cy, 132, 122, bottom), WOOD_DARK)
    cv.set_clip(arch_clip(cx, top_cy, 116, 106, bottom - 12))
    sky_top, sky_bot = C("#fdeecb"), C("#f9c784")
    for i in range(28):
        y = 80 + i * 11
        cv.rect(cx - 120, y, 240, 12, mix(sky_top, sky_bot, i / 27.0))
    cv.glow(160, 300, 95, C("#ffd98a"), strength=0.35)
    cv.circle(160, 305, 42, C("#ffdf9e"))          # low sun disc
    cv.circle(160, 305, 34, C("#ffe9b8"))
    # Soft hill silhouettes.
    cv.ellipse(120, 405, 150, 62, C("#d9a06b"))
    cv.ellipse(300, 415, 160, 72, C("#c98d55"))
    cv.ellipse(205, 432, 190, 58, C("#b57a44"))
    # Two tiny distant birds, just curved strokes.
    cv.arc(255, 165, 13, 8, 200, 335, 2.4, C("#a97a4c"))
    cv.arc(292, 140, 10, 6, 200, 335, 2.2, C("#a97a4c"))
    cv.clear_clip()
    # Mullions and frame stroke.
    cv.capsule((cx, 95), (cx, bottom - 12), 4.5, WOOD_DARK)
    cv.capsule((cx - 116, 262), (cx + 116, 262), 4.5, WOOD_DARK)
    cv.polyline(arch_points(cx, top_cy, 124, 114, bottom - 6), 6, INK,
                alpha=0.55)
    cv.rounded_rect(cx - 148, bottom - 4, 296, 20, 8, WOOD)
    cv.rounded_rect(cx - 148, bottom - 4, 296, 7, 3, WOOD_LIGHT)


def draw_shelf(cv):
    # A simple wall shelf with three small cups in muted tones.
    cv.soft_shadow(560, 238, 125, 12, strength=0.10)
    cups = [(488, C("#a8bfa5")), (560, C("#d29a7e")), (632, C("#93a9bb"))]
    for (x, col) in cups:
        cv.arc(x + 24, 188, 13, 12, -75, 75, 4.5, col)      # handle
        cv.polygon([(x - 24, 168), (x + 24, 168),
                    (x + 19, 208), (x - 19, 208)], col)
        cv.ellipse(x, 168, 24, 6, mix(col, WHITE, 0.35))
        cv.capsule((x - 20, 214), (x + 20, 214), 3, mix(col, INK, 0.25))
    cv.rounded_rect(438, 216, 244, 14, 6, WOOD)
    cv.rounded_rect(438, 216, 244, 5, 2, WOOD_LIGHT)
    cv.polygon([(462, 230), (482, 230), (462, 252)], WOOD_DARK)
    cv.polygon([(658, 230), (638, 230), (658, 252)], WOOD_DARK)


def draw_lamp(cv):
    x = 852
    cv.glow(x, 205, 190, C("#ffce7a"), strength=0.30)
    # Gentle cone of light falling toward the mug.
    cv.polygon([(x - 62, 168), (x + 62, 168), (x + 150, 560),
                (x - 150, 560)], C("#ffd98a"), alpha=0.07)
    cv.capsule((x, 0), (x, 98), 4, INK, alpha=0.8)
    cv.polygon([(x - 34, 96), (x + 34, 96), (x + 78, 168),
                (x - 78, 168)], C("#c96f4a"))
    cv.polygon([(x - 34, 96), (x + 34, 96), (x + 52, 168),
                (x + 20, 168)], C("#b55f3c"))
    cv.ellipse(x, 168, 78, 13, C("#e08a5c"))
    cv.circle(x, 182, 21, C("#ffe6ae"))
    cv.circle(x, 182, 13, C("#fff3cf"))


def draw_counter(cv):
    top = 738
    cv.rect(0, top, SIZE, SIZE - top, WOOD)
    # Top surface band, lighter, with a bright front edge.
    cv.rect(0, top, SIZE, 34, WOOD_LIGHT)
    cv.rect(0, top, SIZE, 6, C("#d8a868"))
    cv.rect(0, top + 34, SIZE, 5, WOOD_DARK, alpha=0.65)
    # Plank seams and a few grain strokes.
    for y in (828, 898, 968):
        cv.rect(0, y, SIZE, 4, WOOD_DARK, alpha=0.45)
    for x in (170, 420, 700, 920):
        cv.rect(x, top + 40, 4, SIZE - top - 40, WOOD_DARK, alpha=0.30)
    grain = [(60, 800, 150), (480, 862, 90), (120, 935, 110),
             (820, 800, 80), (300, 995, 130)]
    for (x, y, ln) in grain:
        cv.capsule((x, y), (x + ln, y), 2.2, WOOD_DARK, alpha=0.35)
    cv.rect(0, SIZE - 16, SIZE, 16, WOOD_DARK, alpha=0.55)


# --------------------------------------------------------------------------
# The giant mug and its crooked heart
# --------------------------------------------------------------------------

MUG_CX, MUG_CY, MUG_RX, MUG_RY = 650, 690, 305, 98
MUG_BOTTOM = 925


def mug_halfwidth(y):
    """Half width of the tapered mug body at height y."""
    t = max(0.0, min(1.0, (y - MUG_CY) / (MUG_BOTTOM - MUG_CY)))
    return MUG_RX - 52 * t ** 1.4


def mug_body_points(inset=0):
    pts = []
    for i in range(21):                       # left side, top to bottom
        y = MUG_CY + (MUG_BOTTOM - 26 - MUG_CY) * i / 20
        pts.append((MUG_CX - mug_halfwidth(y) + inset, y))
    for i in range(1, 20):                    # rounded bottom
        a = math.radians(180 - 180 * i / 20)
        pts.append((MUG_CX + (mug_halfwidth(MUG_BOTTOM - 26) - inset)
                    * math.cos(a),
                    MUG_BOTTOM - 26 + 26 * math.sin(a)))
    for i in range(20, -1, -1):               # right side, bottom to top
        y = MUG_CY + (MUG_BOTTOM - 26 - MUG_CY) * i / 20
        pts.append((MUG_CX + mug_halfwidth(y) - inset, y))
    return pts


def draw_mug(cv):
    # Saucer and its shadow first.
    cv.soft_shadow(MUG_CX + 6, 952, 335, 40, strength=0.30)
    cv.ellipse(MUG_CX, 940, 322, 44, CREAM)
    cv.ellipse(MUG_CX, 936, 322, 44, C("#f3dfba"))
    cv.ring(MUG_CX, 936, 268, 33, 4, mix(TEAL, CREAM, 0.35))
    cv.ellipse(MUG_CX, 934, 240, 27, C("#e8cf9f"))

    # Big handle on the right, behind the body, with a clear hole in it.
    cv.arc(930, 768, 58, 118, -68, 72, 27, TEAL_DARK)
    cv.arc(930, 768, 58, 118, -68, 72, 20, TEAL)
    cv.arc(924, 760, 52, 108, -55, 30, 5, TEAL_LIGHT)

    # Body with a darker outline peeking out behind it.
    body = mug_body_points()
    cv.polygon([(x + (7 if x > MUG_CX else -7), y + 4) for (x, y) in body],
               TEAL_DARK)
    cv.polygon(body, TEAL)

    # Shading clipped to the body: shadow side, highlight stripe, base band.
    def body_clip(y):
        yp = y / SS
        if yp < MUG_CY or yp > MUG_BOTTOM:
            return None
        half = mug_halfwidth(min(yp, MUG_BOTTOM - 26))
        return (int((MUG_CX - half) * SS), int((MUG_CX + half) * SS))
    cv.set_clip(body_clip)
    cv.polygon([(MUG_CX + 150, MUG_CY), (MUG_CX + MUG_RX, MUG_CY),
                (MUG_CX + MUG_RX, MUG_BOTTOM), (MUG_CX + 205, MUG_BOTTOM)],
               TEAL_DARK, alpha=0.45)
    cv.capsule((MUG_CX - 205, MUG_CY + 95), (MUG_CX - 185, MUG_BOTTOM - 70),
               15, WHITE, alpha=0.10)
    cv.capsule((MUG_CX - 245, MUG_CY + 110), (MUG_CX - 228, MUG_BOTTOM - 95),
               6, WHITE, alpha=0.13)
    cv.rect(MUG_CX - MUG_RX, MUG_BOTTOM - 42, MUG_RX * 2, 16,
            CREAM, alpha=0.85)
    cv.clear_clip()
    # Outline along sides and bottom (not across the rim).  Opaque, not
    # translucent: overlapping translucent capsules would bead into dots.
    cv.polyline(body, 4, TEAL_DARK)

    # Cream rim, then the latte surface inside it.
    cv.ellipse(MUG_CX, MUG_CY, MUG_RX, MUG_RY, CREAM)
    cv.ring(MUG_CX, MUG_CY, MUG_RX - 3, MUG_RY - 3, 3.5,
            mix(INK, CREAM, 0.45))
    cv.ellipse(MUG_CX, MUG_CY, MUG_RX - 26, MUG_RY - 15, LATTE)
    cv.set_clip(ellipse_clip(MUG_CX, MUG_CY, MUG_RX - 26, MUG_RY - 15))
    cv.ellipse(MUG_CX - 40, MUG_CY - 12, 215, 58, LATTE_LIGHT, alpha=0.65)
    cv.ring(MUG_CX, MUG_CY, 248, 68, 6, mix(LATTE, CREMA, 0.55))
    cv.ring(MUG_CX, MUG_CY, 205, 54, 4.5, mix(LATTE, CREMA, 0.40))
    cv.ring(MUG_CX + 18, MUG_CY + 4, 150, 38, 3.5, C("#7a4c28"))
    draw_heart(cv)
    cv.clear_clip()

    # Cream band across the front of the rim, over the body top.
    cv.arc(MUG_CX, MUG_CY, MUG_RX - 8, MUG_RY - 6, 12, 168, 15, CREAM)
    cv.arc(MUG_CX, MUG_CY, MUG_RX - 8, MUG_RY - 6, 12, 168, 3,
           C("#e3c491"), alpha=0.8)

    # A drip escaping over the front edge, and one stray blob on the rim.
    cv.capsule((812, 762), (818, 838), 15, INK, alpha=0.18)
    cv.capsule((812, 760), (818, 840), 12, FOAM)
    cv.circle(819, 846, 14, FOAM)
    cv.ellipse(862, 624, 36, 16, FOAM, rot=-24)
    cv.circle(824, 634, 10, FOAM)
    cv.circle(796, 642, 6, FOAM)


def draw_heart(cv):
    """The comedic payoff: unmistakably a heart, hilariously crooked."""
    # Soft foam edge: a slightly larger, translucent copy underneath.
    cv.polygon(heart_points(MUG_CX, MUG_CY + 3, 366, rot_deg=-18,
                            crooked=True, post_squash=0.58),
               FOAM, alpha=0.45)
    # Main cream heart, rotated, lopsided, hook-tipped.  The rotation is
    # kept modest so the two lobes and the point stay unmistakable even
    # after the surface-perspective squash.
    cv.polygon(heart_points(MUG_CX, MUG_CY, 350, rot_deg=-18,
                            crooked=True, post_squash=0.58), FOAM)
    # Gentle inner shading so it feels like foam, not a sticker.
    cv.polygon(heart_points(MUG_CX + 18, MUG_CY + 8, 246, rot_deg=-18,
                            crooked=True, post_squash=0.58),
               C("#f3dfba"), alpha=0.35)
    cv.polygon(heart_points(MUG_CX - 10, MUG_CY - 5, 196, rot_deg=-18,
                            crooked=True, post_squash=0.58),
               WHITE, alpha=0.35)
    # A few loose foam dots trailing toward the rim.
    for (x, y, r) in [(470, 724, 9), (500, 738, 6), (838, 700, 8),
                      (812, 716, 5), (610, 612, 6)]:
        cv.circle(x, y, r, FOAM, alpha=0.9)


# --------------------------------------------------------------------------
# The tiny owl barista
# --------------------------------------------------------------------------

def draw_stool(cv):
    cv.soft_shadow(300, 918, 150, 22, strength=0.28)
    # Splayed legs and a rung.
    for (x1, x2) in [(232, 212), (372, 394)]:
        cv.capsule((x1, 806), (x2, 904), 15, WOOD_DARK)
        cv.capsule((x1, 806), (x2, 904), 10, WOOD)
    cv.capsule((222, 862), (384, 862), 8, WOOD_DARK)
    cv.capsule((222, 860), (384, 860), 5, WOOD_LIGHT)
    # Seat plank.
    cv.rounded_rect(192, 782, 222, 30, 13, WOOD_DARK)
    cv.rounded_rect(192, 780, 222, 26, 12, WOOD)
    cv.rounded_rect(200, 784, 206, 7, 3, WOOD_LIGHT)
    cv.capsule((215, 798), (392, 798), 2.4, WOOD_DARK, alpha=0.6)


def draw_owl_body(cv):
    # Tail feathers peeking out behind, lower left.
    for (tip_x, tip_y) in [(116, 756), (130, 804), (162, 832)]:
        cv.polygon([(196, 690), (tip_x, tip_y), (216, 756)], OWL_DARK)
        cv.capsule((198, 706), (tip_x + 16, tip_y - 14), 3,
                   OWL_LIGHT, alpha=0.7)
    # Left wing hanging limp, reaching for the stool edge.
    wing = smooth_curve([(196, 596), (158, 668), (162, 742), (196, 788)], 8)
    cv.tapered_polyline(wing, 36, 20, OWL_DARK)
    cv.tapered_polyline([(x + 7, y) for (x, y) in wing], 28, 15, OWL_BROWN)
    for i in range(3):
        cv.arc(176 + i * 4, 716 + i * 22, 20, 13, 25, 150, 3,
               OWL_DARK, alpha=0.65)
    # Body, leaning right toward the mug.
    cv.ellipse(282, 648, 136, 152, OWL_DARK, rot=10)
    cv.ellipse(282, 644, 130, 146, OWL_BROWN, rot=10)
    cv.ellipse(240, 620, 62, 105, OWL_LIGHT, alpha=0.55, rot=14)
    # Ruffled chest feather arcs above the apron.
    for (x, y) in [(258, 566), (300, 556), (338, 570), (278, 592)]:
        cv.arc(x, y, 21, 14, 15, 165, 3.4, OWL_DARK, alpha=0.7)

    # Sage apron with cream straps.
    cv.capsule((238, 592), (268, 512), 11, CREAM)
    cv.capsule((352, 600), (340, 516), 11, CREAM)
    apron = smooth_curve([(222, 592), (300, 578), (372, 600), (388, 690),
                          (378, 762), (300, 780), (214, 760), (206, 678)], 6)
    cv.polygon(apron, SAGE_DARK)
    inner = [(x + (5 if x < 300 else -5), y - 3) for (x, y) in apron]
    cv.polygon(inner, SAGE)
    cv.polyline(apron + [apron[0]], 3.5, SAGE_DARK)
    # Waist tie bow at the apron's side edge.
    cv.ellipse(224, 652, 16, 8.5, CREAM, rot=-32)
    cv.ellipse(220, 672, 14, 8, CREAM, rot=28)
    cv.circle(230, 662, 6, C("#e8cf9f"))
    # Pocket with a small stitched heart.
    cv.rounded_rect(252, 688, 100, 76, 12, SAGE_DARK)
    cv.rounded_rect(257, 693, 90, 66, 10, mix(SAGE, SAGE_DARK, 0.35))
    for i in range(6):
        x = 266 + i * 15
        cv.capsule((x, 700), (x + 7, 700), 2.4, CREAM, alpha=0.9)
    cv.polygon(heart_points(302, 730, 44, squash=0.92), FOAM, alpha=0.95)
    # One milk splatter on the apron: the badge of a hard morning.
    cv.circle(356, 646, 9, FOAM)
    cv.circle(368, 658, 4, FOAM)
    cv.circle(346, 660, 3.5, FOAM)


def draw_owl_head(cv):
    hx, hy, hr = 302, 468, 148
    # Ruffled ear tufts: left one spiky, right one flopped over.
    cv.polygon([(196, 392), (172, 316), (214, 352), (222, 300),
                (248, 350), (272, 312), (282, 368), (238, 398)], OWL_DARK)
    cv.polygon([(202, 388), (188, 336), (218, 362), (230, 326),
                (250, 362), (266, 338), (268, 376), (238, 394)], OWL_BROWN)
    cv.polygon([(368, 352), (424, 306), (430, 352), (472, 340),
                (438, 392), (452, 428), (398, 404)], OWL_DARK)
    cv.polygon([(376, 360), (418, 328), (420, 362), (450, 356),
                (426, 394), (434, 416), (400, 398)], OWL_BROWN)
    # Head.
    cv.circle(hx, hy, hr + 5, OWL_DARK)
    cv.circle(hx, hy, hr, OWL_BROWN)
    cv.ellipse(hx - 62, hy - 58, 74, 88, OWL_LIGHT, alpha=0.5, rot=18)
    cv.arc(hx, hy, hr - 2, hr - 2, -40, 130, 5, OWL_DARK, alpha=0.55)
    # A few ruffled feather arcs on the forehead.
    for (x, y, r) in [(262, 356, 24), (312, 344, 27), (356, 362, 21)]:
        cv.arc(x, y, r, r * 0.62, 200, 340, 3.6, OWL_DARK, alpha=0.75)

    # Big cream heart-shaped face disc.
    face = heart_points(hx + 3, hy + 16, 238, squash=0.94)
    cv.polygon([(x, y + 5) for (x, y) in face], C("#e3c491"))
    cv.polygon(face, FACE)
    cv.polyline(face + [face[0]], 3, mix(INK, FACE, 0.55))

    # Round pink cheeks.
    cv.ellipse(216, 538, 31, 19, PINK, alpha=0.60, rot=-10)
    cv.ellipse(394, 534, 31, 19, PINK, alpha=0.60, rot=10)

    # LEFT eye: shut, a downward crescent with three lashes.
    cv.arc(242, 466, 31, 27, 18, 162, 6.5, INK)
    for (x1, y1, x2, y2) in [(216, 478, 204, 492), (242, 493, 240, 510),
                             (268, 478, 280, 492)]:
        cv.capsule((x1, y1), (x2, y2), 3.6, INK)
    # Sleepy brow above the shut eye.
    cv.arc(242, 438, 30, 16, 205, 330, 4, OWL_DARK, alpha=0.8)

    # RIGHT eye: half-open under a heavy lid, watching the heart.
    ex, ey, er = 370, 476, 37
    cv.circle(ex, ey, er + 3, INK, alpha=0.85)
    cv.circle(ex, ey, er, WHITE)
    cv.circle(ex + 6, ey + 8, 25, AMBER)
    cv.circle(ex + 9, ey + 11, 12.5, C("#2b1c12"))
    cv.circle(ex + 3, ey + 4, 4.5, WHITE)
    # Heavy upper lid covering the top half, slanting down toward the mug.
    lid = []
    for i in range(19):
        a = math.radians(180 + 180 * i / 18)
        lid.append((ex + er * math.cos(a), ey + er * math.sin(a)))
    lid.append((ex + er, ey - 13))
    lid.append((ex - er, ey + 3))
    cv.polygon(lid, C("#dcb98c"))
    cv.capsule((ex - er + 2, ey + 3), (ex + er - 2, ey - 13), 5, INK)
    for (x1, y1, x2, y2) in [(398, 462, 412, 452), (404, 472, 420, 466),
                             (342, 482, 330, 492)]:
        cv.capsule((x1, y1), (x2, y2), 3.6, INK)
    cv.arc(ex + 2, ey - 48, 32, 16, 200, 335, 4.5, OWL_DARK, alpha=0.85)

    # Tiny orange beak with a pink tongue tip poking out in concentration.
    cv.polygon([(286, 516), (324, 516), (305, 546)], C("#c96a1e"))
    cv.polygon([(289, 517), (321, 517), (305, 542)], ORANGE)
    cv.ellipse(334, 540, 17, 8.5, PINK, rot=32)
    cv.capsule((326, 534), (342, 546), 2.2, C("#d97f78"))


def draw_owl_feet(cv):
    # Left foot gripping the front edge of the stool seat.
    cv.capsule((252, 758), (250, 790), 11, ORANGE)
    for (tx, ty) in [(222, 804), (250, 812), (278, 804)]:
        cv.capsule((250, 790), (tx, ty), 7.5, ORANGE)
        cv.circle(tx, ty, 7.5, C("#c96a1e"))
    # Right leg kicked out, foot lifted off the stool edge for balance.
    cv.capsule((352, 752), (400, 794), 11, ORANGE)
    for (tx, ty) in [(430, 788), (442, 812), (428, 836)]:
        cv.capsule((404, 800), (tx, ty), 7.5, ORANGE)
        cv.circle(tx, ty, 7.5, C("#c96a1e"))


# --------------------------------------------------------------------------
# Pitcher, milk stream, steam
# --------------------------------------------------------------------------

def draw_pitcher_and_wing(cv):
    # Right wing stretched up and over the mug's left rim, kept slim and
    # low enough not to swallow the owl's cheek and tongue.
    wing = smooth_curve([(358, 618), (430, 545), (488, 478), (520, 445)], 8)
    cv.tapered_polyline(wing, 31, 19, OWL_DARK)
    cv.tapered_polyline([(x - 4, y - 5) for (x, y) in wing], 24, 14,
                        OWL_BROWN)
    for i in range(3):
        cv.arc(438 + i * 22, 552 - i * 26, 20, 12, 120, 265, 3.0,
               OWL_DARK)

    # Steel milk pitcher, tilted, spout pointing down at the latte.
    pc = (556, 418)                      # pitcher centre
    tilt = -38
    body_local = [(-56, -52), (56, -52), (42, 56), (-40, 56)]
    body = [rotate_point((pc[0] + x, pc[1] + y), pc, tilt)
            for (x, y) in body_local]
    cv.polygon([(x + 4, y + 5) for (x, y) in body], STEEL_DARK)
    cv.polygon(body, STEEL)
    shade_local = [(14, -52), (56, -52), (42, 56), (8, 56)]
    cv.polygon([rotate_point((pc[0] + x, pc[1] + y), pc, tilt)
                for (x, y) in shade_local], STEEL_DARK, alpha=0.55)
    shine_local = [(-40, -48), (-22, -48), (-16, 50), (-30, 50)]
    cv.polygon([rotate_point((pc[0] + x, pc[1] + y), pc, tilt)
                for (x, y) in shine_local], WHITE, alpha=0.55)
    # Opening with milk inside, seen as a tilted ellipse.
    open_c = rotate_point((pc[0], pc[1] - 52), pc, tilt)
    cv.polygon(ellipse_points(open_c[0], open_c[1], 56, 17, rot_deg=tilt),
               STEEL_DARK)
    milk_c = rotate_point((pc[0] - 6, pc[1] - 52), pc, tilt)
    cv.polygon(ellipse_points(milk_c[0], milk_c[1], 44, 12, rot_deg=tilt),
               FOAM)
    # Spout: a pointed lip on the pouring side, outlined so it reads
    # against the wall, with the milk stream starting at its tip.
    spout = [rotate_point((pc[0] + x, pc[1] + y), pc, tilt)
             for (x, y) in [(-56, -52), (-90, -30), (-44, -18)]]
    cv.polygon(spout, STEEL)
    cv.polyline(spout + [spout[0]], 3.5, STEEL_DARK)
    # Handle on the far side, gripped by the wing tip.
    handle_c = rotate_point((pc[0] + 66, pc[1] - 6), pc, tilt)
    cv.arc(handle_c[0], handle_c[1], 30, 40, -105, 105, 8, STEEL_DARK)
    cv.arc(handle_c[0], handle_c[1], 30, 40, -105, 105, 5, STEEL)
    # Wing-tip feathers wrapping the handle.
    for (x, y) in [(540, 452), (556, 464), (530, 468)]:
        cv.ellipse(x, y, 16, 9, OWL_BROWN, rot=-38)

    # Wobbly S-curve of milk from spout tip to the heart's small lobe.
    stream = smooth_curve([(474, 456), (512, 520), (500, 582),
                           (526, 632), (546, 672)], 9)
    cv.tapered_polyline(stream, 10, 6, FOAM)
    cv.tapered_polyline([(x - 3, y) for (x, y) in stream], 4, 2.4, WHITE)
    # Splash droplets where it lands.
    for (x, y, r) in [(522, 664, 7), (570, 660, 6), (548, 646, 5),
                      (580, 682, 4.5), (516, 686, 4.5)]:
        cv.circle(x, y, r, FOAM)
    cv.arc(547, 676, 26, 10, 200, 340, 3.4, FOAM, alpha=0.9)


def draw_steam(cv):
    # Two soft curls; the right one zigzags like a sleepy almost-Z.
    curl = smooth_curve([(748, 606), (722, 540), (756, 478), (730, 414),
                         (752, 356)], 9)
    cv.tapered_polyline(curl, 11, 6.5, WHITE, alpha=0.20)
    cv.tapered_polyline(curl, 5, 3, WHITE, alpha=0.16)
    zig = smooth_curve([(862, 612), (896, 552), (848, 512), (892, 456),
                        (862, 402)], 7)
    cv.tapered_polyline(zig, 10, 6, WHITE, alpha=0.19)
    cv.tapered_polyline(zig, 4.5, 2.6, WHITE, alpha=0.15)
    # Three sleepy dots drifting up from the owl's head.  No letters.
    for (x, y, r) in [(448, 330, 6), (472, 298, 8.5), (502, 262, 11.5)]:
        cv.circle(x, y, r, C("#d9b98c"), alpha=0.55)
        cv.circle(x, y, r - 2.5, FOAM, alpha=0.60)


# --------------------------------------------------------------------------
# Counter props: alarm clock, coffee beans, spoon
# --------------------------------------------------------------------------

def draw_clock(cv):
    cx, cy, r = 100, 856, 56
    cv.soft_shadow(cx + 4, cy + 62, 66, 14, strength=0.28)
    # Bells and legs.
    cv.ellipse(cx - 44, cy - 52, 24, 15, C("#d9a441"), rot=-32)
    cv.ellipse(cx + 44, cy - 52, 24, 15, C("#d9a441"), rot=32)
    cv.capsule((cx - 30, cy - 40), (cx - 12, cy - 56), 5, INK, alpha=0.8)
    cv.capsule((cx + 30, cy - 40), (cx + 12, cy - 56), 5, INK, alpha=0.8)
    cv.circle(cx, cy - r - 12, 9, C("#d9a441"))
    for sx in (-34, 34):
        cv.capsule((cx + sx, cy + 44), (cx + sx * 1.25, cy + 66), 6,
                   C("#b55f3c"))
    # Body and face.
    cv.circle(cx, cy, r + 4, C("#b55f3c"))
    cv.circle(cx, cy, r, C("#c96f4a"))
    cv.circle(cx, cy, r - 11, CREAM)
    for i in range(12):
        a = math.radians(i * 30)
        big = (i % 3 == 0)
        cv.circle(cx + (r - 20) * math.sin(a), cy - (r - 20) * math.cos(a),
                  3.6 if big else 2.2, INK, alpha=0.75)
    # Six o'clock: minute hand up, hour hand down.  Far too early.
    cv.capsule((cx, cy), (cx, cy - 34), 4.5, INK)
    cv.capsule((cx, cy), (cx, cy + 26), 6, INK)
    cv.circle(cx, cy, 6, C("#c96f4a"))


def draw_beans_and_spoon(cv):
    beans = [(452, 972, -24), (502, 986, 18), (158, 962, 30),
             (206, 980, -14)]
    for (x, y, rot) in beans:
        cv.ellipse(x + 3, y + 4, 21, 14, C("#5e3a1e"), alpha=0.35, rot=rot)
        cv.ellipse(x, y, 21, 14, C("#6e4525"), rot=rot)
        cv.ellipse(x - 4, y - 4, 12, 7, C("#8a5a34"), alpha=0.8, rot=rot)
        p1 = rotate_point((x - 15, y), (x, y), rot)
        p2 = rotate_point((x + 15, y), (x, y), rot)
        mid = rotate_point((x, y + 5), (x, y), rot)
        cv.polyline(smooth_curve([p1, mid, p2], 6), 2.6, C("#4a2c14"))
    # A spoon resting in front of the saucer.
    cv.capsule((742, 984), (884, 966), 9, STEEL_DARK)
    cv.capsule((742, 982), (884, 964), 6, STEEL)
    cv.ellipse(712, 986, 36, 15, STEEL_DARK, rot=-7)
    cv.ellipse(712, 984, 33, 13, STEEL, rot=-7)
    cv.ellipse(706, 982, 20, 7, WHITE, alpha=0.55, rot=-7)


# --------------------------------------------------------------------------
# Compose, downsample, encode
# --------------------------------------------------------------------------

def render():
    cv = Canvas()
    cv.gradient(WALL_TOP, WALL_BOT)
    draw_window(cv)
    draw_shelf(cv)
    draw_lamp(cv)
    draw_counter(cv)
    draw_clock(cv)
    draw_stool(cv)
    draw_owl_body(cv)
    draw_owl_head(cv)
    draw_mug(cv)                    # giant mug in front of the owl's side
    draw_owl_feet(cv)               # lifted foot kicks out over the mug
    draw_pitcher_and_wing(cv)       # wing + pitcher reach over the rim
    draw_steam(cv)
    draw_beans_and_spoon(cv)
    return cv


def downsample(cv):
    """Box-downsample the 2048 buffer to 1024 RGB rows."""
    src = cv.buf
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        row_a = (2 * y) * W * 3
        row_b = (2 * y + 1) * W * 3
        dst = y * SIZE * 3
        for x in range(SIZE):
            ia = row_a + x * 6
            ib = row_b + x * 6
            o = dst + x * 3
            out[o] = (src[ia] + src[ia + 3] + src[ib] + src[ib + 3]) >> 2
            out[o + 1] = (src[ia + 1] + src[ia + 4]
                          + src[ib + 1] + src[ib + 4]) >> 2
            out[o + 2] = (src[ia + 2] + src[ia + 5]
                          + src[ib + 2] + src[ib + 5]) >> 2
    return bytes(out)


def encode_png(rgb):
    """Hand-written PNG: IHDR, one IDAT of filter-0 rows, IEND."""
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def output_path():
    env_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env_dir:
        os.makedirs(env_dir, exist_ok=True)
        return os.path.join(env_dir, "entry.png")
    if os.path.isdir("/output") and os.access("/output", os.W_OK):
        return "/output/entry.png"
    local = os.path.join(os.getcwd(), "output")
    os.makedirs(local, exist_ok=True)
    return os.path.join(local, "entry.png")


def main():
    png = encode_png(downsample(render()))
    path = output_path()
    with open(path, "wb") as f:
        f.write(png)
    print("wrote %s (%d bytes)" % (path, len(png)))


if __name__ == "__main__":
    main()
