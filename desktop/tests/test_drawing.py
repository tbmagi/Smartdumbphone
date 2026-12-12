import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from smartdumbphone import drawing  # noqa: E402


def pixels(data):
    """Decodes the PNGs drawing.png makes (RGBA, no filters) into rows of (r, g, b, a)."""
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    pos, chunks = 8, {}
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunks[kind] = data[pos + 8:pos + 8 + length]
        pos += 12 + length
    width, height = struct.unpack(">II", chunks[b"IHDR"][:8])
    raw = zlib.decompress(chunks[b"IDAT"])
    stride = 1 + width * 4
    return [[tuple(raw[y * stride + 1 + x * 4:y * stride + 5 + x * 4]) for x in range(width)] for y in range(height)]


class DrawingTest(unittest.TestCase):
    def test_circle_is_solid_inside_clear_outside_and_soft_at_the_edge(self):
        image = pixels(drawing.png(20, 20, [("#1b7f4b", drawing.circle(10, 10, 9))]))
        self.assertEqual(image[10][10], (0x1B, 0x7F, 0x4B, 255))
        self.assertEqual(image[0][0][3], 0)
        edge = [image[10][x][3] for x in range(20)]
        self.assertTrue(any(0 < a < 255 for a in edge))

    def test_later_layers_paint_over_earlier(self):
        image = pixels(drawing.png(10, 10, [("#000000", drawing.circle(5, 5, 5)), ("#ffffff", drawing.circle(5, 5, 2))]))
        self.assertEqual(image[5][5], (255, 255, 255, 255))
        self.assertEqual(image[5][1], (0, 0, 0, 255))

    def test_icons(self):
        for name in ("lock", "unlock", "refresh", "more", "search", "shield"):
            image = pixels(drawing.png(24, 24, [("#ffffff", drawing.icon(name, 24))]))
            self.assertTrue(any(a == 255 for row in image for (_, _, _, a) in row), name)
        with self.assertRaises(ValueError):
            drawing.icon("nothing", 24)

    def test_open_lock_differs_from_closed(self):
        closed = pixels(drawing.png(24, 24, [("#ffffff", drawing.icon("lock", 24))]))
        opened = pixels(drawing.png(24, 24, [("#ffffff", drawing.icon("unlock", 24))]))
        # The shackle's right leg is only there on the closed lock.
        self.assertGreater(closed[9][16][3], 200)
        self.assertLess(opened[9][16][3], 50)


if __name__ == "__main__":
    unittest.main()
