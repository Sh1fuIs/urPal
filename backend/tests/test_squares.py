"""A drawn board told in letters: squares that look the same get the same letter. Real, a maze: the model that looked at its picture put half of the walls one square off, and the way it worked out went into a wall at
the second step."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
except ImportError:  # only the app's own Python has it: run this file with that one
    raise unittest.SkipTest("no numpy in this Python") from None

import agent
import desktop_apps
import foresight
import squares
import window_set

HARBOUR = ("~~~~~~~~~~~~",
           "~..=..=...b~",
           "~.==.=.=.=.~",
           "~....=...=.~",
           "~=.=...=...~",
           "~.b=.=.==.=~",
           "~.==.=..=..~",
           "~..>.==...b~",
           "~~~~~~~~~~~~")
PAPER, INK = (236, 238, 240), (40, 60, 90)


def drawn(rows, size, at=(0, 0), window=None, colours=((214, 190, 140), (206, 182, 132))):
    """A picture of a board, each square drawn at its own fraction of a pixel as a scaled canvas does: (pixels, width, height)."""
    wide, high = window or (int(at[0] + size * len(rows[0]) + 40), int(at[1] + size * len(rows) + 40))
    picture = np.full((high, wide, 4), 255, np.uint8)
    picture[..., :3] = PAPER

    def box(x, y, a, b, c, d, colour):
        picture[round(y + b * size):round(y + d * size), round(x + a * size):round(x + c * size), :3] = colour
    for r, row in enumerate(rows):
        for c, sign in enumerate(row):
            x, y = at[0] + c * size, at[1] + r * size
            box(x, y, 0, 0, 1, 1, colours[(r + c) % 2 if len(colours) > 1 else 0])
            if sign == "~":
                box(x, y, 0, 0, 1, 1, (150, 90, 30)), box(x, y, .1, .3, .5, .42, (190, 130, 60)), box(x, y, .5, .7, .9, .82, (190, 130, 60))
            if sign == "=":
                box(x, y, 0, 0, 1, 1, (60, 70, 84)), box(x, y, 0, .45, 1, .55, (90, 104, 120))
            if sign == "b":
                box(x, y, .3, .3, .7, .7, (40, 40, 220))
            if sign == ">":
                box(x, y, .2, .25, .55, .75, (60, 160, 40)), box(x, y, .55, .4, .85, .6, (30, 110, 20))
            if sign.isdigit():  # a line around it, and a shape of its own for each
                box(x, y, 0, 0, 1, .03, INK), box(x, y, 0, 0, .03, 1, INK)
            if sign.isdigit() and sign != "0":
                for n in range(5):
                    if (int(sign) * 7 + 3) >> n & 1:
                        box(x, y, .2 + .12 * n, .2, .3 + .12 * n, .8, INK)
                box(x, y, .2, .2 + .06 * int(sign), .8, .27 + .06 * int(sign), INK)
    return picture.tobytes(), wide, high


def alike(rows, other):
    """Whether two boards are the same but for which letter stands for what."""
    pairs = {(a, b) for one, two in zip(rows, other) for a, b in zip(one, two)}
    return [len(row) for row in rows] == [len(row) for row in other] and len(rows) == len(other) and len(pairs) == len({a for a, _ in pairs}) == len({b for _, b in pairs})


def inner(board, rows):
    """The rows of the found board that belong to the drawn one: a row or column of what's around it may be told as well."""
    told = board.rows()
    return any(alike([row[c:c + len(rows[0])] for row in told[r:r + len(rows)]], rows) for r in range(len(told) - len(rows) + 1) for c in range(len(told[0]) - len(rows[0]) + 1))


class TheAppsOwnPython(unittest.TestCase):
    """Real: numpy is in backend/lib, where only a program of its own had looked, and all of a night's requests ran without their plan: "No module named 'numpy'"."""

    def test_numpy_is_found_where_the_app_has_it(self):
        backend, there = Path(squares.__file__).resolve().parent, Path(np.__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as room:
            for one in backend.glob("*.py"):
                shutil.copy(one, room)
            os.symlink(there, Path(room, "lib"), target_is_directory=True)
            say = ("import sys; sys.path = [sys.argv[1], *(p for p in sys.path if p and 'site-packages' not in p and 'dist-packages' not in p)]; import squares; "
                   "print('numpy' in sys.modules, squares.np.arange(3).sum())")
            got = subprocess.run([sys.executable, "-S", "-E", "-c", say, room], capture_output=True, text=True, cwd=room)
        self.assertEqual("True 3", got.stdout.strip(), got.stderr[-600:])

    def test_the_plan_is_made_without_it_too(self):
        said = []
        with patch.dict(sys.modules, {"squares": None}), patch.object(agent, "log_line", side_effect=said.append):
            self.assertEqual("", foresight.Ahead.on_squares(types.SimpleNamespace(boards={}, board_lock=threading.Lock()), 7, (b"", 1, 1)))
        self.assertIn("squares broke", said[0])


class Found(unittest.TestCase):
    def test_a_board_of_any_size_and_place(self):
        for size, at in ((24.0, (40, 30)), (31.37, (101.6, 77.2)), (56.0, (12, 90)), (48.83, (260.4, 33.7)), (92.6, (55, 41))):
            with self.subTest(size=size):
                board = squares.find(*drawn(HARBOUR, size, at, colours=((214, 190, 140),)))
                self.assertIsNotNone(board)
                self.assertAlmostEqual(board.size * board.step, size, delta=.1)
                self.assertTrue(inner(board, HARBOUR), board.rows())

    def test_a_small_one_in_a_large_window_with_other_things(self):
        pixels, wide, high = drawn(HARBOUR, 40.2, (610, 300), (1900, 1000), colours=((214, 190, 140),))
        picture = np.frombuffer(pixels, np.uint8).reshape(high, wide, 4).copy()
        picture[:70, :, :3] = (220, 224, 228)
        for n in range(16):  # a column of lines of text, and one of buttons
            picture[120 + n * 31:131 + n * 31, 30:180 + n * 37 % 90:3, :3] = INK
            if n < 9:
                picture[120 + n * 52:156 + n * 52, 1700:1850, :3] = (255, 255, 255)
        board = squares.find(picture.tobytes(), wide, high)
        self.assertTrue(board and inner(board, HARBOUR), board and board.rows())

    def test_numbers_in_a_field(self):
        rows = ("120340051", "003412000", "510003240", "000120403", "340005120", "021300004", "400021350", "052400013", "130045200")
        board = squares.find(*drawn(rows, 43.5, (70, 52), colours=((250, 250, 250),)))
        self.assertTrue(board and len({ch for row in board.rows() for ch in row}) <= 8, board and board.rows())

    def test_what_has_no_board(self):
        lines = np.full((900, 1400, 4), 255, np.uint8)
        for n in range(24):  # a page of text
            lines[60 + n * 33:72 + n * 33, 90:300 + (n * 173) % 900:4, :3] = INK
        self.assertIsNone(squares.find(lines.tobytes(), 1400, 900))
        self.assertIsNone(squares.find(np.full((700, 900, 4), 240, np.uint8).tobytes(), 900, 700))
        self.assertIsNone(squares.find(random.Random(3).randbytes(600 * 800 * 4), 800, 600))
        stripes = np.full((700, 900, 4), 240, np.uint8)  # a list: rows, but no columns
        stripes[::40, :, :3] = 90
        self.assertIsNone(squares.find(stripes.tobytes(), 900, 700))


class Watched(unittest.TestCase):
    def setUp(self):
        self.board = squares.find(*drawn(HARBOUR, 40, (60, 50), colours=((214, 190, 140),)))

    def after(self, key, rows, at=(0, 0)):
        pixels, wide, high = drawn(rows, 40, (60, 50), colours=((214, 190, 140),))
        picture = np.frombuffer(pixels, np.uint8).reshape(high, wide, 4)[at[1]:, at[0]:]
        return self.board.moved(key, picture.tobytes(), wide - at[0], high - at[1], at)

    def test_what_changed_after_a_key(self):
        moved = [*HARBOUR[:7], "~..=.==...b~", *HARBOUR[8:]]
        moved[7] = "~.>=.==...b~".replace("=", ".", 1)
        self.assertFalse(self.after("left", moved, (15, 20)), "a part of the window was grabbed")
        (key, changed, _), = self.board.film
        self.assertEqual((key, len(changed)), ("left", 2))
        (_, first, before, after), (_, second, was, now) = changed
        self.assertEqual((second - first, before, now), (1, after and self.board.names[0] if before == self.board.names[0] else before, before))
        self.assertEqual(was, after)  # the same figure, one square further
        self.assertIn(f"left: {changed[0][0] + 1},{changed[0][1] + 1} {before}>{after}", self.board.told((0, 0, 900, 600)))
        self.assertFalse(self.after("", moved))
        self.assertEqual(len(self.board.film), 1, "nothing happened in between")

    def test_another_part_of_it_comes_into_view(self):
        self.assertFalse(self.after("up", HARBOUR))
        self.assertTrue(self.after("up", HARBOUR[::-1][1:] + ("=.=.=.=.=.=.",)))
        self.assertIn("another part of it", self.board.told((0, 0, 900, 600)))

    def test_a_view_that_goes_along_with_every_step_doesnt_stop_each_key(self):
        views = [tuple(row[n:] + row[:n] for row in HARBOUR) for n in range(1, 5)]
        self.assertEqual([self.after("right", view) for view in views], [False] * 4)

    def test_whether_its_still_the_same_one(self):
        self.assertFalse(self.board.another(*drawn(HARBOUR, 40, (60, 50), colours=((214, 190, 140),))))
        self.assertTrue(self.board.another(*drawn(HARBOUR, 40, (75, 50), colours=((214, 190, 140),))))
        self.assertTrue(self.board.another(*drawn(HARBOUR, 40, (60, 50), (400, 300))))

    def test_where_a_square_is(self):
        told = self.board.told((0, 0, 560, 450))
        r, c = self.board.part[0], self.board.part[2]
        x, y = (self.board.left + (c + .5) * 40) / .56, (self.board.top + (r + .5) * 40) / .45
        self.assertIn(f"The middle of row 1, column 1 is at x {round(x)}, y {round(y)} of the picture, 0 to 1000; each column is {40 / .56:.1f} further across, each row {40 / .45:.1f} further down.", told)


class ToldAlong(unittest.TestCase):
    """The board goes along with the picture, and the keys that are watched make its film."""
    def ahead(self):
        with patch.object(foresight, "ON", False):
            ahead = foresight.Ahead("play it", 7)
        for patcher in (patch.object(window_set, "without_edge", side_effect=lambda hwnd, wide, high: (8, 0, wide - 16, high - 8)), patch.object(desktop_apps, "visible_rect", return_value=(108, 200, 520, 440)),
                        patch.object(agent, "log_line")):
            patcher.start()
            self.addCleanup(patcher.stop)
        return ahead

    def test_the_same_letters_from_one_time_to_the_next(self):
        ahead, shot = self.ahead(), drawn(HARBOUR, 40, (60, 50), colours=((214, 190, 140),))
        self.assertIsNone(ahead.watching(7, 0, 0, 10, 10), "nothing known yet")
        told = ahead.on_squares(7, shot)
        self.assertIn("row 1: ", told)
        board = ahead.boards[7][0]
        seen = ahead.watching(7, 120, 230, shot[1] - 20, shot[2] - 30)  # the part that's the drawing begins 12 and 30 further in, and the window's picture 8 before it can be seen
        picture = np.frombuffer(shot[0], np.uint8).reshape(shot[2], shot[1], 4)[30:, 20:]
        self.assertFalse(seen("up", picture.tobytes()))
        self.assertEqual(board.film[-1][:2], ("up", []))
        self.assertIn("\nup: ", ahead.on_squares(7, shot))
        self.assertIs(ahead.boards[7][0], board)

    def test_a_window_without_one(self):
        ahead = self.ahead()
        blank = np.full((400, 500, 4), 240, np.uint8).tobytes(), 500, 400
        self.assertEqual(ahead.on_squares(7, blank), "")
        self.assertIsNone(ahead.watching(7, 0, 0, 10, 10))
        with patch.object(squares, "find", side_effect=ValueError("no")):
            self.assertEqual(ahead.on_squares(8, blank), "")


if __name__ == "__main__":
    unittest.main()
