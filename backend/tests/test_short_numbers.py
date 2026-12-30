"""Short numbers in a drawing (Dec 28, measured on two PCs): of "40 %", "90" and "25 %" Windows' reader found only the first, and a window with a few straight words was read as tilted by 3 degrees, with
everything near its sides told 16 pixels too high or too low. Three sliders couldn't be set for that."""
import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import read_screen

WIDE, HIGH = 400, 300


def icon(left, top, right, bottom, name=read_screen.NO_WORDS, kind="icon"):
    return {"kind": kind, "name": name, "rect": (left + 1000, top + 500, right + 1000, bottom + 500), "x": round((left + right) * 500 / WIDE), "y": round((top + bottom) * 500 / HIGH), "size": (10, 10), "enabled": True, "read": (1, b"")}


class Told:
    """The reader: what it says is looked up by the width of the part it's given, before it was made bigger."""
    def __init__(self, says):
        self.says, self.asked = says, []

    def start(self, pixels, width, height):
        by = next(n for n in (2, 3) if not width % n and not height % n and (width // n, n) not in self.asked and (n == 3 or (width // 2, 2) not in self.asked))
        self.asked.append((width // by, by))
        assert len(pixels) == width * height * 4
        job = read_screen.Job()
        said = self.says.get((width // by, by), "")
        job.lines = [[(word, (0, 0, 1, 1)) for word in said.split()]] if said else []
        job.over.set()
        return job


class ShortNumbers(unittest.TestCase):
    def numbers(self, items, says):
        reading = read_screen.Reading(1, (1000, 500, WIDE, HIGH), bytes(n * 7 % 251 for n in range(WIDE * HIGH * 4)))
        read_screen.CLOSER.clear()
        self.reader = Told(says)
        with patch.object(read_screen, "READER", self.reader):
            return [(i["name"], i["x"], i["y"], i["rect"]) for i in read_screen.with_numbers(items, reading)]

    def test_digits_that_stand_apart_are_one_number(self):
        nine, five = icon(100, 100, 112, 120), icon(115, 100, 127, 120)
        got = self.numbers([nine, five], {(37, 2): "95"})
        self.assertEqual(got, [("95", 284, 367, (1100, 600, 1127, 620))])

    def test_a_number_and_what_its_counted_in(self):
        number, unit = icon(100, 100, 128, 120), icon(136, 100, 158, 120)
        self.assertEqual([g[0] for g in self.numbers([number, unit], {(68, 2): "40 0/0"})], ["40%"])
        got = self.numbers([number, unit], {(68, 3): "25 00", (38, 2): "25"})  # the whole of it isn't read as one: the part before the widest gap is
        self.assertEqual([g[0] for g in got], ["25"])
        self.assertEqual(got[0][3], (1100, 600, 1128, 620))

    def test_a_knob_a_little_further_off_stays(self):
        number, knob = icon(100, 100, 128, 120), icon(143, 100, 163, 120)
        self.assertEqual([g[0] for g in self.numbers([number, knob], {(38, 2): "25"})], ["25", read_screen.NO_WORDS])

    def test_a_picture_stays_one(self):
        bell, far = icon(100, 100, 120, 120), icon(300, 100, 320, 120)
        self.assertEqual([g[0] for g in self.numbers([bell, far], {(30, 2): "ooo", (30, 3): "o"})], [read_screen.NO_WORDS] * 2)

    def test_its_read_once(self):
        items = [icon(100, 100, 128, 120)]
        reading = read_screen.Reading(1, (1000, 500, WIDE, HIGH), bytes(WIDE * HIGH * 4))
        read_screen.CLOSER.clear()
        with patch.object(read_screen, "READER", Told({(38, 2): "90"})) as reader:
            for _ in range(3):
                self.assertEqual(read_screen.with_numbers(items, reading)[0]["name"], "90")
        self.assertEqual(reader.asked, [(38, 2)])

    def test_words_stay_as_they_are(self):
        words = [icon(10, 10, 90, 30, "Level 10", "words"), icon(10, 50, 60, 70, "40 %", "words"), icon(10, 90, 60, 110, "7:30", "words"), icon(200, 200, 260, 230, f"{read_screen.NO_WORDS}, white", "button")]
        self.assertEqual([g[0] for g in self.numbers(words, {})], ["Level 10", "40 %", "7:30", f"{read_screen.NO_WORDS}, white"])
        self.assertEqual(self.reader.asked, [])

    def test_one_at_the_edge(self):
        self.assertEqual([g[0] for g in self.numbers([icon(0, 0, 20, 20)], {(25, 2): "7"})], ["7"])

    def test_bigger(self):
        pixels = b"".join(bytes([n] * 4) for n in range(6))
        got, wide, high = read_screen.bigger(pixels, 3, 2, 2)
        self.assertEqual((wide, high), (6, 4))
        self.assertEqual([got[n * 4] for n in range(24)], [0, 0, 1, 1, 2, 2] * 2 + [3, 3, 4, 4, 5, 5] * 2)


class Tilted(unittest.TestCase):
    def test_a_word_goes_back_to_where_it_is(self):
        wide, high = 759, 511
        for angle in (3.4, -2.0, 11.0):
            for x, y in ((62, 15), (653, 131), (440, 279), (380, 255)):  # where a word's middle is
                across, down, turn = x - wide / 2, y - high / 2, math.radians(-angle)
                told = wide / 2 + across * math.cos(turn) - down * math.sin(turn), high / 2 + across * math.sin(turn) + down * math.cos(turn)
                left, top, w, h = read_screen.upright((told[0] - 20, told[1] - 9, 40, 18), wide, high, angle)
                self.assertAlmostEqual(left + w / 2, x, places=6)
                self.assertAlmostEqual(top + h / 2, y, places=6)

    def test_a_straight_one_stays(self):
        self.assertEqual(read_screen.upright((5.0, 6.0, 7.0, 8.0), 100, 100, 0.0), (5.0, 6.0, 7.0, 8.0))


if __name__ == "__main__":
    unittest.main()
