"""Setting a slider, a dial or a stepper that an app draws itself (Dec 28): "23.5" was typed into one three times, 3 s each for a cursor that never came, and then "the sliders do not react"."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
import read_screen
import shown_value
from test_fast_mode import WINDOW, FastSetup, quiet


def thing(name, x, y, wordless=False, size=(30, 30)):
    return {"name": name, "x": x, "y": y, "size": size, "wordless": wordless}


class Mixer:
    """A made-up mixer: Bass is a slider that the wheel turns, Hall one that only goes by its handle, up and down; Tempo is a number between two buttons, Balance a dial with the wheel. Marks stand along them."""
    def __init__(self, unit=" dB", signs=("−", "+"), wheel=True, page=False):
        self.bass, self.hall, self.tempo, self.balance, self.done = 4.0, 30, 90, 0, []
        self.unit, self.signs, self.wheel, self.page, self.off = unit, signs, wheel, page, 0

    def read(self):
        o = self.off
        rows = [thing("Mixer", 100, 40 + o), thing("Bass", 100, 150 + o), *(thing(str(n), 100 + n * 40, 220 + o) for n in (0, 5, 10)), thing("o", 100 + int(self.bass * 40), 185 + o, True), thing(f"{self.bass:.1f}{self.unit}", 700, 185 + o),
                thing("Hall", 100, 300 + o), thing("o", 130, 600 - self.hall * 2 + o, True), thing(f"{self.hall}%", 200, 400 + o),
                thing("Tempo", 500, 300 + o), *(thing(s or "no words, white", x, 350 + o, not s, (40, 40)) for s, x in zip(self.signs, (520, 680))), thing(f"{self.tempo} bpm", 600, 350 + o),
                thing("Balance", 500, 500 + o), thing("o", 560, 560 + o, True, (90, 90)), thing(str(self.balance), 560, 625 + o), thing("Save", 900, 900 + o)]
        return rows

    def click(self, x, y):
        self.done.append(("click", x, y))
        if abs(y - 350 - self.off) < 20 and abs(x - 520) < 20:
            self.tempo -= 5
        if abs(y - 350 - self.off) < 20 and abs(x - 680) < 20:
            self.tempo += 5

    def scroll(self, way, notches, x, y):
        self.done.append((way, notches, x, y))
        sign = 1 if way == "up" else -1
        if self.page:
            self.off += 60 * sign * notches
        elif self.wheel and abs(y - 185) < 25:
            self.bass = min(12, max(0, self.bass + .5 * sign * notches))
        elif self.wheel and abs(y - 560) < 50 and abs(x - 560) < 50:
            self.balance = min(50, max(-50, self.balance - 2 * sign * notches))  # the other way round

    def drag(self, start, end):
        self.done.append(("drag", start, end))
        if abs(start[0] - 130) < 20 and abs(start[1] - (600 - self.hall * 2)) < 20:
            self.hall = min(100, max(0, round((600 - end[1]) / 2)))
        if abs(start[1] - 185) < 20 and abs(start[0] - (100 + self.bass * 40)) < 20:
            self.bass = min(12, max(0, round((end[0] - 100) / 40 * 2) / 2))

    def set(self, into, value, at=None):
        return shown_value.set_to(self.read, into, value, self.click, self.scroll, self.drag, at, wait=lambda s: None)


class SetTo(unittest.TestCase):
    def test_a_slider_with_the_wheel(self):
        mixer = Mixer()
        self.assertEqual(mixer.set("Bass", 9.5), "9.5 dB")
        self.assertEqual((mixer.bass, mixer.hall, mixer.tempo, mixer.balance), (9.5, 30, 90, 0))
        self.assertLessEqual(len(mixer.done), 2)

    def test_the_words_gemini_has_for_it(self):
        for into in ("Bass slider handle", "bass", "BASS (dB)", "the Bass knob"):
            mixer = Mixer()
            self.assertEqual(mixer.set(into, 1), "1.0 dB", into)

    def test_by_the_number_itself(self):
        mixer = Mixer()
        self.assertEqual(mixer.set("4.0 dB", 6), "6.0 dB")

    def test_one_that_only_goes_by_its_handle(self):
        mixer = Mixer()
        self.assertEqual(mixer.set("Hall", 85), "85%")
        self.assertEqual((mixer.bass, mixer.tempo, mixer.balance), (4.0, 90, 0))
        mixer = Mixer(wheel=False)
        self.assertEqual(mixer.set("Bass", 10.5), "10.5 dB")

    def test_two_buttons_with_signs_or_without(self):
        for signs in (("−", "+"), ("-", "+"), ("", ""), ("—", "")):
            mixer = Mixer(signs=signs)
            self.assertEqual(mixer.set("Tempo", 140), "140 bpm", signs)
            self.assertEqual([d for d in mixer.done if d[0] != "click"], [])
            self.assertEqual(mixer.set("Tempo", 75), "75 bpm", signs)

    def test_a_dial_that_turns_the_other_way(self):
        mixer = Mixer()
        self.assertEqual(mixer.set("Balance", -30), "-30")
        self.assertEqual((mixer.bass, mixer.hall, mixer.tempo), (4.0, 30, 90))

    def test_one_that_stands_at_its_end(self):
        mixer = Mixer()
        mixer.bass, mixer.balance, mixer.hall = 12.0, -50, 0
        self.assertEqual((mixer.set("Bass", 2), mixer.set("Balance", 10), mixer.set("Hall", 60)), ("2.0 dB", "10", "60%"))
        mixer = Mixer(wheel=False)
        mixer.bass = 12.0
        self.assertEqual(mixer.set("Bass", 3), "3.0 dB")

    def test_a_line_that_comes_up_above_meanwhile(self):
        mixer = Mixer()
        turn = mixer.scroll

        def scroll(way, notches, x, y):
            turn(way, notches, x, y - mixer.off)
            mixer.off = 70  # "saved a minute ago" is shown on top, and everything goes down
        mixer.scroll = scroll
        self.assertEqual(mixer.set("Bass", 9), "9.0 dB")

    def test_right_already(self):
        mixer = Mixer()
        self.assertEqual(mixer.set("Tempo", 90), "90 bpm")
        self.assertEqual(mixer.done, [])

    def test_a_number_it_cant_have(self):
        self.assertEqual(Mixer().set("Tempo", 92), "")
        self.assertEqual(Mixer().set("Bass", 40), "")

    def test_the_page_that_scrolls_goes_back(self):
        mixer = Mixer(page=True, signs=("x", "y"))
        self.assertEqual(mixer.set("Hall", 50), "50%")
        self.assertEqual(mixer.off, 0)

    def test_nothing_there(self):
        for into, at in (("Volume", None), ("", None), ("Save", None), ("Mixer", None)):
            mixer = Mixer()
            self.assertIsNone(mixer.set(into, 5, at), into)
            self.assertEqual(mixer.done, [], into)

    def test_a_drawn_box_to_type_in_isnt_pulled_about(self):
        done, items = [], [thing("Amount", 100, 100), thing("0", 220, 140), thing("", 300, 140, True, (300, 50)), thing("Order", 800, 900), thing("", 800, 900, True, (120, 50))]
        self.assertIsNone(shown_value.set_to(lambda: items, "Amount", 50, lambda *a: done.append("click"), lambda *a: done.append("wheel"), lambda *a: done.append("drag"), wait=lambda s: None))
        self.assertEqual(set(done), {"wheel"})

    def test_it_doesnt_look_for_long(self):
        clock, mixer = iter(range(0, 1000, 2)), Mixer(wheel=False, signs=("x", "y"))
        mixer.drag = lambda a, b: mixer.done.append("drag")
        with patch.object(shown_value.time, "time", side_effect=lambda: next(clock)):
            self.assertIsNone(mixer.set("Bass", 9))
        self.assertLessEqual(len(mixer.done), 3)

    def test_a_windows_own_buttons_arent_touched(self):
        mixer = Mixer()
        read = mixer.read
        mixer.read = lambda: [*read(), *(thing("", x, 40, True, (13, 19)) for x in (32, 901, 960))]
        self.assertEqual(mixer.set("Hall", 85), "85%")
        self.assertEqual([d for d in mixer.done if d[0] != "drag" and d[3] == 40 or d[0] == "drag" and d[1][1] == 40], [])

    def test_a_knob_in_a_small_window(self):
        """Real: 40 pixels were 79 of 1000 in a window 510 high, and the fader was taken for a box."""
        mixer = Mixer()
        read = mixer.read
        mixer.read = lambda: [dict(i, size=(53, 79)) if i["wordless"] and i["x"] == 130 else i for i in read()]
        self.assertEqual(mixer.set("Hall", 60), "60%")

    def test_the_number_that_stands_with_a_name(self):
        rows = [*Mixer().read(), thing("Level", 800, 130), thing("42", 800, 190)]
        self.assertEqual([shown_value.reads(rows, name) for name in ("Level", "the level", "Tempo", "Balance", "Save", "Reverb")], ["42", "42", "90 bpm", "0", "", ""])
        self.assertEqual(shown_value.reads([thing("Heat", 100, 100), thing("0", 80, 130), thing("10", 120, 130)], "Heat"), "")  # a scale: neither is its value

    def test_what_is_a_number(self):
        for text, value in (("23.5 °C", 23.5), ("65%", 65), ("20 min", 20), ("-3", -3), ("−4,5 dB", -4.5), ("19.5 oc", 19.5), (" 7 ", 7), ("Room 7", None), ("7 of 9", None), ("12:30", None), ("", None), (None, None), ("2026-12-28", None)):
            self.assertEqual(shown_value.number(text), value, text)


class Typed(FastSetup):
    """type_text with a number, into something that's only drawn."""
    def setUp(self):
        super().setUp()
        self.mixer, self.task = Mixer(), live_mode.Task("bass to 7", quiet)
        self.task.hwnd = WINDOW

        def off(items=(), **more):
            return [dict(i, kind="text", read=True, name=(read_screen.NO_WORDS if i["wordless"] else "") + i["name"]) for i in self.mixer.read()]
        for patcher in (patch.object(live_mode.Task, "read_off", side_effect=off), patch.object(live_mode.Task, "drawn_at", return_value=(0, 0, 900, 900)), patch.object(live_mode, "point_at"),
                        patch.object(live_mode.Task, "title", return_value="Mixer"), patch.object(live_mode.time, "sleep"), patch.object(agent, "log_line"),
                        patch.object(desktop_apps, "click", side_effect=lambda hwnd, x, y: self.mixer.click(x, y)), patch.object(desktop_apps, "scroll", side_effect=lambda hwnd, *a: self.mixer.scroll(*a)),
                        patch.object(desktop_apps, "drag", side_effect=lambda hwnd, *a: self.mixer.drag(*a))):
            self.start(patcher)

    def test_its_turned(self):
        result = self.task.set_drawn("Bass", "7", (100, 150), [])
        self.assertTrue(result["ok"])
        self.assertIn("reads '7.0 dB'", result["told"])
        self.assertEqual(self.mixer.bass, 7)

    def test_words_are_typed_as_before(self):
        self.assertIsNone(self.task.set_drawn("Bass", "seven", (100, 150), []))
        self.assertIsNone(self.task.set_drawn("Save", "7", (900, 900), []))
        self.assertEqual(self.mixer.done, [])

    def test_it_says_when_it_doesnt_get_there(self):
        result = self.task.set_drawn("Bass", "30", (100, 150), [])
        self.assertFalse(result["ok"])
        self.assertIn("doesn't stop at 30", result["error"])

    def test_a_window_with_boxes_of_its_own_isnt_touched(self):
        with patch.object(live_mode.Task, "drawn_at", return_value=None), patch.object(live_mode, "is_browser", return_value=True):
            self.assertIsNone(self.task.set_drawn("Bass", "7", (100, 150), []))

    def test_a_number_after_a_click_on_it_is_meant_for_it(self):
        with patch.object(live_mode.Task, "listed", return_value=[]):
            for name, x, y in (("Bass", 100, 150), ("5", 300, 220), ("", 260, 185)):  # its name, a number of its scale, its handle
                self.mixer.bass, self.task.pressed_read = 4.0, (WINDOW, "Mixer", name, x, y)
                result = self.task.set_pressed("7")
                self.assertTrue(result["ok"], name)
                self.assertEqual(self.mixer.bass, 7, name)

    def test_only_a_number_and_only_there(self):
        with patch.object(live_mode.Task, "listed", return_value=[]):
            self.assertIsNone(self.task.set_pressed("7"))  # nothing was clicked
            self.task.pressed_read = WINDOW, "Mixer", "Bass", 100, 150
            self.assertIsNone(self.task.set_pressed("hello"))
            self.task.pressed_read = WINDOW, "Another page", "Bass", 100, 150
            self.assertIsNone(self.task.set_pressed("7"))
            self.task.pressed_read = WINDOW + 1, "Mixer", "Bass", 100, 150
            self.assertIsNone(self.task.set_pressed("7"))
        self.assertEqual(self.mixer.done, [])

    def test_typing_that_finds_no_cursor_goes_there(self):
        refused = {"ok": False, "error": "No text box has the cursor in 'Mixer', so nothing was typed."}
        with patch.object(live_mode.Task, "listed", return_value=[]), patch.object(agent, "type_in_window", return_value=dict(refused)), patch.object(live_mode.Task, "cursor_in_page"), \
                patch.object(live_mode.Task, "clear_way", create=True):
            self.task.pressed_read = WINDOW, "Mixer", "Bass", 100, 150
            result = self.task.act("type_text", {"text": "7"})
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self.mixer.bass, 7)

    def test_a_number_that_is_only_shown(self):
        """Real: "72" was typed into the level of a patch panel, which only shows what a fader does: seven clicks in and round it and 3.3 s, for a cursor that can't come."""
        clicked, read = [], self.mixer.read
        self.mixer.read = lambda: [*read(), thing("Level", 800, 130), thing("42", 800, 190, size=(90, 60))]

        def in_window(hwnd, x, y, tries=desktop_apps.SNAP):
            clicked.append(len(tries))
            return {"ok": False, "error": "Clicked there, but no text box near that spot took the cursor, so nothing was typed."}
        with patch.object(live_mode.Task, "listed", return_value=[]), patch.object(agent, "visible_controls", return_value=[]), patch.object(agent, "target_window", return_value=(WINDOW, None)), \
                patch.object(desktop_apps, "is_terminal", return_value=False), patch.object(agent, "focus_already_in", return_value=False), patch.object(desktop_apps, "click_text_box", side_effect=in_window), \
                patch.object(agent, "with_screenshot", side_effect=lambda hwnd, result, wait: result), patch.object(live_mode.Task, "cursor_in_page"), patch.object(live_mode.Task, "clear_way", create=True):
            result = self.task.act("type_text", {"text": "72", "into": "Level"})
            self.assertFalse(result["ok"])
            self.assertIn("'Level' says 42, and it's only shown there", result["error"])
            self.assertEqual(clicked, [1])
            self.task.act("type_text", {"text": "Anna", "into": "Save"})  # words, for something without a number: looked for round it, as before
        self.assertEqual(clicked, [1, len(desktop_apps.SNAP)])

    def test_a_row_of_bare_numbers_has_no_sign_to_copy(self):
        scale = [(n, {"kind": "text", "name": str(8 + 4 * n), "x": 100 + n * 40, "y": 220}) for n in range(7)]
        line, = live_mode.list_lines(scale)
        self.assertNotIn("#", line)
        self.assertIn("8, 12, 16", line)
        seats, = live_mode.list_lines([(n, {"kind": "button", "name": f"seat {n}", "x": 100 + n * 40, "y": 220}) for n in range(1, 8)])
        self.assertIn('"seat #" with # = 1-7', seats)


if __name__ == "__main__":
    unittest.main()
