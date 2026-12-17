#!/usr/bin/env python3
"""Brewed to Perfection: a sleepy owl barista's first latte art.

Pure standard library. A tiny hand-rolled rasterizer (ellipses, polygons,
capsules, gradients) renders at 2x and box-downsamples for anti-aliasing,
then encodes a deterministic 1024x1024 PNG with zlib/struct. No Pillow.
"""
import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = 1024              # output size
SW = W * S            # render size

# palette (r, g, b, a)
INK      = (74, 44, 28, 255)
WALL_TOP = (250, 222, 168, 255)
WALL_BOT = (238, 176, 112, 255)
WINDOW   = (168, 216, 232, 255)
WINDOW_D = (120, 178, 205, 255)
SUN      = (255, 236, 160, 255)
BOARD    = (52, 78, 74, 255)
BOARD_L  = (214, 226, 205, 200)
LAMP     = (232, 122, 62, 255)
GLOW     = (255, 214, 120, 90)
COUNTER  = (150, 92, 52, 255)
COUNTER_D = (116, 66, 38, 255)
SHADOW   = (90, 48, 24, 110)
OWL      = (166, 106, 62, 255)
OWL_D    = (128, 76, 42, 255)
OWL_DD   = (102, 58, 32, 255)
FACE     = (250, 232, 196, 255)
BELLY    = (252, 240, 210, 255)
CHEEK    = (244, 150, 120, 150)
EYE      = (46, 30, 24, 255)
WHITE    = (255, 252, 246, 255)
BEAK     = (240, 146, 44, 255)
BEAK_D   = (196, 102, 30, 255)
MOUTH    = (122, 52, 40, 255)
TONGUE   = (240, 128, 128, 255)
APRON    = (84, 148, 132, 255)
APRON_D  = (60, 116, 104, 255)
APRON_L  = (116, 178, 160, 255)
STEEL    = (196, 206, 214, 255)
STEEL_D  = (138, 152, 164, 255)
STEEL_L  = (232, 240, 244, 255)
MILK     = (255, 250, 238, 255)
MUG      = (214, 72, 60, 255)
MUG_D    = (170, 48, 42, 255)
MUG_L    = (238, 108, 92, 255)
LATTE    = (206, 150, 96, 255)
LATTE_D  = (178, 118, 68, 255)
CREMA    = (238, 196, 140, 255)
STEAM    = (255, 250, 240, 170)
SAUCER   = (250, 240, 222, 255)


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SW * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= SW:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        r, g, b, a = color
        base = (y * SW + x0) * 3
        n = x1 - x0 + 1
        if a >= 255:
            self.px[base:base + n * 3] = bytes((r, g, b)) * n
        else:
            ia = 255 - a
            px = self.px
            i = base
            for _ in range(n):
                px[i] = (r * a + px[i] * ia) // 255
                px[i + 1] = (g * a + px[i + 1] * ia) // 255
                px[i + 2] = (b * a + px[i + 2] * ia) // 255
                i += 3

    def gradient(self, top, bot):
        for y in range(SW):
            t = y / (SW - 1)
            c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,)
            self._span(y, 0, SW - 1, c)

    def rect(self, x, y, w, h, color):
        x0, y0 = int(x * S), int(y * S)
        x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
        for yy in range(y0, y1 + 1):
            self._span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._span(y, int(cx - dx), int(cx + dx), color)

    def polygon(self, pts, color):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(xs[i]), int(xs[i + 1]), color)

    def capsule(self, p1, p2, r, color):
        x1, y1 = p1[0] * S, p1[1] * S
        x2, y2 = p2[0] * S, p2[1] * S
        rr = r * S
        minx, maxx = int(min(x1, x2) - rr), int(max(x1, x2) + rr)
        miny, maxy = int(min(y1, y2) - rr), int(max(y1, y2) + rr)
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy or 1.0
        for y in range(miny, maxy + 1):
            # find span by scanning is wasteful; compute per-row via samples
            row_hits = []
            for x in range(minx, maxx + 1):
                t = ((x - x1) * dx + (y - y1) * dy) / L2
                t = 0.0 if t < 0 else (1.0 if t > 1 else t)
                ex, ey = x1 + t * dx - x, y1 + t * dy - y
                if ex * ex + ey * ey <= rr * rr:
                    row_hits.append(x)
            if row_hits:
                self._span(y, row_hits[0], row_hits[-1], color)

    def polyline(self, pts, r, color):
        for i in range(len(pts) - 1):
            self.capsule(pts[i], pts[i + 1], r, color)
        for p in pts:
            self.ellipse(p[0], p[1], r, r, color)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color, steps=40):
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, r, color)

    def rounded_rect(self, x, y, w, h, rad, color):
        self.rect(x + rad, y, w - 2 * rad, h, color)
        self.rect(x, y + rad, w, h - 2 * rad, color)
        for cx, cy in ((x + rad, y + rad), (x + w - rad, y + rad),
                       (x + rad, y + h - rad), (x + w - rad, y + h - rad)):
            self.ellipse(cx, cy, rad, rad, color)

    def outline_poly(self, pts, r, color=INK):
        self.polyline(list(pts) + [pts[0]], r, color)

    def heart(self, cx, cy, size, squash, tilt_deg, skew, color):
        """Implicit heart, tilted + skewed so it reads hilariously crooked."""
        th = math.radians(tilt_deg)
        ct, st = math.cos(th), math.sin(th)
        ext = size * 1.5
        x0, x1 = int((cx - ext) * S), int((cx + ext) * S)
        y0, y1 = int((cy - ext * squash - 10) * S), int((cy + ext * squash + 10) * S)
        for py in range(y0, y1 + 1):
            hits = []
            for px in range(x0, x1 + 1):
                dx = px / S - cx
                dy = (py / S - cy) / squash
                # un-tilt, then un-skew
                ux = dx * ct + dy * st
                uy = -dx * st + dy * ct
                ux = ux - skew * uy
                x = ux / size
                y = -uy / size + 0.18
                v = (x * x + y * y - 1) ** 3 - x * x * y ** 3
                if v <= 0:
                    hits.append(px)
            if hits:
                self._span(py, hits[0], hits[-1], color)

    def downsample(self):
        out = bytearray(W * W * 3)
        src = self.px
        stride = SW * 3
        for y in range(W):
            r0 = (2 * y) * stride
            r1 = r0 + stride
            o = y * W * 3
            for x in range(W):
                i = x * 6
                j = o + x * 3
                out[j] = (src[r0 + i] + src[r0 + i + 3] + src[r1 + i] + src[r1 + i + 3]) >> 2
                out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] + src[r1 + i + 1] + src[r1 + i + 4]) >> 2
                out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] + src[r1 + i + 2] + src[r1 + i + 5]) >> 2
        return out


def draw(c):
    # ---- cafe background -------------------------------------------------
    c.gradient(WALL_TOP, WALL_BOT)
    # arched morning window, top-left
    c.rounded_rect(36, 60, 250, 330, 110, INK)
    c.rounded_rect(48, 72, 226, 306, 100, WINDOW)
    c.ellipse(120, 160, 52, 52, SUN)
    c.ellipse(196, 150, 42, 20, WHITE)
    c.ellipse(104, 282, 44, 18, WHITE)
    c.rect(152, 72, 12, 306, INK)
    c.rect(48, 218, 226, 12, INK)
    # menu board (shapes only, no lettering)
    c.rounded_rect(712, 56, 272, 196, 18, INK)
    c.rounded_rect(724, 68, 248, 172, 12, BOARD)
    for i, (lx, lw) in enumerate(((748, 84), (768, 132), (748, 64), (782, 104))):
        c.capsule((lx, 104 + i * 34), (lx + lw, 104 + i * 34), 7, BOARD_L)
    c.ellipse(928, 108, 26, 20, BOARD_L)
    c.arc(928, 104, 30, 24, -40, 200, 5, BOARD_L)
    # hanging lamps
    for lx, ly in ((648, 96),):
        c.capsule((lx, 0), (lx, ly), 4, INK)
        c.ellipse(lx, ly + 62, 92, 62, GLOW)
        c.polygon([(lx - 56, ly + 44), (lx + 56, ly + 44), (lx + 26, ly - 6),
                   (lx - 26, ly - 6)], LAMP)
        c.outline_poly([(lx - 56, ly + 44), (lx + 56, ly + 44), (lx + 26, ly - 6),
                        (lx - 26, ly - 6)], 5)
        c.ellipse(lx, ly + 48, 20, 14, SUN)
    # small potted plant on the windowsill
    c.polygon([(52, 396), (104, 396), (96, 440), (60, 440)], MUG)
    c.outline_poly([(52, 396), (104, 396), (96, 440), (60, 440)], 4)
    for px, py in ((62, 378), (80, 362), (98, 380)):
        c.ellipse(px, py, 17, 24, APRON)
    c.rect(34, 440, 96, 12, COUNTER_D)

    # ---- counter ---------------------------------------------------------
    c.rect(0, 812, 1024, 212, COUNTER)
    c.rect(0, 812, 1024, 18, COUNTER_D)
    for gx in range(60, 1024, 150):
        c.capsule((gx, 880), (gx + 90, 880), 5, COUNTER_D)
        c.capsule((gx + 30, 950), (gx + 130, 950), 5, COUNTER_D)
    c.ellipse(392, 856, 300, 44, SHADOW)
    c.ellipse(806, 952, 232, 40, SHADOW)

    # ---- owl body --------------------------------------------------------
    # ear tufts sticking up, ruffled
    for tuft in ([(196, 238), (150, 96), (252, 168), (238, 120), (300, 196)],
                 [(540, 220), (606, 92), (512, 164), (540, 112), (452, 188)]):
        c.polygon(tuft, OWL_D)
        c.outline_poly(tuft, 6)
    # stray ruffled feathers on top
    for p1, p2 in (((330, 150), (316, 92)), ((382, 140), (392, 82)),
                   ((434, 150), (462, 98))):
        c.capsule(p1, p2, 13, OWL_D)
        c.capsule(p1, p2, 6, OWL)
    # body: dark crescent on the right for shading, then main mass
    c.ellipse(402, 540, 272, 318, OWL_D)
    c.ellipse(378, 532, 272, 318, OWL)
    c.ellipse(378, 532, 278, 324, (0, 0, 0, 0))  # no-op keeps painter order clear
    c.arc(378, 532, 272, 318, 0, 360, 6, INK, steps=90)
    # head
    c.ellipse(392, 356, 258, 232, OWL_D)
    c.ellipse(372, 348, 258, 232, OWL)
    c.arc(372, 348, 258, 232, 0, 360, 6, INK, steps=90)
    # face discs
    c.ellipse(282, 368, 118, 122, FACE)
    c.ellipse(472, 368, 118, 122, FACE)
    c.ellipse(377, 452, 96, 76, FACE)
    # cheek blush
    c.ellipse(196, 452, 40, 24, CHEEK)
    c.ellipse(560, 452, 40, 24, CHEEK)

    # left eye (viewer left): half-shut, heavy lid
    c.ellipse(282, 378, 52, 56, EYE)
    c.ellipse(264, 396, 14, 17, WHITE)        # highlight peeking under the lid
    c.ellipse(282, 330, 62, 42, OWL)          # drooping eyelid, eye half-shut
    c.arc(282, 348, 58, 38, 15, 165, 7, INK)  # lash line of the heavy lid
    for lx in (240, 266, 292, 316):           # sleepy lashes
        c.capsule((lx, 380), (lx - 6, 396), 5, INK)
    # right eye: open but droopy, gazing down at the mug
    c.ellipse(472, 376, 54, 62, EYE)
    c.ellipse(490, 398, 16, 20, WHITE)        # highlight low = looking down-right
    c.ellipse(456, 352, 10, 13, WHITE)
    c.arc(472, 340, 62, 46, 180, 360, 8, OWL_D)  # heavy upper lid line
    c.arc(472, 344, 62, 46, 195, 345, 5, INK)
    # raised sleepy brow tufts
    c.capsule((222, 286), (320, 268), 11, OWL_DD)
    c.capsule((424, 268), (528, 288), 11, OWL_DD)

    # yawning beak, wide open
    c.ellipse(377, 478, 44, 52, INK)
    c.ellipse(377, 480, 38, 46, MOUTH)
    c.ellipse(377, 506, 26, 20, TONGUE)
    c.polygon([(340, 442), (414, 442), (377, 486)], BEAK)   # upper beak
    c.outline_poly([(340, 442), (414, 442), (377, 486)], 5)
    c.arc(377, 512, 40, 26, 20, 160, 8, BEAK_D)             # lower beak rim
    # yawn puff
    c.ellipse(452, 500, 26, 18, STEAM)
    c.ellipse(486, 486, 18, 13, STEAM)

    # ---- apron -----------------------------------------------------------
    apron = [(238, 560), (522, 560), (560, 838), (204, 838)]
    c.polygon(apron, APRON)
    c.outline_poly(apron, 7)
    c.polygon([(238, 560), (522, 560), (532, 640), (228, 640)], APRON_L)
    c.capsule((268, 564), (296, 508), 11, APRON_D)   # neck straps
    c.capsule((494, 564), (466, 508), 11, APRON_D)
    c.capsule((210, 700), (552, 700), 9, APRON_D)    # waist tie line
    # pocket with a tiny spoon poking out
    c.capsule((452, 726), (478, 668), 7, STEEL_D)
    c.ellipse(482, 658, 15, 20, STEEL)
    c.rounded_rect(300, 724, 150, 96, 14, APRON_D)
    c.rounded_rect(312, 736, 126, 72, 10, APRON)
    c.capsule((312, 758), (438, 758), 6, APRON_D)
    # little stitched heart on the bib (neat one, for contrast)
    c.heart(377, 600, 26, 1.0, 0, 0.0, (250, 240, 210, 255))

    # left wing hanging limp and sleepy, holding a towel
    wing_l = [(168, 560), (96, 700), (128, 836), (216, 800), (226, 640)]
    c.polygon(wing_l, OWL_D)
    c.outline_poly(wing_l, 6)
    for i in range(3):
        c.arc(160, 660 + i * 52, 34, 26, 20, 160, 6, OWL_DD)
    towel = [(120, 786), (196, 770), (210, 884), (138, 900)]
    c.polygon(towel, WHITE)
    c.outline_poly(towel, 5)
    c.capsule((132, 820), (202, 806), 7, MUG)
    c.capsule((136, 852), (206, 838), 7, MUG)

    # feet on the counter
    for fx in (286, 478):
        c.ellipse(fx, 852, 56, 24, BEAK)
        c.arc(fx, 852, 56, 24, 0, 180, 5, INK)
        for tx in (-30, 0, 30):
            c.capsule((fx + tx, 842), (fx + tx, 862), 4, BEAK_D)

    # ---- mug (large, foreground right) -----------------------------------
    # saucer first, so the mug sits on it
    c.ellipse(805, 946, 212, 34, INK)
    c.ellipse(805, 940, 212, 34, SAUCER)
    c.ellipse(805, 938, 150, 22, (232, 214, 188, 255))
    # handle behind body
    c.arc(968, 782, 62, 92, -80, 80, 30, MUG_D)
    c.arc(968, 782, 62, 92, -80, 80, 16, MUG)
    # body
    mug = [(624, 664), (986, 664), (946, 934), (664, 934)]
    c.polygon(mug, MUG)
    c.polygon([(624, 664), (716, 664), (700, 934), (664, 934)], MUG_L)  # sheen
    c.polygon([(902, 664), (986, 664), (946, 934), (884, 934)], MUG_D)  # shade
    c.outline_poly(mug, 7)
    # rim + latte surface (tilted view of the top)
    c.ellipse(805, 664, 188, 72, INK)
    c.ellipse(805, 660, 188, 72, WHITE)
    c.ellipse(805, 660, 168, 60, LATTE)
    c.ellipse(805, 660, 150, 51, LATTE_D)
    c.ellipse(805, 660, 140, 47, LATTE)
    # THE crooked heart: big, tilted, skewed, off-centre, instantly readable
    c.heart(800, 664, 74, 0.62, -23, 0.44, MILK)
    c.heart(804, 666, 42, 0.62, -23, 0.44, CREMA)
    # stray milk blob that missed, sliding toward the rim
    c.ellipse(918, 636, 26, 11, MILK)
    c.capsule((892, 642), (918, 636), 6, MILK)
    # crema speckles
    for sx, sy in ((688, 640), (716, 690), (900, 692), (668, 668)):
        c.ellipse(sx, sy, 10, 5, CREMA)

    # ---- pitcher + pour --------------------------------------------------
    # right wing reaching out to hold the pitcher
    wing_r = [(520, 580), (646, 470), (700, 512), (588, 668), (528, 660)]
    c.polygon(wing_r, OWL_D)
    c.outline_poly(wing_r, 6)
    for i in range(3):
        c.arc(566 + i * 30, 596 - i * 34, 30, 22, 200, 340, 6, OWL_DD)
    # steel pitcher, tipped toward the mug
    pitcher = [(648, 392), (772, 430), (800, 478), (742, 584), (640, 556), (622, 452)]
    c.polygon(pitcher, STEEL)
    c.polygon([(648, 392), (700, 406), (688, 568), (640, 556), (622, 452)], STEEL_L)
    c.polygon([(736, 420), (772, 430), (800, 478), (742, 584), (716, 576)], STEEL_D)
    c.outline_poly(pitcher, 7)
    c.ellipse(706, 408, 66, 22, INK)          # pitcher mouth
    c.ellipse(706, 406, 60, 18, MILK)
    c.arc(640, 486, 34, 52, 90, 270, 13, STEEL_D)   # handle
    c.arc(640, 486, 34, 52, 90, 270, 6, INK)
    # wing tip gripping the pitcher handle
    c.ellipse(638, 478, 28, 40, OWL)
    c.arc(638, 478, 28, 40, 0, 360, 5, INK)
    for ty in (-22, 0, 22):
        c.capsule((622, 478 + ty), (652, 472 + ty), 5, OWL_DD)
    # spout lip pointing at the mug
    c.polygon([(766, 438), (818, 470), (788, 492), (752, 472)], STEEL_D)
    c.outline_poly([(766, 438), (818, 470), (788, 492), (752, 472)], 5)
    # milk stream: slightly wobbly, from spout to latte
    stream = [(816, 472), (822, 528), (814, 584), (820, 630)]
    c.polyline(stream, 8, (214, 196, 168, 255))
    c.polyline(stream, 5, MILK)
    c.ellipse(822, 638, 26, 9, MILK)          # splash where it lands
    c.ellipse(788, 626, 9, 6, MILK)
    c.ellipse(852, 622, 8, 5, MILK)

    # ---- steam curls -----------------------------------------------------
    for sx, phase, top in ((912, 2.1, 462), (952, 4.0, 520)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((sx + 24 * math.sin(phase + t * 5.2), 612 - t * (612 - top)))
        c.polyline(pts, 8, STEAM)


def encode_png(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    canvas = Canvas()
    draw(canvas)
    png = encode_png(canvas.downsample())
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "output", "entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as fh:
        fh.write(png)
    print(out, len(png), "bytes")


if __name__ == "__main__":
    main()
