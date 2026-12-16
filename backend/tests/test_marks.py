"""marks.py: the numbers drawn on Fast urPal's frames and the cross on its close-ups, without an image library."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import marks


def grey(width=60, height=40):
    return marks.encode(width, height, bytearray(b"\x80" * width * height * 3))


class Marks(unittest.TestCase):
    def test_a_picture_survives_being_read_and_written_back(self):
        width, height, pixels = marks.decode(grey())
        self.assertEqual((width, height, len(pixels)), (60, 40, 60 * 40 * 3))
        self.assertEqual(marks.encode(width, height, pixels), grey())

    def test_a_number_is_drawn_in_black_on_yellow_at_its_corner(self):
        width, height, pixels = marks.decode(marks.numbered(grey(), [(12, 500, 500)]))
        at = lambda x, y: bytes(pixels[(y * width + x) * 3:(y * width + x) * 3 + 3])  # noqa: E731
        self.assertEqual(at(30, 20), bytes(marks.BACK))  # the box's corner
        inked = {at(x, y) for x in range(30, 30 + marks.label_size("12")[0]) for y in range(20, 20 + marks.label_size("12")[1])}
        self.assertIn(bytes(marks.INK), inked)
        self.assertEqual(at(5, 5), b"\x80\x80\x80")  # the rest is untouched

    def test_a_number_at_the_edge_stays_inside_the_frame(self):
        width, height, pixels = marks.decode(marks.numbered(grey(), [(99, 1000, 1000)]))
        w, h = marks.label_size("99")
        self.assertEqual(bytes(pixels[((height - 1) * width + width - 1) * 3:][:3]), bytes(marks.BACK))

    def test_the_cross_marks_the_guess(self):
        width, height, pixels = marks.decode(marks.crossed(grey(), 500, 500))
        self.assertEqual(bytes(pixels[(20 * width + 30) * 3:(20 * width + 30) * 3 + 3]), bytes(marks.CROSS))

    def test_a_picture_it_cant_read_is_refused_not_mangled(self):
        with self.assertRaises(ValueError):
            marks.decode(b"png")


if __name__ == "__main__":
    unittest.main()
