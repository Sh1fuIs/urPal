"""What tasks 5, 6 and 7 showed on the next build (24 December 2026): a page of an app read only as far as it's in view, seven lines typed as one, a picture the
task's own repair ruined, colours and tools that were picked and called "nothing changed", and work done in a window that had been open before."""
import ctypes
import os
import tempfile
import threading
import time
import unittest
from ctypes import wintypes
from pathlib import Path
from unittest.mock import MagicMock, patch

import _isolate  # noqa: F401
import agent
import agents
import desktop_apps
import last_look
import live_mode
import ui_tree
from test_fast_mode import FastSetup, WINDOW, control, quiet
from test_from_the_fourth_live_run import BLUE, WHITE, box, canvas, png, sample

LAST_LOOK, real_window = last_look.look, desktop_apps.user32


class AWindowOfItsOwn:
    """A real window with labels and a long list, off the screen and never in front, that answers from a thread of its own as an app does."""

    def __init__(self, labels, rows):
        self.ready, self.labels, self.rows = threading.Event(), labels, rows
        threading.Thread(target=self.live, daemon=True).start()
        self.ready.wait(5)

    def live(self):
        user32 = ctypes.WinDLL("user32")
        user32.CreateWindowExW.restype = ctypes.c_void_p
        user32.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        self.hwnd = user32.CreateWindowExW(0x08000080, "#32770", "Printer", 0x80000000, -5000, -5000, 300, 400, None, None, None, None)
        for number, label in enumerate(self.labels):
            user32.CreateWindowExW(0, "STATIC", label, 0x50000000, 5, 5 + 20 * number, 200, 18, self.hwnd, None, None, None)
        self.list = user32.CreateWindowExW(0, "LISTBOX", "Paper", 0x50200040, 5, 150, 200, 80, self.hwnd, None, None, None)
        for row in self.rows:
            user32.SendMessageW(self.list, 0x180, None, ctypes.cast(ctypes.c_wchar_p(row), ctypes.c_void_p))  # LB_ADDSTRING
        user32.ShowWindow(ctypes.c_void_p(self.hwnd), 8)  # shown, not activated
        self.thread = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        self.ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(message))
        user32.DestroyWindow(ctypes.c_void_p(self.hwnd))

    def top(self):
        send = ctypes.WinDLL("user32").SendMessageW
        send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        return send(self.list, 0x18E, None, None)  # LB_GETTOPINDEX

    def close(self):
        ctypes.WinDLL("user32").PostThreadMessageW(self.thread, 0x12, 0, 0)  # WM_QUIT


class WhatAWindowHolds(unittest.TestCase):
    """Windows hands over the whole of an app's page: also what one has to scroll to."""

    @classmethod
    def setUpClass(cls):
        cls.window = AWindowOfItsOwn(["Ink left", "Cyan 40 %", "Serial number"], [f"Envelope {n}" for n in range(60)])
        cls.addClassCleanup(cls.window.close)

    def test_every_line_in_order_and_only_plain_text_when_its_what_isnt_in_view(self):
        everything = ui_tree.lines(self.window.hwnd)
        self.assertLess(everything.index("Ink left"), everything.index("Serial number"))
        self.assertIn("Envelope 59", everything)
        self.assertEqual(ui_tree.lines(self.window.hwnd, True), [])  # the rows further down its list aren't plain text

    def test_a_thing_is_scrolled_to_by_its_whole_name(self):
        self.assertFalse(ui_tree.bring_in_view(self.window.hwnd, "Envelope"))
        self.assertEqual(self.window.top(), 0)
        self.assertTrue(ui_tree.bring_in_view(self.window.hwnd, "Envelope 45"))
        self.assertGreater(self.window.top(), 20)

    def test_a_window_that_doesnt_answer_is_left(self):
        with patch.object(ui_tree, "_lines", side_effect=lambda *a: time.sleep(0.5)):
            began = time.time()
            self.assertEqual(ui_tree.lines(self.window.hwnd, wait=0.05), [])
            self.assertLess(time.time() - began, 0.3)


class FindingWordsInAnApp(FastSetup):
    PRINTER = ["Status", "Ready", "Ink", "Cyan", "40 %", "Paper", "A4", "Order", "Ink cartridge", "Order", "Drum unit"]

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "is_browser", return_value=False))
        self.start(patch.object(live_mode, "point_at"))
        self.start(patch.object(ui_tree, "lines", side_effect=lambda *a, **k: self.PRINTER))
        self.scrolled = self.start(patch.object(ui_tree, "bring_in_view", return_value=True))
        self.pressed = self.start(patch.object(desktop_apps, "press"))
        self.task = live_mode.Task("how much cyan is left?", quiet)
        self.task.hwnd = WINDOW

    def test_every_place_with_what_stands_around_it_and_no_key_pressed(self):
        found = self.task.act("find_on_page", {"text": "cyan"})
        self.assertTrue(found["ok"])
        self.assertIn("40 %", found["places"][0])
        self.scrolled.assert_called_once_with(WINDOW, "Cyan", 1)
        self.assertIn("2 places", self.task.act("find_on_page", {"text": "ink", "match": 2})["found"])
        self.scrolled.assert_called_with(WINDOW, "Ink cartridge", 1)
        self.task.act("find_on_page", {"text": "order", "match": 2})
        self.scrolled.assert_called_with(WINDOW, "Order", 2)  # the second line with those words
        self.pressed.assert_not_called()

    def test_what_isnt_there_is_said_with_other_ways(self):
        found = self.task.act("find_on_page", {"text": "toner"})
        self.assertFalse(found["ok"])
        self.assertIn("isn't written in this window", found["error"])
        self.scrolled.assert_not_called()

    def test_a_documents_own_text_comes_first(self):
        self.page = "Dear Ms Berg,\nthe cyan you ordered is on its way.\nBest regards"
        self.assertIn("on its way", self.task.act("find_on_page", {"text": "cyan"})["places"][0])

    def test_scrolling_on_and_on_for_a_word_is_told_the_same_in_an_app(self):
        self.assertIn("app window", next(t for t in live_mode.TOOLS[0]["functionDeclarations"] if t["name"] == "find_on_page")["description"])
        self.assertIn("app window", live_mode.FIND_WHEN)


class AnotherPageOfAnApp(FastSetup):
    """One title for all its pages: a new one is seen by its words."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "is_browser", return_value=False))
        self.below = []
        self.asked = self.start(patch.object(ui_tree, "lines", side_effect=lambda *a, **k: self.below))
        self.task = live_mode.Task("which firmware does the printer have?", quiet)
        self.task.hwnd = WINDOW

    def words(self, *lines):
        self.task.app_words = (WINDOW, "Printer"), "\n".join(lines)
        return self.task.new_words(None)

    def test_what_has_to_be_scrolled_to_is_told_with_it(self):
        self.words(*[f"General setting number {n}" for n in range(8)])
        self.below = ["Firmware", "Version 7.2 of 3 May", "Serial number", "KX-88120"]
        said = self.words("About this printer", "It was set up last year by the shop", "Everything works as it should", "No messages")
        self.assertIn("Version 7.2 of 3 May", said)
        self.assertIn("KX-88120", said)
        self.assertEqual(self.words("About this printer", "It was set up last year by the shop", "Firmware: Version 7.2 of 3 May", "No messages"), "")  # not news

    def test_a_long_page_isnt_cut_without_a_word(self):
        self.words(*[f"General setting number {n}" for n in range(8)])
        said = self.words(*[f"About the part called {'abcdefghijkl'[n] * 9} of this printer" for n in range(12)], "Firmware 7.2")
        self.assertIn("Firmware 7.2", said)

    def test_only_when_most_of_it_is_new_and_a_slow_app_once(self):
        page = [f"General setting number {n}" for n in range(8)]
        self.words(*page)
        self.asked.reset_mock()
        self.words(*page[:6], "Saved", "Undo")
        self.asked.assert_not_called()
        with patch.object(live_mode, "WORDS_GAP", 0.02), patch.object(agent, "log_line"):
            self.asked.side_effect = lambda *a, **k: time.sleep(0.03) or []
            for title in ("Ink", "Paper", "Cable"):
                self.words(*[f"{title} setting number {n}" for n in range(8)])
        self.assertEqual(self.asked.call_count, 1)

    def test_two_amounts_side_by_side_arent_a_label_and_its_value(self):
        rows = [control("text", *one) for one in (("32 GB", 100, 100), ("8 GB", 600, 100), ("2-Step Verification", 100, 200), ("Switched off", 600, 200),
                                                  ("1.5 TB", 100, 300), ("SSD drive", 600, 300))]
        self.assertEqual(live_mode.text_rows(rows, set()), ["32 GB", "8 GB", "2-Step Verification: Switched off", "1.5 TB", "SSD drive"])


class AListOfThingsAndPrices(unittest.TestCase):
    PAGE = [live_mode.plain_words("AI overview. The Alpha Dome Tent MH100 (\u20b92,499) is the best overall. Shops: Iris Three Season Tent - For 2 Persons \u20b91,878.00 delivery free. " + "more words " * 60 + "DUO 2P Camping Tent \u20b94,357")]

    def test_each_with_its_own_price(self):
        for words, there in (("Alpha Dome Tent MH100 (\u20b92,499), Iris Three Season Tent - For 2 Persons (\u20b91,878), and DUO 2P Camping Tent (\u20b94,357)", True),
                             ("Alpha Dome Tent MH100 (\u20b94,357), Iris Three Season Tent (\u20b91,878)", False), ("Alpha Dome Tent MH100 (\u20b92,499), Nova Tent Two (\u20b91,878)", False),
                             ("Alpha Dome Tent MH100 (\u20b92,499)", False), ("Alpha Dome Tent MH100, Iris Three Season Tent", False), ("", False)):
            self.assertEqual(live_mode.Task.listed_there(words, self.PAGE), there, words)


class TheAnswerBefore(FastSetup):
    def test_what_was_found_isnt_lost(self):
        task = live_mode.Task("draw a house and find three tents for 2 people", quiet)
        self.assertEqual(task.fuller_answer("Found them for 2 people.", {}), "Found them for 2 people.")
        task.answers_given = task.done, ["Drawn. Alpha 2499, Iris 1878.", "Found them."]
        self.assertEqual(task.fuller_answer("Found them.", {}), "Drawn. Alpha 2499, Iris 1878.")
        self.assertEqual(task.fuller_answer("Alpha 2499.", {}), "Alpha 2499.")
        self.assertEqual(task.fuller_answer("None there.", {"missing": True}), "None there.")
        task.put_right = task.done, "the price is wrong"
        self.assertEqual(task.fuller_answer("Found them.", {}), "Found them.")


class WhatTheLastLookLetsThrough(unittest.TestCase):
    PART = {"part": "a green tree", "shows": "all brown", "right": False}

    def look(self, points, kept=None, png=None, name=""):
        self.asked, answers = [], [{"actual": "x", "one_by_one": [], "checked": [self.PART], "fix": "draw it"}, {"points": points, "fix": "draw it"}]
        with patch.object(agents, "ask", side_effect=lambda rules, tool, words, *a: self.asked.append(words) or answers[len(self.asked) - 1]), patch.object(agent, "log_line"):
            return LAST_LOOK("draw a green tree", "1. x", "", "Paint", png, name, kept)

    def test_a_thing_that_isnt_there_at_all_isnt_let_through(self):
        one = {"task_says": "a green tree", "there": "a brown picture", "wrong": False}
        self.assertIn("a green tree", self.look([dict(one, now="missing")]))
        for now in ("as asked", "can't be seen from here"):
            self.assertEqual(self.look([dict(one, now=now)]), "", now)
        self.assertIn("now", last_look.SURE["parameters"]["properties"]["points"]["items"]["required"])

    def test_a_drawn_thing_nobody_would_know_isnt_right(self):
        """Real: a black sun and a house with its wall slid away, "no part is filled", and five parts were right."""
        fine, sure = {"thing": "roof", "looks": "a red triangle", "colour_right": True, "recognised": True}, {"points": [{"task_says": "a sun", "now": "different", "wrong": True}], "fix": "fill it yellow"}
        for things, told in (([fine], False), ([fine, dict(fine, thing="sun", looks="a black ring", colour_right=False)], True), ([dict(fine, thing="wall", looks="lies apart", recognised=False)], True), ([], False)):
            answers = [{"actual": "x", "one_by_one": [], "checked": [dict(self.PART, right=True)], "drawn_things": things, "fix": ""}, sure]
            with patch.object(agents, "ask", side_effect=lambda *a: answers.pop(0)), patch.object(agent, "log_line"):
                said = LAST_LOOK("draw a house", "1. x", "", "Paint", None, "", None)
            self.assertEqual("fill it yellow" in said, told, things)
            self.assertEqual(said == "", not told, things)

    def test_the_next_look_knows_what_the_one_before_said_and_measured(self):
        kept, wrong = {}, [{"task_says": "a green tree", "there": "none", "now": "missing", "wrong": True}]
        self.look(wrong, kept, png(box(canvas(), 10, 10, 90, 100, BLUE)), "tree.png")
        self.assertNotIn("earlier check", self.asked[0])
        self.look(wrong, kept, png(canvas(ground=BLUE)), "tree.png")
        self.assertIn("An earlier check of this same task said:\n- a green tree: all brown", self.asked[0])
        self.assertIn("Before that correction this was measured in tree.png", self.asked[0])
        self.assertIn("only a line in blue RGB(0, 90, 200)", self.asked[0])


class LinesWrittenOut(FastSetup):
    """A backslash and an n where a line should end."""

    def test_a_lines_end_becomes_one(self):
        for text, count in ((r"Name: Anna\nCity: Graz\nAge: 31", 3), (r"Dear Sam,\n\nHow are you?\n\nBest,\nTom", 6), (r"apple\nbanana\npear", 3), (r"b.txt\nd.txt\nf.txt", 3),
                            (r"- milk\n- eggs", 2), (r"One\r\nTwo\r\nThree", 3), (r"Folder: C:\Users\anna\Documents\nFiles: 3\nDone", 2), (r"Theme:\ndark", 2), (r"Total: 5\n", 2)):
            self.assertEqual(live_mode.real_lines(text).count("\n") + 1, count, text)
        self.assertEqual(live_mode.real_lines(r"Name\tPrice\nPen\t10"), "Name\tPrice\nPen\t10")
        self.assertEqual(live_mode.real_lines(r'She said \"no\"\nThen left'), 'She said "no"\nThen left')

    def test_paths_code_and_formulas_keep_theirs(self):
        for text in (r"C:\Users\anna\notes.txt", r"C:\new folder\nothing", r"work\notes.txt", 'print("a\\nb")', r"\nabla \cdot E = 0", r"docs\new", r"^\d+\n$", r"\\server\new\Notes",
                     "a real\nline\\nb", "`x\\ny`", "'a\\nb'.split()", "nothing of it", "", None):
            self.assertEqual(live_mode.real_lines(text), text)
        self.assertEqual(live_mode.real_lines(r"One\nTwo", r"type One\nTwo as it stands"), r"One\nTwo")  # asked for so

    def test_every_way_of_typing_gets_them(self):
        with patch.object(agent, "log_line"):
            self.assertEqual(live_mode.typed_lines({"text": r"A\nB", "enter": True}), {"text": "A\nB", "enter": True})
            self.assertEqual(live_mode.typed_lines({"steps": [{"keys": "ctrl+n"}, {"text": r"A\nB"}]}), {"steps": [{"keys": "ctrl+n"}, {"text": "A\nB"}]})
            same = {"mark": 3}
            self.assertIs(live_mode.typed_lines(same), same)
            task = live_mode.Task("write my shopping list", quiet)
            task.hwnd = WINDOW
            with patch.object(task, "keyboard", return_value={"ok": True}) as keyboard:
                task.act("keyboard", {"steps": [{"text": r"Milk\nEggs"}]})
            self.assertEqual(keyboard.call_args[0][0][0]["text"], "Milk\nEggs")

    def test_a_saved_file_shows_its_lines(self):
        self.assertEqual(live_mode.file_words("a b\nc"), ' (2 lines): 1 "a b" 2 "c"')
        self.assertEqual(live_mode.file_words("hotel"), ': "hotel" (spelled h-o-t-e-l)')
        self.assertIn(r"with \n written out in it instead of new lines", live_mode.file_words(r"Name: Anna\nCity: Graz"))


class APicture(FastSetup):
    AREA = (100, 100, 900, 900)

    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("draw a house", quiet)
        self.task.hwnd = self.task.marks_for = WINDOW
        self.task.canvas = self.AREA
        self.start(patch.object(live_mode, "point_at"))
        self.start(patch.object(live_mode.Task, "off_limits", return_value=""))
        self.start(patch.object(agent, "log_line"))

    def test_a_click_in_a_plain_part_needs_no_close_up(self):
        for ground, close_up in ((canvas(), False), (box(canvas(), 80, 40, 120, 80, BLUE), True)):
            with patch.object(self.task, "look_round", return_value=sample(ground)), patch.object(self.task, "close_up", return_value={"ok": True, "close": "up"}) as asked:
                self.assertTrue(self.task.act("click", {"name": "inside the house", "x": 500, "y": 500})["ok"])
            self.assertEqual(asked.called, close_up)
        with patch.object(self.task, "look_round", return_value=sample(canvas())), patch.object(self.task, "close_up", return_value={"ok": True, "close": "up"}) as asked:
            self.task.act("click", {"name": "the roof tool", "x": 50, "y": 50})  # beside the picture
        self.assertTrue(asked.called)

    def test_what_a_click_made_is_said_so_it_isnt_taken_back(self):
        shown, places = [False], []

        def look(hwnd, width=64, rect=None):  # a filled door from (300, 400) to (500, 700), or none yet
            left, top, wide, high = rect
            across, down = min(width, wide), min(width, wide) * high // wide
            places.append(rect)
            return sample([[BLUE if shown[0] and 300 <= left + x * wide // across < 500 and 400 <= top + y * high // down < 700 else WHITE for x in range(across)] for y in range(down)])
        with patch.object(agent, "window_sample", side_effect=look), patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)):
            before = self.task.area_look(self.AREA)
            self.assertEqual(self.task.whole_picture(before, self.AREA, {"ok": True}), {"ok": True})  # nothing came of it: nothing said
            shown[0] = True
            said = self.task.whole_picture(before, self.AREA, {"ok": True})
        self.assertIn("an area filled with blue RGB(0, 90, 200)", said["told"])
        left, top, wide, high = places[-1]  # looked at closely only where something changed
        self.assertTrue(left <= 300 and top <= 400 and left + wide >= 500 and top + high >= 700 and wide * high < 2 * 200 * 300, places[-1])

    def test_paint_over_everything_is_said_after_a_drag_too(self):
        for flooded in (True, False):
            looks = iter([sample(canvas(48, 48)), sample(canvas(48, 48, BLUE if flooded else WHITE))])
            with patch.object(self.task, "area_look", side_effect=lambda area: next(looks)), patch.object(self.task, "drag_look", return_value=b""), \
                    patch.object(desktop_apps, "drag", return_value={"ok": True}), patch.object(ui_tree, "things_at", return_value=[]):
                said = self.task.drag("Paint", {"name": "the door", "x": 300, "y": 300, "to_x": 400, "to_y": 500})
            self.assertEqual("ctrl+z" in str(said.get("told")), flooded)

    def test_how_a_shape_gets_filled_is_said_once(self):
        outline, told = sample(box(canvas(), 10, 10, 190, 110, BLUE)), []
        for number in range(2):
            looks = iter([sample(canvas()), outline])
            with patch.object(self.task, "area_look", return_value=b""), patch.object(self.task, "drag_look", side_effect=lambda ends: next(looks, outline)), \
                    patch.object(desktop_apps, "drag", return_value={"ok": True}), patch.object(ui_tree, "things_at", return_value=[]):
                self.task.look_wide = 200
                told.append(str(self.task.drag("Paint", {"name": "the roof", "x": 300 + number, "y": 300, "to_x": 400, "to_y": 500}).get("told")))
        self.assertIn("not filled", told[0])
        self.assertEqual(["paint bucket" in one for one in told], [True, False])


class WhatWasSaved(FastSetup):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "greeting.txt"
        self.task = live_mode.Task("write a greeting", quiet)
        self.task.hwnd = WINDOW

    def saved(self, words, name="greeting.txt", pressed=0):
        path = self.path.with_name(name)
        path.write_text(words, encoding="utf-8")
        self.task.saving = [self.task.done, str(path), time.time() + pressed]
        return self.task.what_was_saved()

    def test_a_small_text_letter_by_letter_and_once(self):
        self.assertEqual(self.saved("hotel\n"), 'greeting.txt holds "hotel" now, letter by letter h-o-t-e-l.')
        self.assertEqual(self.task.what_was_saved(), "")
        self.assertEqual(self.task.saved_elsewhere(), "")
        self.assertEqual(self.task.what_was_saved(), "")  # nor at the next step

    def test_what_it_held_before_isnt_told_while_its_still_asked_about(self):
        self.assertEqual(self.saved("the old words", pressed=30), "")
        self.path.write_text("new words", encoding="utf-8")
        self.task.saving[2] = time.time()
        self.assertIn('"new words"', self.task.what_was_saved())

    def test_one_that_was_there_only_later_is_told_with_the_next_step(self):
        self.task.saving = [self.task.done, str(self.path), time.time()]
        self.assertEqual(self.task.what_was_saved(), "")
        self.path.write_text("hotel", encoding="utf-8")
        self.assertEqual(self.task.saved_elsewhere(), "")
        self.assertIn("h-o-t-e-l", self.task.what_was_saved())

    def test_long_texts_numbers_and_other_files_arent_spelled(self):
        for words, name in (("a sentence that is longer than that", "greeting.txt"), ("48879", "greeting.txt"), ("hotel", "greeting.html"), ("", "greeting.txt")):
            self.assertEqual(self.saved(words, name), "", (words, name))


class AnAppThatsOpenAlready(FastSetup):
    """Its new window, or the one this task opened: never one that was there before, with something of the user's in it."""

    def setUp(self):
        super().setUp()
        self.titles, self.front = {1: ("holiday - Sketcher", "sketcher"), 2: ("Mail", "mail"), 3: ("Sketcher files - File Explorer", "explorer")}, 2
        user32 = self.start(patch.object(desktop_apps, "user32", MagicMock(wraps=real_window)))
        user32.GetForegroundWindow.side_effect = lambda: self.front
        user32.IsWindow.side_effect = lambda hwnd: hwnd in self.titles
        user32.GetWindowLongW.side_effect = lambda *a: 0
        self.start(patch.object(desktop_apps, "all_windows", side_effect=self.windows))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: dict(zip(("title", "app"), self.titles[hwnd]))))
        self.start(patch.object(desktop_apps, "find", side_effect=lambda name: next((h for h, (t, _) in self.titles.items() if name.casefold() in t.casefold()), None)))
        self.start(patch.object(agent, "start_apps", return_value=[{"Name": "Sketcher", "AppID": "S"}, {"Name": "Mail", "AppID": "M"}]))
        self.start(patch.object(agent, "bring_up", side_effect=self.bring_up))
        self.start(patch.object(agent.answer_memory, "record_action"))
        self.start(patch.object(agent, "log_line"))
        self.start(patch.object(live_mode, "point_at"))
        self.start(patch.object(live_mode, "program_of", return_value="sketcher.exe"))
        self.start(patch.dict(live_mode.ONE_WINDOW, clear=True))
        self.start(patch.object(live_mode, "NEW_WINDOW", 0.15))
        self.launched, self.looks, self.opens = self.start(patch.object(agent.subprocess, "Popen")), 0, lambda: None
        self.task = live_mode.Task("draw a tree in Sketcher", quiet)
        self.task.hwnd = 2

    def windows(self):
        self.looks += 1
        if self.launched.called and self.looks > 3:
            self.opens()
        return list(self.titles)

    def bring_up(self, hwnd):
        self.front = hwnd
        return True

    def new(self, hwnd, title="Untitled - Sketcher"):
        def opens():
            self.titles.setdefault(hwnd, (title, "sketcher"))
            self.front = hwnd
        self.opens = opens

    def test_the_new_window_is_the_one_worked_in(self):
        self.new(9)
        self.assertTrue(self.task.act("open_app", {"name": "Sketcher"})["ok"])
        self.assertEqual(self.task.hwnd, 9)

    def test_an_old_window_in_front_first_isnt_taken_for_the_new_one(self):
        """Real: one of three Paint windows came to the front before the new one was there, and its picture was drawn on."""
        def opens():
            self.front = 1
            if self.looks > 4:
                self.titles.setdefault(9, ("Untitled - Sketcher", "sketcher"))
        self.opens = opens
        self.assertTrue(self.task.act("open_app", {"name": "Sketcher"})["ok"])
        self.assertEqual(self.task.hwnd, 9)
        self.assertIn(9, self.task.new_windows)

    def test_back_to_the_one_this_task_opened_and_another_when_asked_once_more(self):
        self.new(9)
        self.task.act("open_app", {"name": "Sketcher"})
        self.task.done.append("open_app Sketcher")
        self.task.hwnd = self.front = 2
        back = self.task.act("open_app", {"name": "sketcher"})
        self.assertEqual((self.task.hwnd, self.launched.call_count), (9, 1))
        self.assertIn("as you left it", back["told"])
        self.task.done.append("open_app sketcher")
        self.new(10)
        self.looks = 0
        self.task.act("open_app", {"name": "Sketcher"})
        self.assertEqual((self.task.hwnd, self.launched.call_count), (10, 2))

    def test_another_request_gets_a_new_one(self):
        self.new(9)
        self.task.act("open_app", {"name": "Sketcher"})
        self.task.done, self.looks = [], 0
        self.new(10)
        self.task.act("open_app", {"name": "Sketcher"})
        self.assertEqual(self.task.hwnd, 10)

    def test_an_app_with_one_window_is_waited_for_once_at_most(self):
        def comes_up():
            self.front = 1
        self.opens = comes_up
        began = time.time()
        self.task.act("open_app", {"name": "Sketcher"})  # it came to the front itself: a new one may still follow
        self.assertGreaterEqual(time.time() - began, 0.15)
        self.assertEqual((self.task.hwnd, live_mode.ONE_WINDOW), (1, {"Sketcher": {1}}))
        live_mode.ONE_WINDOW.clear()
        self.opens, self.front, self.task.done, self.task.hwnd = (lambda: None), 1, [], 2
        waited = []
        for _ in range(2):
            began, self.task.done = time.time(), []
            self.task.act("open_app", {"name": "Sketcher"})
            waited.append(time.time() - began >= 0.15)
        self.assertEqual((waited, self.task.hwnd), ([True, False], 1))

    def test_a_folder_with_its_name_isnt_the_app(self):
        del self.titles[1]
        self.new(9)
        self.task.act("open_app", {"name": "Sketcher"})
        self.assertEqual(self.task.hwnd, 9)
        self.assertEqual([live_mode.app_has(h, "Sketcher") for h in (9, 3, 2)], [2, 1, 0])


class SmallChanges(unittest.TestCase):
    """A colour picked in a toolbar changes a few dots of the window."""

    def setUp(self):
        self.window = canvas(agent.CLOSE_WIDTH, 160)
        self.addCleanup(setattr, agent.TASK, "close_looks", False)

    def press(self, still=True, dots=0, all_at=0.0):
        """Whether the press is taken for one that did nothing, and how long that took."""
        with patch.object(agent, "window_sample", side_effect=lambda hwnd, width=64, rect=None: sample(self.window)), patch.object(agent, "page_answered", return_value=False), \
                patch.object(agent, "PRESS_CHECK", 0.4), patch.object(agent, "SCROLL_SETTLE", 0.1), patch.object(agent, "PRESS_LOOK", 0.02), patch.object(agent, "busy_for", return_value=0):
            before = agent.close_look(5)
            before.restless = frozenset() if still else None
            timer = threading.Timer(all_at, lambda: [self.window[100 + n // 10].__setitem__(200 + n % 10, BLUE) for n in range(dots)])
            timer.start()
            began = time.time()
            nothing = agent.press_did_nothing(5, before)
            timer.join()
            return nothing, time.time() - began

    def test_a_few_dots_are_enough_where_nothing_moved_before(self):
        nothing, took = self.press(dots=20)
        self.assertFalse(nothing)
        self.assertLess(took, 0.2)

    def test_nothing_or_nearly_nothing_is_still_nothing(self):
        self.assertTrue(self.press()[0])
        self.assertTrue(self.press(dots=3)[0])

    def test_not_in_a_window_that_moves_by_itself_nor_for_a_tip_that_shows_later(self):
        self.assertTrue(self.press(still=False, dots=20)[0])
        self.window = canvas(agent.CLOSE_WIDTH, 160)
        self.assertTrue(self.press(dots=20, all_at=0.2)[0])

    def test_one_picture_serves_both_looks(self):
        with patch.object(agent, "window_sample", return_value=sample(self.window)) as taken:
            look = agent.close_look(5)
        self.assertEqual(taken.call_count, 1)
        self.assertEqual((len(look), len(look.close)), (3 * 64 * 40, 3 * 256 * 160))
        with patch.object(agent, "window_sample", return_value=b"abc"):  # a window it can't be made of
            self.assertEqual(agent.close_look(5), b"abc")


if __name__ == "__main__":
    unittest.main()
