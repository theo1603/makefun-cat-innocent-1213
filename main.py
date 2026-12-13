#!/usr/bin/env python3
"""One Image: The Cat Is Innocent.

A serene grey cat sits with closed eyes, a halo, and neatly folded paws --
beside an overturned fishbowl, a goldfish flopping in the puddle, and a huge
trail of wet pawprints marching across the rug straight to the cat's one
still-wet, still-dripping paw. Stdlib only: the PNG is written by hand with
zlib + struct, supersampled 2x and box-downsampled for smooth edges.
"""
import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2  # supersampling factor
W = SIZE * SS
H = SIZE * SS

# Palette: deep teal wall, warm pale floor, slate cat, orange fish.
WALL = (23, 84, 92)
WALL_DARK = (17, 66, 74)
FLOOR = (244, 205, 158)
FLOOR_LINE = (226, 178, 128)
RUG = (252, 236, 205)
SHADOW = (232, 192, 146)
CAT = (96, 108, 128)
CAT_DARK = (62, 72, 92)
CAT_LIGHT = (245, 238, 222)
PINK = (240, 140, 150)
INK = (32, 38, 52)
GLASS = (172, 224, 236)
GLASS_LIGHT = (205, 240, 248)
GLASS_DARK = (90, 160, 184)
WATER = (74, 168, 214)
WATER_LIGHT = (150, 214, 240)
WET = (24, 76, 132)       # wet pawprints: dark enough to read at thumbnail
FISH = (248, 132, 32)
FISH_DARK = (214, 96, 20)
GOLD = (252, 196, 64)
PLANT = (52, 168, 104)
GRAVEL = (232, 190, 120)

buf = bytearray(W * H * 3)


def put(x, y, color):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        buf[i:i + 3] = bytes(color)


def rect(x0, y0, x1, y1, color):
    x0, y0, x1, y1 = (int(v * SS) for v in (x0, y0, x1, y1))
    row = bytes(color) * max(0, x1 - x0)
    for y in range(max(0, y0), min(H, y1)):
        i = (y * W + max(0, x0)) * 3
        buf[i:i + len(row)] = row


def ellipse(cx, cy, rx, ry, color, rot=0.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    r = max(rx, ry)
    cosr, sinr = math.cos(rot), math.sin(rot)
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            dx, dy = x - cx, y - cy
            u = (dx * cosr + dy * sinr) / rx
            v = (-dx * sinr + dy * cosr) / ry
            if u * u + v * v <= 1.0:
                put(x, y, color)


def ring(cx, cy, rx, ry, width, color, rot=0.0, a0=None, a1=None):
    """Elliptical outline (optionally an arc from a0 to a1 radians)."""
    cx, cy, rx, ry, width = cx * SS, cy * SS, rx * SS, ry * SS, width * SS
    r = max(rx, ry) + width
    cosr, sinr = math.cos(rot), math.sin(rot)
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            dx, dy = x - cx, y - cy
            u = (dx * cosr + dy * sinr) / rx
            v = (-dx * sinr + dy * cosr) / ry
            d = math.sqrt(u * u + v * v)
            if abs(d - 1.0) * min(rx, ry) <= width / 2:
                if a0 is not None:
                    ang = math.atan2(v, u)
                    if not (a0 <= ang <= a1):
                        continue
                put(x, y, color)


def polygon(points, color):
    pts = [(x * SS, y * SS) for x, y in points]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    n = len(pts)
    for y in range(int(min(ys)), int(max(ys)) + 1):
        for x in range(int(min(xs)), int(max(xs)) + 1):
            inside = False
            j = n - 1
            for i in range(n):
                xi, yi = pts[i]
                xj, yj = pts[j]
                if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                    inside = not inside
                j = i
            if inside:
                put(x, y, color)


def thick_line(x0, y0, x1, y1, width, color):
    x0, y0, x1, y1, width = x0 * SS, y0 * SS, x1 * SS, y1 * SS, width * SS
    pad = width / 2 + 1
    dx, dy = x1 - x0, y1 - y0
    length2 = dx * dx + dy * dy or 1.0
    for y in range(int(min(y0, y1) - pad), int(max(y0, y1) + pad) + 1):
        for x in range(int(min(x0, x1) - pad), int(max(x0, x1) + pad) + 1):
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length2))
            px, py = x0 + t * dx, y0 + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= (width / 2) ** 2:
                put(x, y, color)


def polyline(points, width, color):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        thick_line(x0, y0, x1, y1, width, color)


def bezier(p0, p1, p2, steps=24):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def pawprint(cx, cy, scale, rot, color):
    """One big wet pawprint: wide main pad plus four fat toes.

    Local toes point up (-y); rot turns them toward the direction of travel.
    """
    cosr, sinr = math.cos(rot), math.sin(rot)

    def place(dx, dy):
        return (cx + (dx * cosr - dy * sinr) * scale,
                cy + (dx * sinr + dy * cosr) * scale)

    x, y = place(0, 12)
    ellipse(x, y, 39 * scale, 27 * scale, color, rot)
    for dx, dy, r in ((-43, -16, 14), (-15, -27, 15), (15, -27, 15), (43, -16, 14)):
        x, y = place(dx, dy)
        ellipse(x, y, r * scale, r * 1.3 * scale, color, rot)


def draw():
    # Room: teal wall, warm floor, pale rug filling the foreground.
    rect(0, 0, SIZE, 592, WALL)
    rect(0, 592, SIZE, SIZE, FLOOR)
    rect(0, 574, SIZE, 596, WALL_DARK)
    for x in range(-200, 1200, 180):  # floorboards
        thick_line(x, 1024, x + 80, 596, 5, FLOOR_LINE)
    ellipse(512, 912, 492, 118, RUG)

    # Round window with a crescent moon, balancing the halo.
    ellipse(238, 252, 158, 158, CAT_LIGHT)
    ellipse(238, 252, 138, 138, (28, 58, 92))
    ellipse(282, 206, 52, 52, GOLD)
    ellipse(306, 192, 46, 46, (28, 58, 92))
    for sx, sy in ((168, 176), (150, 282), (330, 322), (206, 348), (356, 238)):
        ellipse(sx, sy, 7, 7, (255, 240, 190))
    thick_line(238, 114, 238, 390, 12, CAT_LIGHT)
    thick_line(100, 252, 376, 252, 12, CAT_LIGHT)
    ring(238, 252, 158, 158, 10, WALL_DARK)

    # Soft shadows grounding the bowl and the cat.
    ellipse(262, 862, 190, 36, SHADOW)
    ellipse(705, 924, 200, 34, (240, 216, 178))

    # Puddle under the bowl and fish (kept left, off the pawprint trail).
    ellipse(292, 856, 262, 66, WATER)
    ellipse(212, 838, 150, 42, WATER_LIGHT)
    ellipse(398, 878, 110, 30, WATER_LIGHT)

    # Overturned fishbowl on its side, mouth tipped toward the puddle.
    ellipse(252, 688, 166, 166, GLASS)
    ellipse(208, 650, 104, 104, GLASS_LIGHT)
    # remaining water sloshed to the low side, gravel slumped with it
    ellipse(176, 776, 96, 62, WATER, rot=0.35)
    for gx, gy in ((128, 748), (158, 792), (208, 818), (116, 700), (252, 832)):
        ellipse(gx, gy, 21, 15, GRAVEL)
    ring(252, 688, 166, 166, 14, GLASS_DARK)
    # the mouth: a tilted rim ellipse, dark inside, facing down-right
    ellipse(392, 738, 50, 100, (38, 110, 140), rot=0.48)
    ring(392, 738, 50, 100, 15, GLASS_DARK, rot=0.48)
    ring(392, 738, 50, 100, 5, GLASS_LIGHT, rot=0.48)
    # glass shine
    polyline(bezier((156, 596), (122, 664), (136, 742)), 17, (255, 255, 255))
    # plant flopped out of the mouth onto the floor
    polyline(bezier((404, 778), (430, 856), (500, 892)), 13, PLANT)
    for lx, ly, lr in ((438, 848, 0.7), (472, 876, 0.3), (504, 892, -0.2)):
        ellipse(lx, ly, 30, 15, PLANT, rot=lr)
    # gravel spilled out across the puddle edge and onto the rug
    for gx, gy in ((438, 812), (420, 872), (486, 912), (534, 894), (452, 922)):
        ellipse(gx, gy, 16, 11, GRAVEL)

    # Goldfish flopping in the puddle, fully visible, looking betrayed.
    polygon([(436, 824), (508, 776), (500, 876)], FISH_DARK)  # tail
    ellipse(378, 832, 82, 44, FISH, rot=-0.18)
    ellipse(410, 804, 28, 17, FISH_DARK, rot=-0.5)  # fin
    ellipse(322, 818, 17, 17, (255, 255, 255))
    ellipse(318, 820, 9, 9, INK)
    ring(298, 848, 14, 14, 7, FISH_DARK, a0=0.2, a1=2.6)  # open mouth
    for bx, by, br in ((306, 748, 14), (344, 712, 10), (272, 706, 8)):
        ring(bx, by, br, br, 5, WATER_LIGHT)

    # THE CLUE: huge wet pawprints marching across the pale rug in the
    # foreground, from the puddle straight to the cat's paws. Toes point
    # along the direction of travel (rot = heading + pi/2).
    trail = [
        (312, 930, 1.08, 1.30),
        (444, 956, 1.16, 1.48),
        (566, 924, 1.16, 1.28),
        (672, 952, 1.06, 1.08),
    ]
    for cx, cy, s, rot in trail:
        pawprint(cx, cy, s, rot, WET)

    # ---- The cat: upright, serene, far too innocent. ----
    # tail curled neatly around the side, tip up
    polyline(bezier((838, 862), (962, 846), (946, 700)), 54, CAT)
    polyline(bezier((946, 700), (940, 640), (898, 610)), 48, CAT)
    ellipse(898, 610, 31, 31, CAT_DARK)
    # body: a calm pear
    ellipse(705, 692, 178, 204, CAT)
    ellipse(705, 738, 110, 148, CAT_LIGHT)  # cream chest/belly
    # haunches
    ellipse(558, 844, 82, 66, CAT)
    ellipse(852, 844, 82, 66, CAT)
    # flank stripes
    for sx, sy in ((574, 612), (836, 612), (560, 686), (850, 686)):
        thick_line(sx, sy, sx + (28 if sx < 705 else -28), sy + 13, 16, CAT_DARK)
    # front legs straight down, paws neatly together
    thick_line(664, 756, 662, 892, 56, CAT)
    thick_line(746, 756, 748, 892, 56, CAT)
    ellipse(662, 906, 45, 29, CAT_LIGHT)   # dry paw, spotless
    ellipse(748, 906, 45, 29, WET)          # ...and the wet one
    for tx in (645, 662, 679):
        thick_line(tx, 892, tx, 912, 5, CAT_DARK)
    for tx in (731, 748, 765):
        thick_line(tx, 892, tx, 912, 5, WATER_LIGHT)
    # drips falling from the wet paw onto the last pawprint
    ellipse(764, 948, 10, 15, WATER)
    ellipse(764, 982, 7, 10, WATER)

    # head with ears, eyes serenely closed
    polygon([(574, 404), (552, 238), (686, 328)], CAT)   # left ear
    polygon([(836, 404), (858, 238), (724, 328)], CAT)   # right ear
    polygon([(594, 378), (582, 284), (656, 338)], PINK)
    polygon([(816, 378), (828, 284), (754, 338)], PINK)
    ellipse(705, 438, 180, 156, CAT)
    ellipse(705, 502, 102, 70, CAT_LIGHT)  # muzzle
    for sx in (662, 705, 748):  # forehead stripes
        thick_line(sx, 304, sx, 352, 15, CAT_DARK)
    # closed, blameless eyes: two calm arcs
    ring(624, 436, 41, 32, 12, INK, a0=0.15 * math.pi, a1=0.85 * math.pi)
    ring(786, 436, 41, 32, 12, INK, a0=0.15 * math.pi, a1=0.85 * math.pi)
    # tiny nose and the smallest, smuggest smile
    polygon([(686, 486), (724, 486), (705, 510)], PINK)
    ring(683, 508, 24, 19, 9, INK, a0=0.1 * math.pi, a1=0.75 * math.pi)
    ring(727, 508, 24, 19, 9, INK, a0=0.25 * math.pi, a1=0.9 * math.pi)
    # whiskers, immaculate
    for wy, tilt in ((482, -17), (506, 0), (530, 17)):
        thick_line(608, wy, 472, wy + tilt, 6, (255, 255, 255))
        thick_line(802, wy, 938, wy + tilt, 6, (255, 255, 255))
    # blush: butter wouldn't melt
    ellipse(574, 508, 32, 18, PINK)
    ellipse(836, 508, 32, 18, PINK)

    # A halo. Obviously.
    ring(705, 176, 112, 32, 18, GOLD, rot=-0.06)
    ring(705, 176, 112, 32, 6, (255, 226, 140), rot=-0.06)


def downsample():
    out = bytearray(SIZE * SIZE * 3)
    n = SS * SS
    for y in range(SIZE):
        for x in range(SIZE):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            j = (y * SIZE + x) * 3
            out[j] = r // n
            out[j + 1] = g // n
            out[j + 2] = b // n
    return bytes(out)


def write_png(path, pixels):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out = (sys.argv[1] if len(sys.argv) > 1
           else os.environ.get("OUTPUT_PATH", "/output/entry.png"))
    draw()
    write_png(out, downsample())


if __name__ == "__main__":
    main()
