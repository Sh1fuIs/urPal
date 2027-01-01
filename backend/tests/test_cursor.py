"""urPal's cursor turns into what's being done (Shifter.cs for its own, cursors.py for the agents'): an arrow goes and presses, a thin
line types, a tile tumbles while nothing moves it, a tick says it's done. Nothing waits for it."""
import ctypes
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
import agent
import agents
import cursors
import live_mode
from test_agents import FakeLayer
from test_fast_mode import FakeLive, FastSetup, WINDOW, call

ROOT = Path(__file__).resolve().parents[2]


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


class Shapes(unittest.TestCase):
    def setUp(self):
        cursors.drawing()
        self.now = 1000.0
        for fake in (patch.object(cursors, "Layer", FakeLayer), patch.object(cursors.time, "time", lambda: self.now)):
            fake.start()
            self.addCleanup(fake.stop)
        self.shape = cursors.Shifter(1.0, 0xFFFF7A30)

    def go(self, seconds, there=True):
        """How many pictures were drawn."""
        drawn = 0
        for _ in range(round(seconds / 0.015)):
            self.now += 0.015
            drawn += self.shape.next(self.now, 0.015, there)
        return drawn

    def inked(self, colour=None):
        """How many pixels have something on them, or this colour."""
        cursors.plus.GdipFlush(self.shape.sheet.canvas, 1)
        wide, high = self.shape.sheet.size
        bits = ctypes.string_at(self.shape.sheet.bits, wide * high * 4)
        want = None if colour is None else bytes((colour & 255, colour >> 8 & 255, colour >> 16 & 255, 255))
        return sum(bits[n + 3] > 0 if want is None else bits[n:n + 4] == want for n in range(0, len(bits), 4))

    def test_it_is_an_arrow_while_it_goes_and_a_tile_once_nothing_moved_it_for_a_second(self):
        self.shape.told("go")
        self.go(0.9)
        self.assertEqual(self.shape.shape, "arrow")
        self.go(0.2)
        self.assertEqual(self.shape.shape, "tile")
        self.shape.told("go")  # the next step: an arrow again
        self.go(0.3)
        self.assertEqual(self.shape.shape, "arrow")

    def test_it_is_a_line_for_as_long_as_it_types(self):
        self.shape.told("type")
        self.go(6)
        self.assertEqual(self.shape.shape, "line")
        self.shape.told("typed")
        self.go(0.9)
        self.assertEqual(self.shape.shape, "line")
        self.go(0.3)
        self.assertEqual(self.shape.shape, "tile")  # the page is coming
        self.shape.told("type")
        self.go(31)  # its end was never told: not a line for good
        self.assertEqual(self.shape.shape, "tile")

    def test_a_press_shows_when_the_cursor_is_there(self):
        self.shape.told("tap")
        self.go(0.1, there=False)
        self.assertEqual(self.shape.tapped, 0)
        self.go(0.03)
        self.assertAlmostEqual(self.shape.tapped, self.now, delta=0.03)
        # The step after it came before the cursor was there: it shows all the same.
        self.shape.told("tap")
        self.go(0.05, there=False)
        self.shape.told("go")
        self.assertEqual(self.shape.tapped, self.now)

    def test_a_tick_says_it_is_done_and_then_it_goes(self):
        self.shape.told("go")
        self.go(0.3)
        self.assertEqual(self.inked(cursors.DONE), 0)
        self.shape.told("done")
        self.go(0.5)
        self.assertEqual(self.shape.shape, "tick")
        self.assertGreater(self.inked(cursors.DONE), 20)
        self.assertFalse(self.shape.over())
        self.go(1.2)
        self.assertTrue(self.shape.over())

    def test_it_is_drawn_again_only_when_it_looks_different(self):
        self.shape.told("go")
        self.assertGreaterEqual(self.go(0.03), 1)
        self.assertEqual(self.go(0.8), 0)  # an arrow that stays as it is
        self.shape.told("type")
        self.go(0.3)
        self.assertEqual(self.go(3), 0)

    def test_everything_of_it_fits_in_its_picture(self):
        for act in ("go", "tap", "type", "done"):
            self.shape.told(act)
            for _ in range(70):
                self.go(0.015)
                wide, high = self.shape.sheet.size
                cursors.plus.GdipFlush(self.shape.sheet.canvas, 1)
                bits = ctypes.string_at(self.shape.sheet.bits, wide * high * 4)
                strong = lambda n: bits[n * 4 + 3] > 40  # noqa: E731 - the soft end of its shadow may touch the edge
                self.assertFalse(any(strong(x) or strong((high - 1) * wide + x) for x in range(wide)), act)
                self.assertFalse(any(strong(y * wide) or strong(y * wide + wide - 1) for y in range(high)), act)

    def test_an_agents_cursor_goes_when_it_is_done_and_comes_back_where_it_acts(self):
        pal = cursors.Pal("#FF5478", (0, 0, 800, 900), 1.0, False)

        def run(seconds):
            for _ in range(round(seconds / 0.015)):
                self.now += 0.015
                pal.tick()
        pal.move(200.0, 300.0, "tap")
        run(0.6)
        picture, x, y, _ = pal.pointer.shown[-1]
        self.assertEqual((x + cursors.BEFORE, y + cursors.BEFORE), (200, 300))  # its tip is on the spot
        pal.say("Done: A is 900.")
        run(1)
        self.assertEqual(pal.shifter.shape, "tick")
        self.assertTrue(pal.pointer.visible)
        run(1)
        self.assertFalse(pal.pointer.visible)
        pal.move(700.0, 100.0, "go")
        run(0.02)
        self.assertTrue(pal.pointer.visible)
        self.assertEqual(pal.pointer.shown[-1][1:3], (700 - cursors.BEFORE, 100 - cursors.BEFORE))  # not from where it was before

    def test_the_older_cursor_can_still_be_picked(self):
        pal = cursors.Pal("#FF7A30", (0, 0, 800, 900), 1.0, False, pal=True)
        pal.move(200.0, 300.0, "type")
        for _ in range(10):
            self.now += 0.015
            pal.tick()
        self.assertIsNone(pal.shifter)
        self.assertTrue(pal.pointer.visible)

    def test_both_cursors_have_the_same_shapes_and_times(self):
        ours = text("backend/Shifter.cs")
        number = lambda v: float(v.rstrip("f"))  # noqa: E731
        for name, points in re.findall(r"PointF\[\] (Arrow|Line|Tile|Tick) = Spread\(([^)]*)\)", ours):
            flat = [number(v) for v in points.split(", ")]
            corners = list(zip(flat[::2], flat[1::2]))
            self.assertEqual(cursors.spread(corners), cursors.SHAPES[name.lower()], name)
        said = {name: number(value) for name, value in re.findall(r"(\w+) = ([\d.]+f?)[,;]", ours)}
        for name, value in {"Points": cursors.POINTS, "Turns": cursors.TURNS, "Rest": cursors.REST, "Tumble": cursors.TUMBLE, "Ring": cursors.RING, "Dip": cursors.DIP,
                            "TypesAtMost": cursors.TYPES_AT_MOST, "DoneStays": cursors.DONE_STAYS, "Big": cursors.BIG, "Before": cursors.BEFORE, "After": cursors.AFTER}.items():
            self.assertEqual(said[name], value, name)
        self.assertIn("Color.FromArgb(0x%02X, 0x%02X, 0x%02X)" % (cursors.DONE >> 16 & 255, cursors.DONE >> 8 & 255, cursors.DONE & 255), ours)
        self.assertIn("Shadow = { " + ", ".join(f"{v:g}" + "f" * (v != int(v)) for v in cursors.SHADOW) + " }", ours)


class WhatItIsTold(FastSetup):
    """The kind of step goes along with the spot, from every place that moves the cursor."""

    def pointers(self, script, ask="open calculator", **fakes):
        events = []
        self.start(patch.object(live_mode.desktop_apps, "screen_point", side_effect=lambda h, x, y: (h + x, y)))
        with patch.object(live_mode, "Live", return_value=FakeLive(script)):
            live_mode.run(ask, lambda kind, **data: events.append((kind, data)))
        return events

    def test_a_done_task_ends_with_a_tick_and_one_that_did_nothing_without(self):
        with patch.object(agent, "open_app", return_value={"ok": True, "window": "Calculator"}), patch.object(live_mode.desktop_apps, "find", return_value=222):
            events = self.pointers([call("open_app", name="Calculator"), None, call("done", reply="Open.")])
        told = [data.get("act") for kind, data in events if kind == "pointer"]
        self.assertEqual(told[-1], "done")

    def test_an_answer_to_a_question_has_no_tick(self):
        events = self.pointers([call("done", reply="It is Friday.", did="answered")], "what day is it")
        self.assertEqual([data.get("act") for kind, data in events if kind == "pointer"][-1], "over")

    def test_pressing_typing_and_going(self):
        told = []
        emit = lambda kind, **data: told.append((kind, data))  # noqa: E731
        with patch.object(agent.desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)):
            agent.show_buddy(emit, "Clicking Send", WINDOW, 10, 20, act="tap")
            agent.show_buddy(emit, "Scrolling down", WINDOW, 10, 20)
        self.assertEqual(told, [("pointer", {"label": "Clicking Send", "x": 10, "y": 20, "act": "tap"}), ("pointer", {"label": "Scrolling down", "x": 10, "y": 20})])

    def test_an_agents_step_reaches_its_own_cursor(self):
        moves = []
        crew = type("Crew", (), {"cursors": type("C", (), {"move": lambda self, *a: moves.append(a)})(), "notes": False})()
        member = agents.Member(crew, 0, {"task": "x"}, (0, 0, 800, 900))
        member.point("pointer", label="Typing the address", x=40, y=50, act="typed")
        member.point("pointer", label="Typing", act="type")
        self.assertEqual(moves, [("Orange", 40, 50, "typed"), ("Orange", None, None, "type")])

    def test_it_goes_to_the_screen_the_same_way(self):
        page, buddy = text("frontend/project/lib/jarvis/use-jarvis.ts"), text("backend/Buddy.cs")
        pointer = page[page.index("if (event.type === 'pointer')"):page.index("if (event.type === 'answer_saved'")]
        self.assertLess(pointer.index("buddy act ${event.act}"), pointer.index("buddy point ${at}"))  # what it does comes before where
        self.assertIn('Shifter.Told(act ?? "go");', buddy)
        self.assertIn('shifts = part.Length < 5 || part[4] != "pal";', buddy)
        self.assertIn("buddy style fast ${look} ${cursor}", text("frontend/project/components/jarvis/fast-mode.tsx"))
        self.assertIn("backend\\Shifter.cs", text("BUILDING.md"))  # or the program doesn't build


if __name__ == "__main__":
    unittest.main()
