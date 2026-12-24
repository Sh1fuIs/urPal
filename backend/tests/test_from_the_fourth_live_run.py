"""What the first runs on the third round's build showed (24 December 2026): a red outline taken for a filled rectangle by the last look, clicks on the canvas
refused after one that changed nothing, the task's own picture called an old file."""
import struct
import unittest
import zlib
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import agents
import last_look
import live_mode
import picture_facts
from test_fast_mode import FastSetup, WINDOW

WHITE, RED, BLUE, GREEN, BLACK = (255, 255, 255), (237, 28, 36), (0, 90, 200), (20, 160, 60), (0, 0, 0)
LAST_LOOK = last_look.look


def canvas(width=200, height=120, ground=WHITE):
    return [[ground] * width for _ in range(height)]


def box(picture, x1, y1, x2, y2, line, inside=None, thick=3):
    for y in range(y1, y2):
        for x in range(x1, x2):
            edge = min(x - x1, x2 - 1 - x, y - y1, y2 - 1 - y) < thick
            if edge or inside:
                picture[y][x] = line if edge else inside
    return picture


def png(picture):
    raw = b"".join(b"\0" + b"".join(bytes(p) for p in row) for row in picture)
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))  # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", len(picture[0]), len(picture), 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def sample(picture):
    points = [p for row in picture for p in row]
    return agent.Colours(bytes(p[2] for p in points) + bytes(p[1] for p in points) + bytes(p[0] for p in points))


class PictureFactsTest(unittest.TestCase):
    def test_a_line_and_a_filled_shape_are_told_apart(self):
        picture = box(box(canvas(), 10, 10, 80, 60, RED), 110, 20, 180, 90, BLUE, BLUE)
        facts = picture_facts.facts(png(picture))
        self.assertIn("from (10, 10) to (80, 59): only a line in RGB(237, 28, 36), not filled: its middle is RGB(255, 255, 255)", facts)
        self.assertIn("from (110, 20) to (180, 89): an area filled with RGB(0, 90, 200)", facts)
        self.assertIn("background RGB(255, 255, 255)", facts)

    def test_a_shape_with_a_border_of_its_own_on_a_dark_ground(self):
        facts = picture_facts.facts(png(box(canvas(ground=BLACK), 30, 20, 150, 100, WHITE, GREEN)))
        self.assertIn("not filled: its middle is RGB(20, 160, 60)", facts)
        self.assertIn("an area filled with RGB(20, 160, 60)", facts)
        self.assertIn("background RGB(0, 0, 0)", facts)

    def test_letters_are_only_marks(self):
        picture = canvas()
        for x in range(20, 80, 6):
            box(picture, x, 40, x + 3, 43, BLACK, BLACK)
        self.assertIn("small marks (letters, dots) from (20, 40) to (77, 42)", picture_facts.facts(png(picture)))

    def test_nothing_is_said_about_a_photo_or_what_isnt_a_picture(self):
        photo = [[((x * 7919 + y * 104729) % 256, (x * 31 + y * 17) % 256, (x * y) % 256) for x in range(160)] for y in range(120)]
        self.assertEqual(picture_facts.facts(png(photo)), "")
        for bad in (b"", b"\x89PNG", b"hello" * 50):
            self.assertEqual(picture_facts.facts(bad), "")

    def test_a_big_picture_is_measured_on_fewer_points(self):
        facts = picture_facts.facts(png(box(canvas(900, 700), 100, 100, 700, 500, BLUE, thick=6)))
        self.assertIn("only a line in RGB(0, 90, 200), not filled", facts)
        self.assertIn("from (100, 100)", facts.replace("(99, 99)", "(100, 100)").replace("(102, 102)", "(100, 100)"))

    def test_what_a_drag_drew(self):
        for picture, words in ((box(canvas(), 10, 10, 190, 110, RED), "only a line in RGB(237, 28, 36), not filled: its middle is RGB(255, 255, 255)"),
                               (box(canvas(), 10, 10, 190, 110, GREEN, GREEN), "an area filled with RGB(20, 160, 60)"), (canvas(), "")):
            self.assertEqual(picture_facts.drawn(sample(picture), 200), words)
        frame = canvas()  # a dashed frame alone: something selected, or a text box
        for x in range(10, 190, 6):
            box(frame, x, 10, x + 3, 11, BLACK, BLACK), box(frame, x, 109, x + 3, 110, BLACK, BLACK)
        self.assertEqual(picture_facts.drawn(sample(frame), 200), "")
        shape = box(canvas(), 10, 10, 190, 110, RED, thick=5)
        for x in range(5, 195, 6):  # and one around a new shape, through its line
            box(shape, x, 12, x + 3, 13, BLACK, BLACK), box(shape, x, 107, x + 3, 108, BLACK, BLACK)
        for y in range(5, 115, 6):
            box(shape, 12, y, 13, y + 3, BLACK, BLACK), box(shape, 187, y, 188, y + 3, BLACK, BLACK)
        self.assertIn("not filled: its middle is RGB(255, 255, 255)", picture_facts.drawn(sample(shape), 200))
        for look, width in ((b"", 200), (b"abc", 0), (b"abcd", 3)):
            self.assertEqual(picture_facts.drawn(look, width), "")


class FourthLiveRunTest(FastSetup):
    def task(self, words):
        task = live_mode.Task(words, lambda *a, **k: None)
        task.hwnd = WINDOW
        return task

    def test_the_last_look_gets_what_was_measured(self):
        asked = []
        with patch.object(agents, "ask", side_effect=lambda *a: asked.append(a) or {}):
            LAST_LOOK("draw a filled circle", "1. x", "", "Paint", png(box(canvas(), 10, 10, 80, 60, RED)), "kreis.png")
            LAST_LOOK("draw a filled circle", "1. x", "", "Paint", png(box(canvas(), 10, 10, 80, 60, RED)))
        self.assertIn("only a line in RGB(237, 28, 36), not filled", asked[0][2])
        self.assertNotIn("Measured", asked[1][2])  # the window itself: not a drawing

    def test_a_spot_on_the_canvas_can_be_aimed_at_again(self):
        task = self.task("x")
        for area, spot, refused in (((300, 300, 900, 900), (550, 500), False), ((300, 300, 900, 900), (100, 100), True), (None, (550, 500), True)):
            task.canvas, task.closeup = area, None
            task.missed = {(task.title(), "canvas")}
            with patch.object(agent, "visible_controls", return_value=[]), patch.object(task, "close_up", return_value={"ok": True, "close": "up"}):
                got = task.act("click", {"name": "Canvas", "x": spot[0], "y": spot[1]})
            self.assertEqual("already hit nothing" in str(got.get("error")), refused, (area, spot))

    def test_a_file_of_its_own_isnt_old(self):
        task = self.task("x")
        self.assertFalse(task.saved_here("karte"))
        task.places, task.places_of = [r"C:\Users\x\Documents\Karte.png"], task.done
        for shown, own in (("karte", True), ("Karte.png", True), ("karte 2", False), ("", False)):
            self.assertEqual(task.saved_here(shown), own, shown)
        task.places_of = None
        self.assertFalse(task.saved_here("karte"))


if __name__ == "__main__":
    unittest.main()
