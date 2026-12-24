"""What task 5 showed on the twentieth build (24 December 2026): the wrong blue picked by its name, black text called grey, an undo for that text that took the right blue away again, and a
second of waiting for each colour picked right after a tool."""
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import desktop_apps
import live_mode
import picture_facts
import ui_tree
from test_fast_mode import FastSetup, WINDOW, control, quiet
from test_from_the_fourth_live_run import BLACK, BLUE, GREEN, RED, WHITE, box, canvas, png, sample
from test_from_the_seventh_live_run import RECTANGLE, stroke

BAR, SAND, PLUM = (240, 240, 240), (225, 205, 160), (120, 30, 110)


def chips(colours, size=30, gap=10, wide=None):
    """(a bar with a row of coloured squares on it, where each is)"""
    wide = wide or gap + len(colours) * (size + gap)
    picture = [[BAR] * wide for _ in range(size + 2 * gap)]
    places = [(gap + n * (size + gap), gap, gap + n * (size + gap) + size, gap + size) for n in range(len(colours))]
    for (x1, y1, x2, y2), colour in zip(places, colours):
        for y in range(y1 + 3, y2 - 3):
            picture[y][x1 + 3:x2 - 3] = [colour] * (size - 6)
    return picture, places


class ColoursInWords(unittest.TestCase):
    def test_a_colour_gets_the_word_people_have_for_it(self):
        for colour, words in (((63, 72, 204), "blue"), ((112, 146, 190), "greyish blue"), ((0, 0, 128), "dark blue"), ((237, 28, 36), "red"), ((136, 0, 21), "dark red"), ((255, 127, 39), "orange"),
                              ((185, 122, 87), "brown"), ((255, 242, 0), "yellow"), ((34, 177, 76), "green"), ((0, 162, 232), "turquoise"), ((163, 73, 164), "purple"), ((255, 174, 201), "pale pink"),
                              ((0, 0, 0), "black"), ((24, 24, 24), "black"), ((127, 127, 127), "grey"), ((195, 195, 195), "light grey"), ((255, 255, 255), "white")):
            self.assertEqual(picture_facts.rgb(colour), f"{words} RGB({', '.join(map(str, colour))})")

    def test_thin_letters_get_the_colour_they_were_written_in(self):
        for ink, words in ((BLACK, "black"), ((0, 60, 160), "blue"), ((250, 250, 250), "white")):
            ground = WHITE if ink != (250, 250, 250) else (20, 60, 40)
            picture = canvas(200, 120, ground)
            shade = lambda much: tuple(round(g + (i - g) * much) for g, i in zip(ground, ink))  # noqa: E731
            for letter in range(20, 180, 8):  # strokes thinner than a pixel, no two of them on the same part of one
                for y in range(50, 60):
                    much = 0.35 + (letter * 7 + y * 13) % 41 / 100
                    picture[y][letter], picture[y][letter + 1] = shade(much), shade(0.9 - much)
                picture[50][letter + 1] = shade(0.92)
            said = picture_facts.facts(png(picture))
            self.assertRegex(said, rf"small marks \(letters, dots\) in (dark )?{words} RGB")
            self.assertIn("mixed with the background", said)


class APalette(FastSetup):
    """Names that say little or something else: "Ocean" in a shop, "Accent 1" in a letter, "Indigo" for the only real blue."""

    def shown(self, colours, names=None, kind="link", picture=None):
        drawn, places = chips(colours)
        items = [dict(control(kind, name, 100 + 40 * n, 100), rect=place) for n, (name, place) in enumerate(zip(names or [f"Style {chr(65 + n)}" for n in range(len(places))], places))]
        self.looks = []

        def look(hwnd, width=64, rect=None):
            self.looks.append(rect)
            left, top, wide, high = rect
            return sample([row[left:left + wide] for row in (picture or drawn)[top:top + high]])
        task = live_mode.Task("order the blue one", quiet)
        task.hwnd = 5
        chosen = list(enumerate(items, 1))
        with patch.object(agent, "window_sample", side_effect=look), patch.object(agent, "on_show", return_value=True):
            task.colours(chosen)
            task.colours(chosen)
        return live_mode.list_lines(chosen)

    def test_each_one_says_what_colour_it_is(self):
        lines = self.shown([BLUE, SAND, RED, PLUM], ["Ocean", "Dune", "Blue Moon", "Berry"])
        self.assertEqual([line.split(" at ")[1].split(" ", 1)[1] for line in lines], ["(blue RGB(0, 90, 200))", "(beige RGB(225, 205, 160))", "(red RGB(237, 28, 36))", "(dark purple RGB(120, 30, 110))"])

    def test_the_bar_they_stand_on_is_no_colour_to_pick(self):
        lines = self.shown([BLUE, BAR, RED, PLUM, GREEN])
        self.assertNotIn("RGB", lines[1])
        self.assertEqual(sum("RGB" in line for line in lines), 4)

    def test_other_rows_get_nothing_and_are_looked_at_once(self):
        icons, _ = chips([BAR] * 6)
        for n in range(6):  # a sign in the middle of each
            box(icons, 18 + 40 * n, 18, 32 + 40 * n, 32, BLACK)
        for picture, colours in ((icons, [BAR] * 6), (None, [BLUE, BLUE, BLUE, BAR]), (None, [RED, BLUE, RED, BLUE])):  # icons; days with one picked; seats, free and taken
            self.assertFalse(any("RGB" in line for line in self.shown(colours, picture=picture)))
            self.assertEqual(len(self.looks), 1)

    def test_only_small_things_of_one_size_close_together(self):
        def row(size, apart, many, kind="button"):
            return list(enumerate([dict(control(kind, f"B{chr(65 + n)}", 0, 0), rect=(n * apart, 0, n * apart + size, size)) for n in range(many)], 1))
        self.assertEqual([len(g) for g in live_mode.palettes(row(30, 40, 6))], [6])
        for chosen in (row(30, 40, 3), row(30, 300, 6), row(200, 210, 6), row(30, 40, 6, "textbox"), row(4, 6, 6)):
            self.assertEqual(live_mode.palettes(chosen), [])

    def test_a_window_that_isnt_in_sight_isnt_looked_at(self):
        task = live_mode.Task("x", quiet)
        with patch.object(agent, "on_show", return_value=False), patch.object(agent, "window_sample") as look:
            task.colours([(n, dict(control("link", f"S{n}", 0, 0), rect=(n * 40, 0, n * 40 + 30, 30))) for n in range(6)])
        look.assert_not_called()


class WhatAnUndoTook(FastSetup):
    """The undo meant for a text took the fill that was made after it."""

    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("draw a green box", quiet)
        self.task.hwnd, self.task.canvas, self.task.marks_for = WINDOW, (100, 100, 900, 900), WINDOW
        self.now = canvas()
        for patcher in (patch.object(self.task, "sharp_look", side_effect=self.look), patch.object(self.task, "drag_look", side_effect=lambda ends: self.look(None)),
                        patch.object(live_mode, "UNDO_SHOWS", 0.05)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def look(self, _):
        self.task.look_wide = 200
        return sample(self.now)

    def undo(self, after, how=("press_keys", {"keys": "ctrl+z"})):
        def done(*args, **kwargs):
            self.now = after
            return {"ok": True}
        with patch.object(self.task, "keys", side_effect=done), patch.object(self.task, "click", side_effect=done):
            return self.task.act(*how).get("told") or ""

    def test_it_says_what_is_there_now(self):
        line, filled = stroke(canvas(), RECTANGLE, BLUE), box(canvas(), 30, 25, 170, 95, BLUE, BLUE)
        self.now = box(canvas(), 30, 25, 170, 95, GREEN, GREEN)
        self.assertIn("an area filled with blue RGB(0, 90, 200)", self.undo(filled))
        self.assertIn("only a line in blue RGB(0, 90, 200), not filled", self.undo(line, ("click", {"name": "Undo", "x": 40, "y": 20})))
        said = self.undo(canvas(), ("press_keys", {"keys": "ctrl+shift+z"}))
        self.assertIn("nothing but white RGB(255, 255, 255)", said)
        self.assertIn("never an older one", said)

    def test_nothing_changed_is_told_too(self):
        self.assertEqual(self.undo(self.now), "Nothing changed in the picture.")

    def test_not_after_other_steps_nor_where_nothing_is_drawn(self):
        other = box(canvas(), 30, 25, 170, 95, GREEN, GREEN)
        self.assertEqual(self.undo(other, ("press_keys", {"keys": "ctrl+s"})), "")
        self.task.canvas = None
        self.assertEqual(self.undo(canvas()), "")

    def test_where_two_looks_differ(self):
        one, other = canvas(), canvas()
        other[30][50], other[60][20] = BLUE, RED
        self.assertEqual(picture_facts.moved(sample(one), sample(other), 200), (20, 30, 51, 61))
        self.assertIsNone(picture_facts.moved(sample(one), sample(one), 200))
        self.assertIsNone(picture_facts.moved(sample(one), b"", 200))


class APickRightAfterAnother(unittest.TestCase):
    """The tool picked first still fades in while the colour after it is picked: "nothing changed", it said, after a second."""

    def looks(self, fading, picked):
        """(a look right before the click, the one after it): fading, picked: where it changes by itself, and through the click"""
        frames = []
        for n in range(3):
            picture = canvas(agent.CLOSE_WIDTH, 160)
            for x, y in fading:
                picture[y][x] = (60 + 60 * n,) * 3
            for x, y in picked if n == 2 else ():
                picture[y][x] = RED
            frames.append(sample(picture))
        with patch.object(agent, "window_sample", side_effect=frames):
            before, second, after = (agent.close_look(5) for _ in range(3))
        before.restless = agent.restless(before.close, second.close)
        return before, after

    def test_the_pick_counts_and_the_fading_doesnt(self):
        tool, colour = [(20 + n % 5, 30 + n // 5) for n in range(20)], [(180 + n % 5, 30 + n // 5) for n in range(20)]
        self.assertTrue(agent.small_change(*self.looks(tool, colour)))
        self.assertTrue(agent.small_change(*self.looks([], colour)))
        self.assertFalse(agent.small_change(*self.looks(tool, [])))
        self.assertFalse(agent.small_change(*self.looks(tool, [(x + 2, y + 1) for x, y in tool])))  # a spinner's next position

    def test_a_window_that_moves_all_over_says_nothing(self):
        busy = [(x, y) for x in range(0, 256, 3) for y in range(0, 160, 5)]
        self.assertFalse(agent.small_change(*self.looks(busy, [(180 + n % 5, 31 + n // 5) for n in range(20)])))


if __name__ == "__main__":
    unittest.main()
