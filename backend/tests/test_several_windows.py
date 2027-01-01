"""Windows that are called the same are told apart, closed by their number and put where the user wants them; and a screen that turns its own pages can be waited for."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
import marks
import window_set
from test_fast_mode import FastSetup, WINDOW, quiet

PICTURE = (b"\x10\x20\x30\xff" * 40, 8, 5)


class CalledTheSame(FastSetup):
    """Five open windows besides the one worked in, three of them with one title; their apps and titles are different from the ones it was seen with."""
    OPEN = {WINDOW: ("Planer - Paint", "mspaint"), 21: ("Lieferschein", "chrome"), 22: ("Lieferschein", "chrome"), 23: ("Lieferschein", "chrome"), 24: ("فاتورة المياه", "winword"), 25: ("Notes from May - Writer", "writer")}

    def setUp(self):
        super().setUp()
        self.open, self.brought, self.closed, self.put = dict(self.OPEN), [], [], []
        self.start(patch.object(live_mode, "closable", side_effect=lambda: list(self.open)))
        self.start(patch.object(live_mode, "usable", side_effect=lambda hwnd: hwnd in self.open))
        self.start(patch.object(live_mode, "is_browser", side_effect=lambda hwnd: self.open.get(hwnd, ("", ""))[1] == "chrome"))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: dict(zip(("title", "app"), self.open.get(hwnd, ("", ""))))))
        self.start(patch.object(desktop_apps, "all_windows", side_effect=lambda: list(self.open)))
        self.start(patch.object(desktop_apps.user32, "IsWindow", side_effect=lambda hwnd: hwnd in self.open))
        self.start(patch.object(agent, "bring_up", side_effect=lambda hwnd: not self.brought.append(hwnd)))
        self.start(patch.object(agent, "log_line"))
        self.start(patch.object(agent.TASK, "windows", {}, create=True))
        self.start(patch.object(live_mode, "point_at"))
        self.start(patch.object(live_mode, "ask_to_close", side_effect=lambda windows: (self.closed.extend(windows) or [self.open.pop(h)[0] for h in windows], [])))
        self.start(patch.object(window_set, "look_at", side_effect=lambda windows, bring_up: [(h, f"Nr. {h}00", PICTURE) for h in windows]))
        self.start(patch.object(window_set, "sheet", side_effect=lambda shots, numbers: b"sheet of " + ",".join(map(str, numbers)).encode()))
        self.start(patch.object(window_set, "put", side_effect=lambda hwnd, where: self.put.append((hwnd, where)) or ""))
        self.task = live_mode.Task("close the ones that are paid", quiet)
        self.task.hwnd = WINDOW

    def test_all_of_them_are_shown_with_what_each_one_says(self):
        found = self.task.switch("Lieferschein")
        self.assertEqual([line.split(":")[0] for line in found["windows"]], ["1", "2", "3"])
        self.assertIn("Nr. 2200", found["windows"][1])
        self.assertEqual(self.task.to_show[1], b"sheet of 1,2,3")
        self.assertEqual(self.task.hwnd, WINDOW)  # it's told, and nothing is gone to yet
        self.assertIn("windows", live_mode.tell(found, None))
        self.assertIn("Lieferschein", " ".join(live_mode.tell(found, None)["windows"]))

    def test_no_picture_and_no_words_of_one_that_looks_like_it_holds_a_password(self):
        self.open.update({31: ("Passwords - Text pad", "pad"), 32: ("Passwords - Text pad", "pad")})
        found = self.task.switch("Passwords - Text pad")
        self.assertEqual([line.split(":")[0] for line in found["windows"]], ["1", "2"])  # it can still be gone to or closed by its number
        self.assertNotIn("Nr.", " ".join(found["windows"]))
        self.assertIsNone(self.task.to_show)
        window_set.look_at.assert_called_once_with([], agent.bring_up)

    def test_a_number_goes_to_that_window_and_stays_its_own(self):
        self.task.switch("lieferschein")
        self.assertTrue(self.task.switch("Lieferschein", 3)["ok"])
        self.assertEqual((self.task.hwnd, self.brought[-1]), (23, 23))
        del self.open[21]
        self.assertEqual([line.split(":")[0] for line in self.task.switch("Lieferschein", show_all=True)["windows"]], ["2", "3"])
        self.assertEqual([line.split(":")[0] for line in self.task.switch("Lieferschein", 1)["windows"]], ["2", "3"])  # that one is gone: the others again

    def test_a_second_one_that_was_changed_too_is_told(self):
        task, ok = self.task, {"ok": True}
        task.switch("Lieferschein")

        def click(which, name="click", what="Eilig"):
            task.hwnd = {n: h for h, n in task.window_numbers.items()}.get(which, WINDOW)
            args = {"name": what}
            task.tell_story(name, args, True)
            return task.in_another_alike(name, args, dict(ok))
        self.assertEqual(click(2), ok)
        self.assertEqual(click(2, what="Notiz"), ok)
        self.assertEqual(click(3, "scroll"), ok)  # nothing changes by that
        self.assertEqual(click(0), ok)  # another title
        told = click(3)
        self.assertIn("which 3", told["told"])
        self.assertIn("which 2: click 'Eilig'", told["told"])
        self.assertNotIn("Notiz", told["told"])
        self.assertEqual((click(3), click(2)), (ok, ok))  # said once
        self.assertIn("which 2: click 'Eilig'; which 3: click", click(1)["told"])
        self.assertIn("[in Lieferschein, which 2] click 'Eilig'", task.steps_told())
        self.assertIn("[in Lieferschein, which 3]", task.steps_told())
        task.done = []  # the next request
        self.assertEqual(click(2), ok)

    def test_what_was_said_already_stays_said(self):
        self.task.switch("Lieferschein")
        self.task.hwnd = 21
        self.task.in_another_alike("click", {"name": "x"}, {"ok": True})
        self.task.hwnd = 22
        self.assertTrue(self.task.in_another_alike("click", {"name": "x"}, live_mode.noting({"ok": True}, "It was ticked."))["told"].startswith("It was ticked. "))

    def test_one_that_no_other_is_called_like_is_gone_to_at_once(self):
        for name, hwnd in (("فاتورة المياه", 24), ("Notes from May", 25), ("the window notes from may - writer", 25)):
            found = self.task.switch(name)
            self.assertTrue(found["ok"], found)
            self.assertEqual(self.task.hwnd, hwnd)
            self.assertIsNone(self.task.to_show)

    def test_a_name_nothing_has_is_said_so_with_what_is_open(self):
        found = self.task.switch("Tide table")
        self.assertFalse(found["ok"])
        self.assertIn("Tide table", found["error"])
        self.assertTrue(found["open_apps"])

    def test_the_one_worked_in_is_kept_and_the_others_are_mentioned(self):
        self.task.hwnd = 22
        with patch.object(live_mode, "front_window", return_value=22):
            found = self.task.switch("Lieferschein")
        self.assertTrue(found["ok"])
        self.assertIn("2 more open window(s)", found["check"])
        self.assertIsNone(self.task.to_show)

    def test_only_the_numbers_given_are_closed(self):
        self.task.switch("Lieferschein")
        self.assertTrue(self.task.close_windows("numbered", "Lieferschein", [], [1, 3])["ok"])
        self.assertEqual(self.closed, [21, 23])
        self.assertIn(22, self.open)

    def test_a_number_nothing_has_closes_nothing(self):
        self.task.switch("Lieferschein")
        for which in ([2, 9], [], None):
            self.assertFalse(self.task.close_windows("numbered", "Lieferschein", [], which)["ok"], which)
        self.assertEqual(self.closed, [])

    def test_a_title_in_place_of_an_app_closes_the_only_one_and_asks_about_several(self):
        found = self.task.close_windows("app", "Lieferschein", [])
        self.assertEqual((self.closed, len(found["windows"])), ([], 3))
        self.assertTrue(self.task.close_windows("app", "Notes from May", [])["ok"])
        self.assertEqual(self.closed, [25])

    def test_a_browser_window_isnt_closed_by_one_page_when_it_holds_others(self):
        self.open.update({26: ("(3) Radio Nova - Google Chrome", "chrome"), 27: ("Radio Nova - Google Chrome", "chrome")})
        for tabs, closed in ({26: 4, 27: 1}, [27]), ({26: 4}, []), ({26: 0}, []):
            self.closed.clear()
            self.open = {h: about for h, about in self.open.items() if h in tabs or h < 26}
            with patch.object(live_mode.ui_tree, "frame_tabs", side_effect=lambda hwnd: [("id", "a tab", True)] * tabs[hwnd]):
                if len(tabs) > 1:
                    self.task.show_all("Radio Nova", [26, 27])
                    found = self.task.close_windows("numbered", "Radio Nova", [], [self.task.window_numbers[26], self.task.window_numbers[27]])
                else:
                    found = self.task.close_windows("app", "Radio Nova", [])
            self.assertEqual((self.closed, found["ok"]), (closed, bool(closed)))
            self.assertIn("other tabs", found.get("check") or found.get("error"))

    def test_windows_are_put_side_by_side_in_one_step(self):
        self.task.switch("Lieferschein")
        found = self.task.act("place_windows", {"windows": [{"name": "Lieferschein", "which": 2, "where": "left half"}, {"name": "فاتورة المياه", "where": "right half"}]})
        self.assertTrue(found["ok"], found)
        self.assertEqual(sorted(self.put), [(22, "left half"), (24, "right half")])
        self.assertEqual(self.task.hwnd, 22)

    def test_nothing_moves_when_one_of_them_isnt_clear(self):
        for windows in ([{"name": "Notes from May", "where": "left half"}, {"name": "Lieferschein", "where": "right half"}], [{"name": "Notes from May", "where": "left half"}, {"name": "Tide table", "where": "right half"}],
                        [{"name": "Notes from May", "where": "upstairs"}], [], None):
            found = self.task.place_windows(windows)
            self.assertTrue(found.get("windows") or not found["ok"], found)
        self.assertEqual(self.put, [])

    def test_the_steps_say_so_to_gemini(self):
        tools = {t["name"]: t for t in live_mode.TOOLS[0]["functionDeclarations"]}
        self.assertEqual(set(tools["switch_window"]["parameters"]["properties"]), {"name", "which", "show_all"})
        self.assertEqual(live_mode.PLACE_TOOL["parameters"]["properties"]["windows"]["items"]["properties"]["where"]["enum"], window_set.WHERE)


class WhatEachOneSays(unittest.TestCase):
    """What windows with one title say, when a page only draws it."""
    def look(self, texts, drawn):
        reader = types.SimpleNamespace(start=lambda pixels, *a: types.SimpleNamespace(wait=lambda most: drawn[pixels]))
        self.read = []
        with patch.object(window_set, "shot", side_effect=lambda hwnd: (hwnd, 8, 5)), patch.object(window_set.user32, "IsHungAppWindow", return_value=0, create=True), \
                patch.object(window_set.ui_tree, "document_text", side_effect=lambda hwnd, *a, **k: texts[hwnd]), patch.object(window_set.read_screen, "READER", reader):
            return [words for _, words, _ in window_set.look_at(list(texts), lambda hwnd: True)]

    @staticmethod
    def table(*rows):
        """Read as Windows reads a table: a column at a time."""
        return [[(word, (300 * column + 40 * n, 50 * row + column, 36, 20)) for n, word in enumerate(cell.split())] for column in range(len(rows[0])) for row, cell in enumerate(r[column] for r in rows)]

    def test_a_sign_for_a_picture_is_no_word(self):
        drawn = {1: self.table(("Beleg", "4714"), ("Kasse", "2")), 2: self.table(("Beleg", "4741"), ("Kasse", "3"))}
        for sign in ("\ufffc", " \ufffc \ufffc\n", "\u2014", ""):
            self.assertEqual(self.look({1: sign, 2: sign}, drawn), ["Beleg | 4714; Kasse | 2", "Beleg | 4741; Kasse | 3"], repr(sign))

    def test_windows_that_begin_alike_are_told_apart_by_what_they_show(self):
        drawn = {1: self.table(("納品書", "4714")), 2: self.table(("納品書", "4741"))}
        said = self.look({1: "納品書", 2: "納品書"}, drawn)
        self.assertIn("4714", said[0])
        self.assertIn("4741", said[1])

    def test_words_the_app_tells_are_enough(self):
        self.assertEqual(self.look({1: "Beleg 4714", 2: "Beleg 4741"}, {}), ["Beleg 4714", "Beleg 4741"])  # nothing is read off a picture

    def test_a_table_is_told_row_by_row(self):
        for rows in ((("4177", "Oakline", "PACKED"), ("4417", "Pebble & Pine", "WAITING")), (("٤١٧٧", "متجر", "جاهز"), ("٤٤١٧", "ورشة", "ينتظر"))):
            self.assertEqual(window_set.read_screen.in_rows(self.table(*rows)), [" | ".join(row) for row in rows])
        self.assertEqual(window_set.read_screen.in_rows([[], [("a", (0, 0, 9, 9))]]), ["a"])


class OneSheet(unittest.TestCase):
    def test_every_picture_has_a_place_of_its_own(self):
        for sizes in ([(500, 600)] * 6, [(1700, 1000), (300, 200)], [(400, 900)] * 12, [(8, 5)], [(640, 480)] * 7):
            (across, down), places = window_set.layout(sizes)
            self.assertEqual(len(places), len(sizes))
            for n, (left, top, wide, high) in enumerate(places):
                self.assertTrue(0 <= left and left + wide <= across and 0 <= top and top + high <= down, (sizes, places[n], across, down))
                self.assertAlmostEqual(wide / high, sizes[n][0] / sizes[n][1], delta=0.25 * sizes[n][0] / sizes[n][1])
                for other in places[:n]:
                    self.assertTrue(left >= other[0] + other[2] or top >= other[1] + other[3], (sizes, places[n], other))

    def test_the_numbers_are_on_it(self):
        drawn = b"\x01\x02\x03\xff" * (60 * 30)
        width, height, pixels = marks.decode(window_set.painted(drawn, 60, 30, [(0, 0, 20, 20), (30, 0, 20, 20)], [4, 7]))
        self.assertEqual((width, height), (60, 30))
        self.assertEqual(bytes(pixels[0:3]), bytes(marks.BACK))            # the label of the first
        self.assertEqual(bytes(pixels[30 * 3:30 * 3 + 3]), bytes(marks.BACK))  # and of the second
        self.assertEqual(bytes(pixels[-3:]), b"\x03\x02\x01")              # blue, green, red is turned round

    def test_a_window_with_a_title_bar_and_nothing_in_it_gave_no_picture(self):
        plain = bytearray(b"\xff\xff\xff\xff" * (50 * 40))
        for x in range(50):
            plain[(2 * 50 + x) * 4] = x  # a title bar
        self.assertTrue(window_set.empty(bytes(plain), 50, 40))
        plain[(20 * 50 + 25) * 4] = 0  # a word in the middle
        self.assertFalse(window_set.empty(bytes(plain), 50, 40))


class PutInPlace(unittest.TestCase):
    """window_set.put on a screen of 1707 x 1019 with windows that have a see-through edge of 7 pixels at the sides and below."""
    EDGE = (-7, 0, 7, 7)

    def put(self, where, least=0, zoomed=False):
        now = {"rect": [100, 100, 700, 600], "shown": []}

        def rect_of(hwnd, box):
            box._obj.left, box._obj.top, box._obj.right, box._obj.bottom = now["rect"]
            return 1

        def seen(hwnd):
            return tuple(a - e for a, e in zip(now["rect"], self.EDGE))

        def move(hwnd, after, left, top, wide, high, flags):
            now["rect"] = [left, top, left + max(wide, least), top + high]
            return 1
        user32 = types.SimpleNamespace(GetWindowRect=rect_of, SetWindowPos=move, IsZoomed=lambda h: zoomed, IsIconic=lambda h: 0, ShowWindow=lambda h, how: now["shown"].append(how))
        with patch.object(window_set, "user32", user32), patch.object(window_set, "seen", side_effect=seen), patch.object(window_set, "room", return_value=(0, 0, 1707, 1019)), \
                patch.object(window_set, "byref", side_effect=lambda box: types.SimpleNamespace(_obj=box)), patch.object(window_set.desktop_apps.keys, "answers", return_value=True):
            said = window_set.put(5, where)
        return said, seen(5), now["shown"]

    def test_two_halves_meet_and_leave_nothing_out(self):
        (_, left, _), (_, right, _) = self.put("left half"), self.put("right half", zoomed=True)
        self.assertEqual((left[0], left[1], left[3], right[2]), (0, 0, 1019, 1707))
        self.assertEqual(left[2], right[0])

    def test_one_over_the_whole_screen_is_made_a_normal_one_first(self):
        self.assertEqual(self.put("top right", zoomed=True)[2], [9])
        self.assertEqual((self.put(window_set.WHOLE)[2], self.put(window_set.AWAY)[2]), ([3], [6]))

    def test_one_that_wont_be_that_small_is_told(self):
        self.assertEqual(self.put("left half")[0], "")
        self.assertIn("won't be made that size", self.put("left third", least=900)[0])


class SomethingNew(FastSetup):
    def wait(self, looks, seen, seconds=2):
        """looks: how the window looks at one look after the other, the last one from then on. seen: how it looked in the last picture Gemini got."""
        looks, task = list(looks), live_mode.Task("read the board", quiet)
        task.hwnd, task.frame_look = WINDOW, seen
        with patch.object(agent, "window_sample", side_effect=lambda *a: looks.pop(0) if len(looks) > 1 else looks[0]), patch.object(live_mode, "STEP_LOOK", 0.001), patch.object(live_mode, "NEW_STILL", 0.01), \
                patch.object(agent, "stopping", return_value=None):
            return task.act("wait", {"seconds": seconds, "for": "the next page", "new": True})

    def test_it_ends_when_something_else_is_shown(self):
        one, two = b"\x00" * 900, b"\xff" * 900
        found = self.wait([one] * 30 + [two], one, 10)
        self.assertEqual(found["screen"], "something else is shown now")
        self.assertLess(found["waited_seconds"], 1)

    def test_what_changed_while_gemini_was_thinking_counts(self):
        self.assertEqual(self.wait([b"\xff" * 900], b"\x00" * 900, 10)["screen"], "something else is shown now")

    def test_the_same_all_along_is_said_so(self):
        self.assertEqual(self.wait([b"\x00" * 900], b"\x00" * 900, 1)["screen"], "the same is shown as before")


if __name__ == "__main__":
    unittest.main()
