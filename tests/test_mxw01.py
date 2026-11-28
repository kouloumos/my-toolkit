#!/usr/bin/env python3
"""Unit tests for the MXW01 driver's pure parts (framing, row packing, image preparation)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "python_scripts"))

from PIL import Image  # noqa: E402

import mxw01  # noqa: E402


class TestProtocol(unittest.TestCase):
    """Control framing and checksums"""

    def test_crc8_is_smbus(self):
        self.assertEqual(mxw01.crc8(b""), 0x00)
        self.assertEqual(mxw01.crc8(b"\x5d"), 0x94)
        self.assertEqual(mxw01.crc8(b"123456789"), 0xF4)  # CRC-8/SMBUS check value

    def test_frame_layout(self):
        self.assertEqual(mxw01.frame(0xA2, bytes([0x5D])),
                         bytes([0x22, 0x21, 0xA2, 0x00, 0x01, 0x00, 0x5D, 0x94, 0xFF]))

    def test_frame_length_is_little_endian(self):
        self.assertEqual(mxw01.frame(0xA9, bytes(300))[4:6], bytes([0x2C, 0x01]))


class TestRows(unittest.TestCase):
    """Bitmap rows as the printer expects them"""

    def test_lsb_is_leftmost_dot(self):
        img = Image.new("1", (384, 2), 1)
        img.putpixel((0, 0), 0)
        img.putpixel((383, 1), 0)
        rows = mxw01.pack_rows(img)
        self.assertEqual(len(rows), 2 * 48)
        self.assertEqual(rows[0], 0x01)
        self.assertEqual(rows[48 + 47], 0x80)
        self.assertEqual(sum(rows), 0x01 + 0x80)

    def test_rejects_wrong_width(self):
        with self.assertRaises(ValueError):
            mxw01.pack_rows(Image.new("1", (400, 1), 1))


class TestPrepare(unittest.TestCase):
    """Turning arbitrary images into printable ones"""

    def test_rotate_90_is_clockwise(self):
        label = Image.new("1", (272, 384), 1)
        label.putpixel((0, 0), 0)  # top-left as read
        out = mxw01.prepare(label, rotate=90)
        self.assertEqual(out.size, (384, 272))
        self.assertEqual(out.mode, "1")
        self.assertEqual(out.getpixel((383, 0)), 0)  # lands at the row's right end, first line

    def test_refuses_to_scale_without_fit(self):
        with self.assertRaises(ValueError) as ctx:
            mxw01.prepare(Image.new("L", (400, 100), 255))
        self.assertIn("--fit", str(ctx.exception))

    def test_fit_scales_to_row_width_keeping_aspect(self):
        out = mxw01.prepare(Image.new("RGB", (768, 200), "white"), fit=True)
        self.assertEqual(out.size, (384, 100))

    def test_transparent_pixels_print_white(self):
        out = mxw01.prepare(Image.new("RGBA", (384, 4), (0, 0, 0, 0)))
        self.assertEqual(mxw01.pack_rows(out), bytes(4 * 48))


if __name__ == "__main__":
    unittest.main()
