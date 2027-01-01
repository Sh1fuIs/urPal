"""urPal's cursor turns into what's being done (Shifter.cs for its own, cursors.py for the agents'): an arrow goes and presses, a thin
line types, a tile tumbles while nothing moves it, a tick says it's done. A few words stand beside it (Tag.cs). Nothing waits for it."""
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
from test_fast_mode import FakeLive, FastSetup, WINDOW, call, control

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


class Words(unittest.TestCase):
    """What it's doing, beside the cursor of an agent; urPal's own has the same (Tag.cs)."""

    def setUp(self):
        cursors.drawing()
        self.now = 1000.0
        for fake in (patch.object(cursors, "Layer", FakeLayer), patch.object(cursors.time, "time", lambda: self.now)):
            fake.start()
            self.addCleanup(fake.stop)
        self.pal = cursors.Pal("#FF5478", (800, 0, 800, 900), 1.0, False)
        self.tag = self.pal.tag

    def go(self, seconds):
        for _ in range(round(seconds / 0.015)):
            self.now += 0.015
            self.pal.tick()

    def step(self, words, x=1000.0, y=300.0, act="tap"):
        self.pal.say(words)
        self.pal.move(x, y, act)

    def spot(self):
        return tuple(v + 1 for v in self.tag.layer.shown[-1][1:3])

    def inked(self, column):
        """How light the brightest spot of its picture is in this column and right of it."""
        cursors.plus.GdipFlush(self.tag.sheet.canvas, 1)
        wide, high = self.tag.sheet.size
        bits = ctypes.string_at(self.tag.sheet.bits, wide * high * 4)
        return max(bits[(y * wide + x) * 4] for y in range(3, high - 3) for x in range(column, wide))

    def test_a_step_stands_beside_the_cursor_and_goes_after_a_moment(self):
        self.step("Clicking Save")
        self.go(0.6)
        self.assertEqual((self.tag.words, self.spot()), ("Clicking Save", (1000 + cursors.RIGHT, 300 + cursors.BELOW)))
        self.assertEqual(self.tag.layer.shown[-1][3], 1)
        self.assertGreater(self.inked(15), 200)
        self.go(cursors.STAYS)
        self.assertFalse(self.tag.layer.visible)  # it's thinking
        self.assertTrue(self.pal.pointer.visible)
        self.assertEqual(self.pal.card.shown, [])  # no bubble with the same words

    def test_what_goes_on_stays_until_the_next_thing(self):
        self.pal.say("Waiting for the page")
        self.go(9)
        self.assertEqual((self.tag.words, self.tag.layer.visible), ("Waiting for the page", True))
        self.step("Clicking Save")
        self.go(0.6)
        self.assertEqual(self.tag.words, "Clicking Save")
        self.step("Typing into Title", act="type")
        self.go(7)
        self.assertTrue(self.tag.layer.visible)  # as long as it types
        self.pal.move(None, None, "typed")
        self.go(cursors.STAYS + 0.5)
        self.assertFalse(self.tag.layer.visible)

    def test_new_words_come_up_from_below_and_it_gets_as_wide_as_they_are(self):
        self.step("Clicking Save")
        self.go(0.6)
        first = self.tag.wide
        self.step("Scrolling down in the list")
        self.go(0.1)
        self.assertEqual((self.tag.was, self.tag.words), ("Clicking Save", "Scrolling down in the list"))
        self.assertTrue(first < self.tag.wide < self.tag.goal)
        self.go(0.5)
        self.assertEqual(self.tag.wide, self.tag.goal)
        drawn = len(self.tag.layer.shown)
        self.go(1)
        self.assertEqual(len(self.tag.layer.shown), drawn)  # nothing is drawn while nothing changes

    def test_a_step_told_twice_shows_only_the_last(self):
        self.step("Clicking Save")
        self.go(0.6)
        self.pal.say("Scrolling down in Trip plan - Word")
        self.go(0.03)
        self.pal.say("Scrolling down")
        self.go(0.1)
        self.assertEqual((self.tag.was, self.tag.words), ("Clicking Save", "Scrolling down"))

    def test_it_stays_in_the_agents_part_of_the_screen(self):
        for x, y in ((1590.0, 890.0), (810.0, 890.0), (1590.0, 5.0), (802.0, 2.0)):
            self.step(f"Clicking {x}", x, y)
            self.go(0.6)
            left, top = self.spot()
            self.assertGreaterEqual(left, 800 + cursors.EDGE)
            self.assertLessEqual(left + self.tag.wide, 1600 - cursors.EDGE)
            self.assertTrue(cursors.EDGE <= top <= 900 - cursors.EDGE - cursors.HIGH)
            self.assertFalse(left <= x <= left + self.tag.wide and top <= y <= top + cursors.HIGH, (x, y))  # not over what it clicks

    def test_long_words_are_cut(self):
        self.step("Telling the others: " + "the shop on the corner closes at six " * 5)
        self.go(0.6)
        self.assertTrue(self.tag.words.endswith("…"))
        self.assertLessEqual(self.tag.wide, cursors.MOST)
        self.assertEqual(self.inked(cursors.MOST - 3), 0)  # all of it is inside

    def test_what_it_found_comes_up_in_the_bubble(self):
        self.step("Clicking Save")
        self.go(0.6)
        self.pal.say("Done: A is 900.")
        self.go(0.6)
        self.assertFalse(self.tag.layer.visible)
        self.assertEqual((self.pal.words.said, self.pal.card.visible), ("Done: A is 900.", True))

    def test_the_words_can_be_left_out(self):
        pal = cursors.Pal("#FF5478", (800, 0, 800, 900), 1.0, False, untold=True)
        pal.say("Clicking Save")
        pal.move(900.0, 300.0, "tap")
        pal.tick()
        self.assertEqual((pal.tag, pal.words.said), (None, "Clicking Save"))

    def test_both_cursors_have_the_same_tag(self):
        ours, buddy = text("backend/Tag.cs"), text("backend/Buddy.cs")
        said = {name: float(value.rstrip("f")) for name, value in re.findall(r"(\w+) = ([\d.]+f?)[,;]", ours)}
        for name, value in {"Delay": cursors.DELAY, "Slide": cursors.SLIDE, "Up": cursors.UP, "Widen": cursors.WIDEN, "FadeIn": cursors.TAG_IN, "FadeOut": cursors.TAG_OUT, "Stays": cursors.STAYS,
                            "GoesOn": cursors.GOES_ON, "Letter": cursors.TAG_LETTER, "Pad": cursors.PAD, "Most": cursors.MOST, "Way": cursors.WAY, "High": cursors.HIGH, "Right": cursors.RIGHT,
                            "Below": cursors.BELOW, "Left": cursors.LEFT, "Above": cursors.ABOVE, "Edge": cursors.EDGE}.items():
            self.assertEqual(said[name], value, name)
        self.assertIn(f"PillEnds = {cursors.PILL_ENDS}, PillTop = {cursors.PILL_TOP};", buddy)
        self.assertIn("Dark = Color.FromArgb(0x07, 0x07, 0x08), Rim = Color.FromArgb(0x17, 0xFF, 0xFF, 0xFF);", ours)
        self.assertEqual((cursors.DARK, cursors.RIM), (0xFF070708, 0x17FFFFFF))
        self.assertIn("backend\\Tag.cs", text("BUILDING.md"))

    def test_the_user_can_turn_them_off(self):
        told = {}
        with patch.object(agents.library, "prefs", lambda: {"urpal-cursor-words": "off"}), patch.object(agents.cursors, "Cursors", side_effect=lambda *args: told.update(args=args) or 1 / 0), \
                patch.object(agents, "take_turns"):
            crew = agents.Crew.__new__(agents.Crew)
            crew.emit, crew.members, crew.in_pictures = (lambda *a, **k: None), [], False
            self.assertRaises(ZeroDivisionError, crew.run)
        self.assertEqual(told["args"][2:], (False, True))
        self.assertIn("buddy words ${told ? 'on' : 'off'}", text("frontend/project/components/jarvis/fast-mode.tsx"))
        self.assertIn('tells = part[2] != "off";', text("backend/Buddy.cs"))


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

    def test_typing_says_where_and_never_what(self):
        self.controls = [control("edit", "Title", 300, 200)]

        def types(where, text, new, emit, prompt, at=None, **more):
            emit("status", label="Typing into Trip plan - Word")
            emit("pointer", label="Typing in Trip plan - Word", act="type")
            emit("status", label="Waiting for your approval")  # anything else it says still comes through
            return {"ok": True}
        with patch.object(agent, "type_in_window", side_effect=types):
            events = self.pointers([call("type_text", text="my secret plan", into="Title"), call("type_text", text="my secret plan, part two"), call("done", reply="It's in.")], "write my secret plan")
        told = [data["label"] for kind, data in events if kind in ("pointer", "status") and data.get("label")]
        self.assertIn("Typing into Title", told)
        self.assertIn("Waiting for your approval", told)
        self.assertFalse([label for label in told if "secret" in label or "Trip" in label], told)
        self.assertEqual((live_mode.typing_where("", "Trip plan - Word"), live_mode.typing_where("", ""), live_mode.typing_where(" a\n b ", "x")), ("Typing in Word", "Typing", "Typing into a b"))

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
        # Its words: those of the step that has a spot, and those of a wait, which has none.
        self.assertIn("buddy doing ${event.label", page)
        self.assertIn('if (act != "type") Tag.Acted();', buddy)


if __name__ == "__main__":
    unittest.main()
