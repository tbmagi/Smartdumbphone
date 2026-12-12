"""Smooth round shapes and icons for the window, drawn as PNG images in plain Python.

Tk draws canvas shapes without anti-aliasing, so circles and rounded corners look jagged.
Here every shape is described by its signed distance: for a point, how many pixels it lies
outside the shape's edge (negative inside). A pixel is covered by the part of it that lies
inside, which gives soft edges. The result is a PNG with transparency, which Tk shows
blended over whatever is behind it.

Coordinates are in pixels with y pointing down. Angles are in degrees, 0 pointing right
and growing clockwise on screen.
"""

import math
import struct
import zlib


def png(width, height, layers):
    """A PNG image. layers is a list of (color '#rrggbb', distance(x, y)), painted in order."""
    paint = [(_rgb(color), distance) for color, distance in layers]
    raw = bytearray()
    for row in range(height):
        raw.append(0)  # PNG filter type for this row: none
        y = row + 0.5
        for column in range(width):
            x = column + 0.5
            red = green = blue = alpha = 0.0
            for (r, g, b), distance in paint:
                cover = 0.5 - distance(x, y)
                if cover <= 0.0:
                    continue
                if cover >= 1.0:
                    red, green, blue, alpha = r, g, b, 1.0
                    continue
                # This layer, with opacity 'cover', over what is already there.
                below = alpha * (1.0 - cover)
                alpha = cover + below
                red = (r * cover + red * below) / alpha
                green = (g * cover + green * below) / alpha
                blue = (b * cover + blue * below) / alpha
            raw += bytes((int(red + 0.5), int(green + 0.5), int(blue + 0.5), int(alpha * 255 + 0.5)))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8 bits, RGBA
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(bytes(raw))) + _chunk(b"IEND", b"")


# ----- Shapes -----

def circle(cx, cy, r):
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def rounded_rect(x0, y0, x1, y1, r):
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    hx, hy = (x1 - x0) / 2.0 - r, (y1 - y0) / 2.0 - r

    def distance(x, y):
        qx = abs(x - cx) - hx
        qy = abs(y - cy) - hy
        return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r

    return distance


def outline(shape, width):
    """The edge of a shape as a line of the given width."""
    half = width / 2.0
    return lambda x, y: abs(shape(x, y)) - half


def segment(x0, y0, x1, y1, width):
    """A straight line with round ends."""
    dx, dy = x1 - x0, y1 - y0
    length2 = dx * dx + dy * dy or 1e-9
    half = width / 2.0

    def distance(x, y):
        t = ((x - x0) * dx + (y - y0) * dy) / length2
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        return math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)) - half

    return distance


def arc(cx, cy, r, start, end, width):
    """Part of a circle's edge, clockwise from angle start to end, with round ends."""
    a0 = math.radians(start)
    sweep = math.radians(end - start)
    ends = [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in (a0, a0 + sweep)]
    half = width / 2.0

    def distance(x, y):
        dx, dy = x - cx, y - cy
        if (math.atan2(dy, dx) - a0) % (2 * math.pi) <= sweep:
            return abs(math.hypot(dx, dy) - r) - half
        return min(math.hypot(x - ex, y - ey) for ex, ey in ends) - half

    return distance


def union(*shapes):
    def distance(x, y):
        return min(shape(x, y) for shape in shapes)

    return distance


# ----- Icons, drawn on a 24 x 24 grid like common line icons -----

def icon(name, size, left=0.0, top=0.0, stroke=2.0):
    """The icon's shape, scaled to size pixels, with its top-left corner at (left, top)."""
    k = size / 24.0
    w = stroke * k

    def p(u, v):
        return left + u * k, top + v * k

    def line(u0, v0, u1, v1):
        return segment(*p(u0, v0), *p(u1, v1), w)

    if name in ("lock", "unlock"):
        parts = [outline(rounded_rect(*p(5, 11), *p(19, 21), 2 * k), w), line(8, 11, 8, 7)]
        if name == "lock":
            parts += [arc(*p(12, 7), 4 * k, 180, 360, w), line(16, 7, 16, 11)]
        else:
            parts.append(arc(*p(12, 7), 4 * k, 180, 333, w))
        return union(*parts)
    if name == "refresh":
        return union(arc(*p(12, 12), 8 * k, 0, 315, w), line(20, 4, 20, 8), line(20, 8, 16, 8))
    if name == "more":
        return union(*(circle(*p(u, 12), 2 * k) for u in (5, 12, 19)))
    if name == "search":
        return union(outline(circle(*p(11, 11), 7 * k), w), line(20, 20, 16, 16))
    if name == "shield":
        points = [(12, 3), (19, 6), (19, 11), (17.5, 15.5), (12, 20.5), (6.5, 15.5), (5, 11), (5, 6)]
        return union(*(line(*a, *b) for a, b in zip(points, points[1:] + points[:1])))
    raise ValueError("unknown icon: %s" % name)


def _rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
