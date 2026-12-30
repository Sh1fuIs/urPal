"""The line of a way through a drawn plan or maze: round the walls, through the openings, in few straight pieces; on plans of other shapes and colours than the one it was first needed for."""
import contextlib
import sys
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import numpy as np
    import route
except ImportError:
    raise unittest.SkipTest("numpy comes with the app, not with this Python") from None

import agent
import desktop_apps
import live_mode
import read_screen
from test_fast_mode import WINDOW, FastSetup, quiet


def plan(wide=600, high=400, ground=(255, 255, 255), wall=(20, 20, 20), thick=8, walls=(), things=()):
    """A drawing: a frame, walls as (x1, y1, x2, y2), things as (box, colour)."""
    picture = np.full((high, wide, 3), ground, np.uint8)
    for (x1, y1, x2, y2), colour in things:
        picture[y1:y2, x1:x2] = colour
    edge = [(20, 20, wide - 20, 20), (20, high - 20, wide - 20, high - 20), (20, 20, 20, high - 20), (wide - 20, 20, wide - 20, high - 20)]
    for x1, y1, x2, y2 in [*edge, *walls]:
        picture[max(0, y1 - thick // 2):y2 + thick // 2, max(0, x1 - thick // 2):x2 + thick // 2] = wall
    return picture


def goes_through(picture, corners, wall):
    """Whether a line through these corners has a spot in that colour."""
    for (x1, y1), (x2, y2) in zip(corners, corners[1:]):
        steps = int(max(abs(x2 - x1), abs(y2 - y1), 1))
        for n in range(steps + 1):
            if tuple(picture[round(y1 + (y2 - y1) * n / steps), round(x1 + (x2 - x1) * n / steps)]) == wall:
                return True
    return False


class TheLine(unittest.TestCase):
    def test_round_a_wall_through_its_opening(self):
        for colours in ({}, {"ground": (30, 40, 60), "wall": (220, 220, 200)}, {"ground": (250, 240, 215), "wall": (120, 60, 30), "thick": 12}):
            picture = plan(walls=[(300, 20, 300, 260)], **colours)  # open below
            corners, why = route.find(picture, (100, 80), (500, 80))
            self.assertEqual(why, "")
            self.assertFalse(goes_through(picture, corners, colours.get("wall", (20, 20, 20))), corners)
            self.assertLessEqual(len(corners), 5)
            self.assertLess(max(abs(corners[0][0] - 100), abs(corners[0][1] - 80), abs(corners[-1][0] - 500), abs(corners[-1][1] - 80)), 25)

    def test_a_straight_way_has_no_corner(self):
        corners, _ = route.find(plan(), (100, 200), (500, 200))
        self.assertEqual(len(corners), 2)

    def test_by_the_door_that_was_named(self):
        picture = plan(walls=[(300, 20, 300, 90), (300, 130, 300, 290), (300, 330, 300, 380)])  # two openings
        above, _ = route.find(picture, (100, 200), (500, 200), [(300, 110)])
        below, _ = route.find(picture, (100, 200), (500, 200), [(300, 310)])
        self.assertLess(min(y for _, y in above), 140)
        self.assertGreater(max(y for _, y in below), 280)

    def test_no_way_but_through_a_wall(self):
        corners, why = route.find(plan(walls=[(300, 20, 300, 380)]), (100, 200), (500, 200))
        self.assertEqual(corners, [])
        self.assertAlmostEqual(why[0], 300, delta=15)


class Walked(FastSetup):
    """The drag tool's "walk": the corners come from the picture, in the places of the window's frame."""
    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("draw the way from the front door to the study", quiet)
        self.picture, self.done = plan(walls=[(300, 20, 300, 260)]), []
        whole = np.zeros((400, 600, 4), np.uint8)
        whole[:, :, 2::-1] = self.picture
        self.task.marks_for, self.task.canvas = WINDOW, (100, 200, 700, 800)  # the drawing in a window of 1000 x 666
        for patcher in (patch.object(live_mode, "front_window", return_value=WINDOW), patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, round(y * 2 / 3))),
                        patch.object(read_screen, "grab", return_value=whole.tobytes()), patch.object(desktop_apps, "without_urpal", side_effect=lambda look, *a: look),
                        patch.object(live_mode.Task, "drag", side_effect=lambda where, args: self.done.append(args) or {"ok": True}), patch.object(agent, "log_line")):
            self.start(patcher)

    def test_corner_to_corner(self):
        result = self.task.drags("Paint", {"name": "way to the study", "walk": True, "x": 200, "y": 320, "to_x": 600, "to_y": 320})
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(len(self.done), 3)
        ends = [(d["x"], d["y"]) for d in self.done] + [(self.done[-1]["to_x"], self.done[-1]["to_y"])]
        self.assertEqual((ends[0], ends[-1]), ((200, 320), (600, 320)))
        self.assertFalse(goes_through(self.picture, [(x - 100, round((y - 200) * 2 / 3)) for x, y in ends], (20, 20, 20)), ends)
        for one, other in zip(self.done, self.done[1:]):
            self.assertEqual((one["to_x"], one["to_y"]), (other["x"], other["y"]))

    def test_the_others_stay_as_they_are(self):
        self.task.drags("Paint", {"name": "a box", "x": 200, "y": 320, "to_x": 250, "to_y": 380, "then": [{"walk": True, "x": 200, "y": 700, "to_x": 600, "to_y": 700}]})
        self.assertEqual((self.done[0]["to_x"], self.done[0]["to_y"], self.done[1]["name"]), (250, 380, "a box"))
        self.assertNotIn("walk", self.done[1])

    def test_no_way_there_is_said_and_nothing_is_drawn(self):
        shut = np.zeros((400, 600, 4), np.uint8)
        shut[:, :, 2::-1] = plan(walls=[(300, 20, 300, 380)])
        with patch.object(read_screen, "grab", return_value=shut.tobytes()):
            result = self.task.drags("Paint", {"name": "way", "walk": True, "x": 200, "y": 320, "to_x": 600, "to_y": 320})
        self.assertFalse(result["ok"])
        self.assertIn("doesn't go through a wall", result["error"])
        self.assertEqual(self.done, [])

    def test_a_photo_gets_the_line_as_it_was_given(self):
        noise = np.random.default_rng(1).integers(0, 255, (400, 600, 4), np.uint8)
        with contextlib.suppress(AssertionError), patch.object(read_screen, "grab", return_value=noise.tobytes()):
            self.task.drags("Paint", {"name": "way", "walk": True, "x": 200, "y": 320, "to_x": 600, "to_y": 320})
        self.assertEqual([(d["x"], d["to_x"]) for d in self.done], [(200, 600)])

    def asked(self, way):
        self.start(patch.object(live_mode.small_ask, "way_drawn", return_value=way))

    def written(self, *lines):
        self.start(patch.object(read_screen.READER, "start", return_value=SimpleNamespace(wait=lambda most: [list(line) for line in lines])))

    def test_corners_of_its_own_are_left_out_when_its_a_way(self):
        """Real (Dec 28): four corners by eye went out of the flat and into the wrong room, though the tool said twice that walk: true finds them."""
        self.asked(("Haustür", "Büro"))
        self.written()
        args = {"name": "Weg", "x": 200, "y": 320, "to_x": 600, "to_y": 320, "through": [{"x": 380, "y": 330}, {"x": 420, "y": 330}]}
        self.assertTrue(self.task.drags("Paint", args)["ok"])
        ends = [(d["x"], d["y"]) for d in self.done] + [(self.done[-1]["to_x"], self.done[-1]["to_y"])]
        self.assertEqual((ends[0], ends[-1]), ((200, 320), (600, 320)))
        self.assertFalse(goes_through(self.picture, [(x - 100, round((y - 200) * 2 / 3)) for x, y in ends], (20, 20, 20)), ends)

    def test_so_are_the_pieces_of_one_line(self):
        self.asked(("a", "b"))
        self.written()
        self.task.drags("Paint", {"name": "way", "x": 200, "y": 320, "to_x": 400, "to_y": 330, "then": [{"x": 402, "y": 331, "to_x": 600, "to_y": 320}]})
        ends = [(d["x"], d["y"]) for d in self.done] + [(self.done[-1]["to_x"], self.done[-1]["to_y"])]
        self.assertFalse(goes_through(self.picture, [(x - 100, round((y - 200) * 2 / 3)) for x, y in ends], (20, 20, 20)), ends)

    def test_a_straight_one_is_asked_about_once(self):
        self.asked(("porte", "bureau"))
        straight = {"name": "ligne", "x": 200, "y": 320, "to_x": 600, "to_y": 320}
        first = self.task.drags("Paint", dict(straight))
        self.assertFalse(first["ok"])
        self.assertIn("walk: true", first["error"])
        self.assertIn("bureau", first["error"])
        self.assertEqual(self.done, [])
        self.assertTrue(self.task.drags("Paint", dict(straight))["ok"])
        self.assertEqual([(d["x"], d["to_x"]) for d in self.done], [(200, 600)])

    def test_any_other_line_keeps_its_corners(self):
        self.asked(None)
        self.task.drags("Paint", {"name": "a zigzag", "x": 200, "y": 320, "to_x": 600, "to_y": 320, "through": [{"x": 380, "y": 700}]})
        self.assertEqual(self.done[0].get("through"), [{"x": 380, "y": 700}])

    def test_two_shapes_are_no_line(self):
        self.asked(("a", "b"))
        self.task.drags("Paint", {"name": "boxes", "x": 200, "y": 320, "to_x": 250, "to_y": 380, "then": [{"x": 500, "y": 320, "to_x": 550, "to_y": 380}]})
        self.assertEqual(len(self.done), 2)

    def test_an_end_goes_to_where_its_name_is_written(self):
        self.asked(("Haustür", "Büro oben"))
        self.written([("Haustür", (60, 60, 60, 16))], [("Büro", (440, 60, 40, 16))], [("oben", (442, 80, 36, 16))], [("Bad", (440, 340, 30, 16))])
        self.task.drags("Paint", {"name": "Weg", "walk": True, "x": 200, "y": 320, "to_x": 550, "to_y": 720})  # it ends in the bath
        self.assertAlmostEqual(self.done[-1]["to_x"], 560, delta=30)
        self.assertLess(self.done[-1]["to_y"], 400)
        self.assertEqual((self.done[0]["x"], self.done[0]["y"]), (200, 320))

    def test_a_name_thats_there_twice_says_nothing(self):
        read = [[("Zimmer", (10, 10, 50, 12)), ("Zimmer", (300, 200, 50, 12))], [("Zimmer", (100, 100, 50, 12)), ("2", (155, 100, 8, 12))], [("Bad", (10, 300, 30, 12))]]
        self.assertIsNone(live_mode.label_at(read, "Zimmer"))
        self.assertEqual(live_mode.label_at(read, "zimmer 2"), (132, 106))
        self.assertEqual(live_mode.label_at(read, "Bad"), (25, 306))
        self.assertIsNone(live_mode.label_at(read, "Zimmer 3"))
        self.assertIsNone(live_mode.label_at(read, ""))


if __name__ == "__main__":
    unittest.main()
