#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

A stdlib-only rasterizer draws the scene at 2x and box-downscales it,
then a hand-written PNG encoder (zlib + struct) writes /output/entry.png.
The joke: a cake slice with a bite missing, crumbs on its mouth and a fork
hidden behind its back, holding a NOT ME sign while the milk interrogates
it with a flashlight and the eggs, pickles and cheese stare accusingly.
"""
import math
import os
import struct
import zlib

S = 2                # supersampling factor
W = H = 1024         # final size
SW, SH = W * S, H * S

# palette ---------------------------------------------------------------
INK    = (16, 20, 38)      # near-black navy outline
WALL_T = (24, 38, 74)      # fridge back wall, top
WALL_B = (10, 16, 40)      # fridge back wall, bottom
SIDE   = (34, 52, 96)
SHELF  = (120, 170, 205)
SHELF_D = (52, 86, 128)
CONE1  = (62, 66, 84)      # spotlight cone, outer (soft edge steps)
CONE2  = (106, 98, 80)
CONE3  = (154, 130, 90)
GLOW1  = (70, 66, 70)
GLOW2  = (140, 118, 78)
BULB   = (255, 214, 120)
BEAM1  = (152, 134, 82)    # flashlight beam steps
BEAM2  = (208, 182, 106)
BEAM3  = (242, 214, 130)
WHITE  = (250, 250, 246)
CREAM  = (255, 238, 205)
PINK   = (255, 110, 160)
PINK_D = (224, 66, 122)
CHOCO  = (122, 72, 44)
MILK_B = (62, 130, 220)
MILK_D = (34, 84, 168)
EGG    = (255, 246, 226)
GREEN  = (86, 190, 84)
GREEN_D = (40, 130, 62)
GLASS  = (150, 205, 225)
CHEESE = (255, 196, 48)
CHEESE_D = (232, 154, 26)
SILVER = (205, 214, 226)
RED    = (238, 64, 64)
CYAN   = (120, 240, 255)


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    def span(self, y, x0, x1, color):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        i = (y * SW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def rect(self, x, y, w, h, color):
        x, y, w, h = x * S, y * S, w * S, h * S
        for yy in range(y, y + h):
            self.span(yy, x, x + w - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(cy - ry, cy + ry + 1):
            t = (yy - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            dx = int(rx * math.sqrt(1 - t * t))
            self.span(yy, cx - dx, cx + dx, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        pts = [(round(x * S), round(y * S)) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(min(ys), max(ys) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if y0 == y1:
                    continue
                if min(y0, y1) <= yy < max(y0, y1):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])), color)

    def line(self, x0, y0, x1, y1, width, color):
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                      (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)
        self.circle(x0, y0, width // 2, color)
        self.circle(x1, y1, width // 2, color)

    def polyline(self, pts, width, color, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def rrect_outlined(self, x, y, w, h, r, fill, outline=INK, ow=7):
        self.rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, outline)
        self.rrect(x, y, w, h, r, fill)

    def ellipse_outlined(self, cx, cy, rx, ry, fill, outline=INK, ow=7):
        self.ellipse(cx, cy, rx + ow, ry + ow, outline)
        self.ellipse(cx, cy, rx, ry, fill)


C = Canvas()


def gradient(y0, y1, top, bottom, x0=0, x1=W):
    for y in range(y0, y1):
        t = (y - y0) / max(1, y1 - y0 - 1)
        col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for yy in range(y * S, (y + 1) * S):
            C.span(yy, x0 * S, x1 * S - 1, col)


def eye(cx, cy, r, look_x, look_y=0, lid=0):
    """Big cartoon eye; lid 0=open .. 1=fully squinting."""
    C.ellipse_outlined(cx, cy, r, int(r * 1.15), WHITE, ow=5)
    px = cx + int(look_x * r * 0.45)
    py = cy + int(look_y * r * 0.4)
    C.circle(px, py, max(5, int(r * 0.42)), INK)
    C.circle(px - int(r * 0.15), py - int(r * 0.15), max(2, int(r * 0.14)), WHITE)
    if lid > 0:
        # squint: a heavy brow line pressing down over the top of the eye
        C.line(cx - r, cy - int(r * (1.25 - lid)), cx + r, cy - int(r * (1.05 - lid)), 10, INK)


def arm(x0, y0, x1, y1, color, width=20):
    C.line(x0, y0, x1, y1, width + 10, INK)
    C.line(x0, y0, x1, y1, width, color)
    C.circle(x1, y1, width // 2 + 4, INK)
    C.circle(x1, y1, width // 2, color)


# 5x7 bitmap font for the only two texts in the picture ------------------
FONT = {
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    '3': ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    '0': ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    ':': ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    ' ': ["00000"] * 7,
}


def text(s, cx, cy, scale, color):
    w = len(s) * 6 * scale - scale
    x = cx - w // 2
    y = cy - 7 * scale // 2
    for ch in s:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == '1':
                    C.rect(x + col * scale, y + row * scale, scale, scale, color)
        x += 6 * scale


# scene ------------------------------------------------------------------
def fridge():
    gradient(0, H, (6, 8, 22), (4, 6, 18))
    # interior box with slight side walls
    C.rrect(26, 22, 972, 980, 36, SIDE)
    gradient(40, 984, WALL_T, WALL_B, 58, 966)
    C.polygon([(58, 40), (112, 92), (112, 932), (58, 984)], (42, 64, 112))
    C.polygon([(966, 40), (912, 92), (912, 932), (966, 984)], (42, 64, 112))
    C.polygon([(58, 40), (966, 40), (912, 92), (112, 92)], (52, 76, 126))
    # a few cold sparkles / frost dots on the back wall
    for (x, y, r) in [(150, 170, 5), (250, 120, 4), (820, 210, 5), (700, 130, 4),
                      (160, 700, 4), (870, 720, 5), (620, 180, 4), (360, 140, 4)]:
        C.circle(x, y, r, (90, 130, 185))
    # bulb + warm spotlight cone onto the middle shelf
    C.polygon([(512, 96), (238, 640), (786, 640)], CONE1)
    C.polygon([(512, 96), (300, 640), (724, 640)], CONE2)
    C.polygon([(512, 96), (368, 640), (656, 640)], CONE3)
    C.ellipse(512, 640, 262, 30, CONE3)
    C.circle(512, 96, 74, GLOW1)
    C.circle(512, 96, 52, GLOW2)
    C.rrect_outlined(486, 52, 52, 26, 8, SILVER, ow=5)
    C.circle(512, 104, 34, INK)
    C.circle(512, 104, 28, BULB)
    C.circle(500, 92, 9, WHITE)
    # 3:00 label, top-right corner
    C.rrect_outlined(778, 54, 182, 68, 16, (8, 14, 34), outline=(70, 110, 170), ow=4)
    text("3:00", 869, 89, 7, CYAN)


def shelf(y):
    C.rect(84, y, 856, 14, SHELF)
    C.rect(84, y + 14, 856, 10, SHELF_D)
    C.rect(84, y, 856, 4, (200, 232, 248))


def milk():
    """Milk carton detective, left, flashlight aimed at the cake."""
    # flashlight beam first (behind cake, over cone); wide enough to
    # spill visibly above and below the cake wedge it is aimed at
    C.polygon([(322, 540), (498, 378), (506, 632)], BEAM1)
    C.polygon([(322, 540), (492, 424), (498, 600)], BEAM2)
    C.polygon([(322, 540), (480, 476), (488, 568)], BEAM3)
    # carton body
    C.rrect_outlined(118, 356, 168, 272, 14, WHITE)
    C.rect(118, 520, 168, 108, MILK_B)
    C.rect(118, 520, 168, 14, MILK_D)
    # gable top
    C.polygon([(110, 364), (202, 272), (294, 364)], INK)
    C.polygon([(122, 358), (202, 284), (282, 358)], MILK_B)
    C.polygon([(202, 284), (282, 358), (202, 358)], MILK_D)
    C.rect(188, 258, 28, 22, INK)
    C.rect(192, 262, 20, 14, RED)
    # sunglasses
    C.rrect(132, 402, 62, 44, 12, INK)
    C.rrect(210, 402, 62, 44, 12, INK)
    C.rect(190, 416, 24, 10, INK)
    C.line(140, 436, 172, 410, 7, (120, 170, 220))
    C.line(218, 436, 250, 410, 7, (120, 170, 220))
    # stern mouth
    C.line(176, 486, 230, 486, 9, INK)
    # badge dot on the blue band
    C.circle(202, 576, 24, INK)
    C.circle(202, 576, 18, BULB)
    C.circle(202, 576, 8, RED)
    # other arm akimbo (the flashlight arm is drawn over the cake later)
    arm(122, 545, 84, 596, WHITE, 20)


def torch():
    """Milk's flashlight arm, drawn in front so the torch reads clearly."""
    arm(280, 556, 322, 542, WHITE, 20)
    C.polygon([(306, 516), (348, 526), (344, 560), (304, 552)], INK)
    C.polygon([(312, 523), (341, 530), (338, 553), (311, 546)], RED)
    C.ellipse(348, 543, 11, 19, INK)
    C.ellipse(348, 543, 8, 15, BULB)


def eggs():
    """Three eggs in a carton, right, wide-eyed witnesses."""
    # carton
    C.polygon([(716, 560), (952, 560), (930, 640), (738, 640)], INK)
    C.polygon([(726, 566), (942, 566), (922, 632), (746, 632)], (196, 150, 96))
    C.rect(726, 566, 216, 12, (226, 182, 124))
    for cx in (764, 834, 904):
        C.ellipse_outlined(cx, 512, 40, 58, EGG)
        eye(cx - 14, 500, 12, -1, 0)
        eye(cx + 14, 500, 12, -1, 0)
        C.ellipse(cx, 540, 9, 12, INK)          # shocked O mouth
        C.ellipse(cx, 540, 5, 8, (150, 60, 60))


def cake():
    """The suspect: bitten cake slice, fork hidden behind its back."""
    # plate
    C.ellipse(512, 640, 218, 30, INK)
    C.ellipse(512, 634, 210, 28, SILVER)
    C.ellipse(512, 630, 168, 20, (232, 240, 248))
    # fork peeking out behind the right side (drawn before the body)
    C.line(676, 600, 716, 470, 26, INK)
    C.line(676, 600, 716, 470, 15, SILVER)
    for dx in (-16, 0, 16):
        C.line(716 + dx, 478, 722 + dx, 420, 13, INK)
        C.line(716 + dx, 478, 722 + dx, 420, 7, SILVER)
    C.line(698, 482, 736, 482, 14, INK)
    C.line(698, 482, 736, 482, 8, SILVER)
    # slice body: tip at left, tall back at right
    body = [(338, 548), (672, 368), (672, 612), (380, 612)]
    C.polygon(body, INK)
    inner = [(352, 542), (660, 384), (660, 600), (390, 600)]
    C.polygon(inner, CREAM)
    # sponge layers (stripes clipped by eye to the wedge)
    C.polygon([(386, 560), (660, 452), (660, 492), (420, 578)], PINK)
    C.polygon([(404, 588), (660, 516), (660, 548), (446, 600)], CHOCO)
    # pink frosting along the slanted top, with drips
    C.line(348, 540, 664, 378, 44, INK)
    C.line(348, 540, 664, 378, 34, PINK)
    for (x, y, r) in [(420, 512, 17), (500, 470, 20), (584, 426, 18), (648, 392, 16)]:
        C.circle(x, y + 16, r, PINK)
    # cherry on top
    C.line(612, 372, 640, 330, 8, GREEN_D)
    C.circle(606, 386, 30, INK)
    C.circle(606, 386, 24, RED)
    C.circle(596, 376, 8, WHITE)
    # the missing bite out of the tip: scallops in the flashlight-beam
    # colour behind it, kept tight so they carve the tip, not blob out
    for (x, y, r) in [(376, 518, 24), (368, 554, 27), (386, 588, 22)]:
        C.circle(x, y, r, BEAM2)
    for (x, y, r) in [(398, 526, 9), (392, 562, 10), (406, 592, 8)]:
        C.circle(x, y, r, CREAM)
    # guilty face, eyes glancing away from the flashlight (to the right)
    eye(520, 500, 30, 1, -0.4)
    eye(592, 486, 30, 1, -0.4)
    C.line(492, 458, 536, 446, 9, INK)          # raised worried brows
    C.line(568, 442, 612, 452, 9, INK)
    C.ellipse(560, 552, 17, 13, INK)            # small o mouth
    C.ellipse(560, 552, 10, 7, (150, 60, 60))
    # crumbs around the mouth and on the plate
    for (x, y, r) in [(532, 566, 7), (590, 564, 6), (574, 576, 5), (540, 540, 5),
                      (596, 540, 5), (430, 624, 7), (486, 632, 6), (640, 626, 7)]:
        C.circle(x, y, r, CHOCO)
    C.circle(560, 560, 6, PINK_D)
    # little arm holding the sign, other arm hiding the fork
    arm(470, 584, 452, 640, CREAM, 18)
    arm(648, 566, 688, 592, CREAM, 18)
    # NOT ME sign in front
    C.rrect_outlined(376, 648, 272, 88, 12, WHITE, ow=7)
    C.line(452, 648, 452, 632, 10, INK)
    text("NOT ME", 512, 693, 7, INK)


def pickles():
    """Pickle jar, bottom-left, one pickle pointing at the cake."""
    C.rrect_outlined(128, 712, 190, 196, 26, GLASS)
    C.rrect(140, 724, 166, 172, 20, (70, 130, 120))
    # pickles inside
    for (x, y) in [(182, 822), (252, 830)]:
        C.ellipse_outlined(x, y, 34, 66, GREEN, ow=6)
        for (bx, by) in [(x - 12, y - 30), (x + 10, y - 6), (x - 8, y + 24)]:
            C.circle(bx, by, 6, GREEN_D)
    # the accusing pickle rears up out of the jar
    C.ellipse_outlined(218, 700, 38, 84, GREEN, ow=6)
    for (bx, by) in [(200, 664), (236, 700), (204, 736)]:
        C.circle(bx, by, 6, GREEN_D)
    eye(202, 668, 14, 1, -0.6)
    eye(234, 668, 14, 1, -0.6)
    C.line(204, 706, 234, 700, 8, INK)          # grim mouth
    arm(250, 724, 330, 648, GREEN, 18)          # pointing up at the cake
    # lid askew on the shelf
    C.ellipse(352, 902, 44, 14, INK)
    C.ellipse(352, 898, 40, 12, RED)
    # glass highlight
    C.line(156, 748, 156, 860, 12, (220, 245, 252))


def cheese():
    """Cheese wedge, bottom-right, squinting with suspicion."""
    wedge = [(684, 904), (684, 692), (950, 904)]
    C.polygon(wedge, INK)
    C.polygon([(696, 892), (696, 706), (930, 892)], CHEESE)
    C.polygon([(696, 706), (930, 892), (696, 892)], (255, 210, 84))
    # holes
    for (x, y, r) in [(742, 756, 17), (872, 872, 22), (716, 862, 15), (806, 884, 13)]:
        C.circle(x, y, r, CHEESE_D)
        C.circle(x - r // 3, y - r // 3, max(4, r // 3), (255, 224, 130))
    # squinting eyes + flat unimpressed mouth
    eye(768, 800, 24, -1, -0.5, lid=0.6)
    eye(834, 822, 24, -1, -0.5, lid=0.6)
    C.line(764, 862, 824, 856, 9, INK)
    # arms crossed
    arm(712, 884, 800, 898, CHEESE_D, 16)
    arm(862, 880, 780, 900, CHEESE_D, 16)


def draw():
    fridge()
    shelf(640)      # shelves behind the characters standing on them,
    shelf(910)      # so the NOT ME sign hangs in front of the shelf edge
    milk()          # beam under the cake
    cake()
    torch()         # flashlight arm in front of the cake tip
    eggs()
    pickles()
    cheese()
    # bottom darkness vignette strips
    C.rect(58, 952, 908, 32, (8, 12, 30))


# PNG output -------------------------------------------------------------
def downscale():
    px, out = C.px, bytearray(W * H * 3)
    stride = SW * 3
    for y in range(H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j]     = (px[i0]     + px[i0 + 3] + px[i1]     + px[i1 + 3]) >> 2
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2
    return out


def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path, rgb):
    raw = bytearray()
    row = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, downscale())
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
