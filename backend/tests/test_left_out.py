"""A letter or a figure by itself beside other words, which Windows' own reader leaves out: "take  1" and "take  2" on a page's buttons were read as "take" and "take"."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import types
import unittest
from unittest.mock import patch

import left_out
import read_screen

np = left_out.np()
HIGH = 14


@unittest.skipIf(np is None, "numbers can't be loaded here")
class WhatStandsBesideTheWords(unittest.TestCase):
    def setUp(self):
        left_out.SEEN.clear()
        self.picture = np.full((200, 400, 4), 255, np.uint8)
        self.lines, self.looks = [], 0

    def letter(self, x, y, wide=8, high=HIGH):
        """A frame of 2 pixels: no letter's stroke is thicker."""
        self.picture[y:y + high, x:x + wide] = 30
        self.picture[y + 2:y + high - 2, x + 2:x + wide - 2] = 255

    def word(self, text, x, y, read=True):
        for n in range(len(text)):
            self.letter(x + n * 10, y)
        if read:
            self.lines.append([(text, (x, y, len(text) * 10 - 2, HIGH))])

    def filled(self, says):
        def read(pixels, wide, high):
            self.looks += 1
            self.assertEqual(len(pixels), wide * high * 4)
            return says
        return [[word for word, _ in line] for line in left_out.filled(self.lines, self.picture.tobytes(), 400, 200, read)]

    def test_a_figure_after_the_word_is_read_with_it(self):
        self.word("take", 40, 50)
        self.letter(94, 50)
        self.assertEqual(self.filled("take 1"), [["take", "1"]])
        self.assertEqual(self.lines, [[("take", (40, 50, 38, HIGH))]])  # what was read stays as it is
        self.assertEqual(left_out.filled(self.lines, self.picture.tobytes(), 400, 200, None)[0][1], ("1", (94, 50, 8, HIGH)))  # at its own place, and not read a second time
        self.assertEqual(self.looks, 1)

    def test_a_letter_before_it_too(self):
        self.letter(20, 50)
        self.word("nehmen", 45, 50)
        self.assertEqual(self.filled("Q nehmen"), [["Q", "nehmen"]])

    def test_small_words_are_made_big_enough(self):
        """Real: of a picture 30 pixels high the reader said nothing at all, of the same one 45 high "take 1": the page was shown smaller than in the first try, and no button got its figure."""
        for high in (8, 9, 12, 17, 30):
            with self.subTest(high=high):
                self.picture = np.full((200, 400, 4), 255, np.uint8)
                self.picture[50:50 + high, 40:80] = 30
                self.letter(80 + high, 50, max(5, high // 2), high)
                line = [("take", (40, 50, 40, high))]
                (_, side, box), = left_out.beside_words([line], self.picture)
                pixels, wide, tall = left_out.closer(self.picture, line, side, box)
                self.assertGreaterEqual(tall, 48)
                self.assertLessEqual(tall, 110)
                self.assertEqual(len(pixels), wide * tall * 4)

    def test_what_isnt_read_with_the_same_word_doesnt_count(self):
        for says in ("", "take", "lake 1", "1", "take ,", "take word"):
            self.setUp()
            self.word("take", 40, 50)
            self.letter(94, 50)
            self.assertEqual(self.filled(says), [["take"]], says)
            self.assertEqual(self.looks, 1)

    def test_a_reader_that_was_busy_is_asked_again(self):
        self.word("take", 40, 50)
        self.letter(94, 50)
        self.assertEqual(self.filled(None), [["take"]])
        self.assertEqual(self.filled("take 1"), [["take", "1"]])

    def test_nothing_is_looked_at_where_theres_no_letter(self):
        self.word("plain", 40, 20)  # nothing beside it
        self.word("open", 40, 50)
        self.picture[52:62, 94:104] = 30  # a full square, as an arrow or a dot is
        self.word("frame", 40, 80)
        self.picture[70:110, 100:102] = 30  # a line that goes on: the button's own
        self.word("two", 40, 120)
        self.word("words", 90, 120)  # read as words of their own
        self.word("far", 40, 160)
        self.letter(140, 160)
        self.assertEqual(self.filled("no"), [["plain"], ["open"], ["frame"], ["two"], ["words"], ["far"]])
        self.assertEqual(self.looks, 0)

    def test_at_most_so_many_are_looked_at(self):
        for n in range(20):
            self.word("ab", 10 + n % 5 * 78, 10 + n // 5 * 40)
            self.letter(42 + n % 5 * 78, 10 + n // 5 * 40, 8 if n % 2 else 7, 13 - n // 4)
        self.filled("ab 7")
        self.assertLessEqual(self.looks, left_out.MOST)

    def test_the_button_gets_its_whole_name(self):
        self.word("take", 40, 50)
        self.letter(94, 50)
        self.picture[40, 30:120] = self.picture[74, 30:120] = self.picture[40:75, 30] = self.picture[40:75, 119] = 30
        reader = types.SimpleNamespace(start=lambda pixels, wide, high: types.SimpleNamespace(late=False, wait=lambda most: [[("take", (0, 0, 9, 9)), ("2", (12, 0, 9, 9))]]))
        with patch.object(read_screen, "READER", reader):
            lines = read_screen.with_left_out(self.lines, self.picture.tobytes(), 400, 200)
        self.assertEqual([word for word, _ in lines[0]], ["take", "2"])

    def test_a_slip_leaves_what_was_read(self):
        self.word("take", 40, 50)
        with patch.object(left_out, "filled", side_effect=ValueError):
            self.assertIs(read_screen.with_left_out(self.lines, b"", 0, 0), self.lines)


if __name__ == "__main__":
    unittest.main()
